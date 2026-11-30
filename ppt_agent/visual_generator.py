"""Illustrations: director-selected, contextual prompts, QA-gated with capped regeneration.

Flow per selected slide:
  build_prompt(brief) -> generate -> deterministic QA -> vision QA (vs. the deck's style anchor)
  -> pass: use it | fixable failure and retries left: regenerate with a concrete correction
  -> still failing: keep the best attempt and flag for human review (or drop, per settings).
The highest-priority illustration is produced first and becomes the style anchor for the others.
Diagrams are never generated as images: the renderer draws them natively.
"""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image
from pydantic import BaseModel

from ppt_agent.config import Profile, Settings
from ppt_agent.document import Document
from ppt_agent.image_director import ImageBrief, allowed_edges, build_prompt, direct, reference_images
from ppt_agent.config import load_image_styles
from ppt_agent.image_qa import deterministic_checks, judge, vision_check
from ppt_agent.schemas import SlidePlan

log = logging.getLogger("ppt_agent.visuals")


def source_image(doc: Document, block_id: str | None) -> dict | None:
    if not block_id:
        return None
    b = doc.block(block_id)
    if not b or b.type != "image" or not b.local_path or not Path(b.local_path).exists():
        return None
    im = Image.open(b.local_path)
    return {"path": str(Path(b.local_path).resolve()), "dims": [im.width, im.height], "alt": b.alt or "", "source": b.id}


def _finding(sev, code, msg, slide=None):
    return {"severity": sev, "code": code, "message": msg, "slide": slide}


def _produce(brief: ImageBrief, profile: Profile, settings: Settings, llm, out_dir: Path, style_ref: str | None,
             correction: str | None = None, match_image: str | None = None, stem: str | None = None) -> dict:
    """correction: reviewer feedback applied from the first attempt; match_image: an accepted image of the same
    robot/object from another slide, attached as a consistency reference."""
    size = settings.img("size", "1536x1024")
    quality = settings.img("quality", "medium")
    max_regen = int(settings.img("max_regenerations", 1))
    attempts = []
    reviewer = correction
    reason = "reviewer feedback" if correction else None
    refs = reference_images(brief, profile)
    if match_image:
        refs = refs[:3] + [match_image]
    fidelity = load_image_styles().get("references", {}).get("input_fidelity")
    stem = stem or f"illustration_s{brief.slide:02d}"
    for k in range(1 + max_regen):
        prompt = build_prompt(brief, profile, correction, same_object_ref=bool(match_image))
        path = out_dir / f"{stem}_a{k + 1}.png"
        res = llm.image(prompt=prompt, out_path=str(path), size=size, quality=quality,
                        meta={"slide": brief.slide, "category": brief.category, "attempt": k + 1,
                              "is_regeneration": k > 0, "reason": reason},
                        references=refs, input_fidelity=fidelity)
        det = deterministic_checks(str(path), size, settings, allowed_edges(brief))
        vis = None
        if settings.iqa("enabled", True) and settings.iqa("vision_check", True) and hasattr(llm, "settings"):
            try:
                vis = vision_check(str(path), brief, llm, settings, style_ref, refs)
            except Exception as e:  # noqa: BLE001 - QA must not kill generation
                log.warning("vision image QA failed for slide %s: %s", brief.slide, e)
        verdict, problems, corr = judge(det, vis, settings)
        rec = getattr(llm, "recorder", None)
        if rec and res.get("request_id"):
            rec.db.set_image_qa(res["request_id"], verdict, "; ".join(problems) or "ok")
        attempts.append({"attempt": k + 1, "path": str(path.resolve()), "prompt": prompt, "references": refs,
                         "verdict": verdict,
                         "problems": problems, "deterministic": det,
                         "vision": vis.model_dump() if vis is not None else None, "cached": res.get("cached")})
        log.info("slide %s image attempt %d: %s %s", brief.slide, k + 1, verdict, problems)
        if verdict == "pass" or verdict == "human_review":
            break
        correction, reason = corr or "Fix: " + "; ".join(problems), "; ".join(problems)
        if reviewer:  # reviewer feedback stays in force on automatic retries
            correction = f"{reviewer} ALSO: {correction}"
    return {"brief": brief.model_dump(), "attempts": attempts}


def regenerate_illustration(brief: ImageBrief, profile: Profile, settings: Settings, llm, out_dir: Path,
                            feedback: str, match_image: str | None = None,
                            style_ref: str | None = None) -> tuple[dict, list[dict]]:
    """Targeted regeneration of ONE slide's illustration from reviewer feedback (other slides untouched).
    Returns (visual entry for illustrations.json, findings for this slide)."""
    k = 1 + len(list(out_dir.glob(f"illustration_s{brief.slide:02d}_fix*_a1.png")))
    out = _produce(brief, profile, settings, llm, out_dir, style_ref, correction=feedback, match_image=match_image,
                   stem=f"illustration_s{brief.slide:02d}_fix{k}")
    best = _best(out["attempts"])
    regen = len(out["attempts"]) - 1
    findings = [_finding("info", "image_regenerated_by_feedback",
                         f"Illustration regenerated from reviewer feedback ({regen + 1} attempt(s)): {feedback[:200]}",
                         brief.slide)]
    if best["verdict"] != "pass":
        findings.append(_finding("warning", "image_needs_review", f"Illustration kept for HUMAN REVIEW after reviewer-"
                                 f"feedback regeneration: {'; '.join(best['problems'])}", brief.slide))
    im = Image.open(best["path"])
    entry = {"path": best["path"], "dims": [im.width, im.height], "alt": brief.main_subject[:200],
             "category": brief.category, "qa_verdict": best["verdict"], "attempts": out["attempts"],
             "reviewer_feedback": feedback, "match_image": match_image}
    return entry, findings


def _best(attempts: list[dict]) -> dict:
    def score(a):
        return (a["verdict"] == "pass", not a["deterministic"]["problems"], -len(a["problems"]),
                (a["vision"] or {}).get("quality_score", 0))
    return max(attempts, key=score)


def generate_illustrations(plan: SlidePlan, contents: dict[int, BaseModel], doc: Document, profile: Profile,
                           settings: Settings, llm, out_dir: Path) -> tuple[dict[int, dict], list[dict], list[dict]]:
    """Returns ({slide: visual}, findings, briefs)."""
    findings: list[dict] = []
    results: dict[int, dict] = {}
    out_dir.mkdir(parents=True, exist_ok=True)
    if not settings.images_enabled:
        findings.append(_finding("info", "images_disabled", "Image generation disabled or OPENAI_IMAGE_MODEL not set; "
                                                            "layouts use native visuals."))
        return results, findings, []
    briefs = direct(plan, contents, doc, profile, settings, llm)
    for b in briefs:
        if b.decision == "source_image":
            v = getattr(contents.get(b.slide), "visual", None)
            blk = (v.source_image_block if v is not None and v.source_image_block else
                   next((s.visual.source_image_block for s in plan.slides if s.number == b.slide), None))
            si = source_image(doc, blk)
            if si:
                results[b.slide] = si
    todo = sorted([b for b in briefs if b.decision == "illustration"], key=lambda b: (-b.priority, b.slide))
    if not todo:
        return results, findings, [b.model_dump() for b in briefs]
    produced: dict[int, dict] = {}
    anchor = _produce(todo[0], profile, settings, llm, out_dir, style_ref=None)
    produced[todo[0].slide] = anchor
    anchor_best = _best(anchor["attempts"])
    style_ref = anchor_best["path"] if anchor_best["verdict"] == "pass" else None
    with ThreadPoolExecutor(max_workers=4) as ex:
        for out in ex.map(lambda b: _produce(b, profile, settings, llm, out_dir, style_ref), todo[1:]):
            produced[out["brief"]["slide"]] = out
    for n, out in produced.items():
        best = _best(out["attempts"])
        regen = len(out["attempts"]) - 1
        if best["verdict"] != "pass":
            if settings.img("on_qa_fail", "flag") == "drop":
                findings.append(_finding("warning", "image_dropped", f"Illustration failed QA after {regen} regeneration(s) "
                                         f"and was dropped: {'; '.join(best['problems'])}", n))
                continue
            findings.append(_finding("warning", "image_needs_review", f"Illustration kept for HUMAN REVIEW after {regen} "
                                     f"regeneration(s): {'; '.join(best['problems'])}", n))
        elif regen:
            findings.append(_finding("info", "image_regenerated", f"Illustration passed QA after {regen} regeneration(s).", n))
        if best["verdict"] == "pass" and out["brief"]["category"] in settings.img("always_review_categories", []):
            findings.append(_finding("warning", "image_needs_review", f"Generated {out['brief']['category']} illustration "
                                     "passed automated QA but must be checked by a human for technical accuracy "
                                     "(pin counts, connectors, part placement).", n))
        im = Image.open(best["path"])
        results[n] = {"path": best["path"], "dims": [im.width, im.height], "alt": out["brief"]["main_subject"][:200],
                      "category": out["brief"]["category"], "qa_verdict": best["verdict"], "attempts": out["attempts"]}
    return results, findings, [b.model_dump() for b in briefs]
