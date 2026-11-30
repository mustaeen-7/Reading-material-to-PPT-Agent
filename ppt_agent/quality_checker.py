"""Automated slide QA on the rendered deck.

Ground truth comes from PowerPoint (real text layout via COM). Checks:
text overflow/clipping, overlapping elements, out-of-bounds/header/footer intrusion, missing
images, fonts and minimum sizes, slide numbering, duplicate/near-duplicate slides, layout
repetition, text density, plus technical/grounding findings and an optional vision review.
"""
from __future__ import annotations

import re
from collections import defaultdict
from string import Template
from typing import Literal

from pydantic import BaseModel, Field

from ppt_agent.config import load_prompt
from ppt_agent.technical_validator import on_slide_text

FRAMELESS = {"welcome", "closing", "module_title", "section", "quiz"}
IGNORE_ROLES = {"bg", "frame", "connector"}
BLOCKING_ROLES = {"text", "title", "code", "table", "image"}
FIXABLE = {"text_overflow", "title_too_long", "code_too_large", "table_overflow", "overlap", "dense", "overflow_predicted"}


def _issue(severity, code, message, slide, source="auto", fixable=None):
    return {"severity": severity, "code": code, "message": message, "slide": slide, "source": source,
            "fixable": (code in FIXABLE) if fixable is None else fixable}


def parse_name(name: str) -> tuple[str, str, str]:
    parts = (name or "").split(":")
    if len(parts) >= 3:
        return parts[0], parts[1], ":".join(parts[2:])
    return "unknown", "", name or ""


def _rect(d):
    return (d["x"], d["y"], d["x"] + d["w"], d["y"] + d["h"])


def _inter(a, b):
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    if x2 <= x1 or y2 <= y1:
        return 0.0, 0.0, 0.0
    return (x2 - x1) * (y2 - y1), x2 - x1, y2 - y1


def _ink_rect(shape):
    """Visible area: laid-out text bounds for text shapes, shape bounds otherwise."""
    b = shape.get("bound")
    if b and b["w"] > 0 and b["h"] > 0:
        return (b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"])
    return _rect(shape)


class VisionIssue(BaseModel):
    severity: Literal["error", "warning"]
    kind: Literal["clipped_text", "overlap", "edge_crowding", "small_text", "contrast", "image_problem", "imbalance",
                  "missing_referent", "legend_mismatch", "notes_mismatch", "other"]
    description: str = Field(description="Concrete description naming the element")


class VisionReview(BaseModel):
    issues: list[VisionIssue]


def check_deck(spec: dict, manifest: dict, measure: dict | None, contents: dict, plan, theme: dict, settings,
               extra_findings: list[dict] | None = None) -> dict:
    issues: list[dict] = []
    slides = spec["slides"]
    G = theme["geometry"]
    sw, sh = theme["slide"]["width"], theme["slide"]["height"]
    tol = settings.qa("overflow_tolerance_pt", 1.5) / 72.0
    min_font = settings.qa("min_font_pt", 10)
    allowed_fonts = set(theme["fonts"].values())
    by_number = {m["number"]: m for m in manifest["slides"]}
    meas = {m["number"]: m for m in (measure or {}).get("slides", [])}

    for s in slides:
        n = s["number"]
        layout = s["layout"]
        mf = by_number.get(n, {"elements": [], "warnings": []})
        # ---------------- renderer warnings (predicted)
        for w in mf.get("warnings", []):
            t = w["type"]
            if t == "overflow_predicted":
                issues.append(_issue("info", t, w["message"], n))
            elif t in ("title_too_long", "code_too_large", "table_too_large", "render_error"):
                code = "table_overflow" if t == "table_too_large" else t
                issues.append(_issue("error", code, w["message"], n))
        # ---------------- measured geometry
        m = meas.get(n)
        if m is None:
            continue
        shapes = m["shapes"]
        for shp in shapes:
            role, group, _ = parse_name(shp["name"])
            if role == "bg":
                continue
            r = _rect(shp)
            if r[0] < -0.02 or r[1] < -0.02 or r[2] > sw + 0.02 or r[3] > sh + 0.02:
                issues.append(_issue("error", "out_of_bounds", f"'{shp['name']}' extends beyond the slide.", n))
            if shp.get("has_text") and role not in ("bg",):
                b = shp["bound"]
                over_v = (r[1] - b["y"] > tol) or (b["y"] + b["h"] - r[3] > tol)
                over_h = (not shp.get("word_wrap", True)) and (b["x"] + b["w"] - r[2] > tol)
                if over_v or over_h:
                    issues.append(_issue("error", "text_overflow",
                                         f"Text overflows its box: '{(shp.get('text') or '')[:50]}' "
                                         f"(needs {b['h']:.2f}in, has {shp['h']:.2f}in)", n))
                for f in shp.get("fonts", []):
                    if f not in allowed_fonts:
                        issues.append(_issue("warning", "font", f"Unexpected font '{f}' in '{shp['name']}'.", n))
                if shp.get("sizes"):
                    smallest = min(shp["sizes"])
                    # spec 17.2: terminal and verification text is at least 10 pt
                    limit = ((8.5 if layout not in ("terminal", "verification") else min_font - 0.01) if role == "code"
                             else min_font - 1.01 if role in ("icon",) else min_font - 0.01)
                    if smallest < limit - 1e-6 and role not in ("frame",):
                        issues.append(_issue("warning", "small_font", f"{smallest}pt text in '{shp['name']}'.", n))
            if layout not in FRAMELESS and role in BLOCKING_ROLES | {"panel", "icon"} and group != "frame":
                if r[1] < G["content_top"] - 0.15:
                    issues.append(_issue("error", "header_intrusion", f"'{shp['name']}' intrudes into the title area.", n))
                if r[3] > G["content_bottom"] + 0.08:
                    issues.append(_issue("error", "footer_intrusion", f"'{shp['name']}' runs into the footer area.", n))
            if shp.get("is_table"):
                bottom = r[3]
                if bottom > G["content_bottom"] + 0.05:
                    issues.append(_issue("error", "table_overflow", f"Table grows to {bottom:.2f}in (limit {G['content_bottom']}in).", n))
        # overlaps between different groups
        cands = []
        for shp in shapes:
            role, group, _ = parse_name(shp["name"])
            if role in IGNORE_ROLES or role == "unknown":
                continue
            cands.append((role, group, shp, _ink_rect(shp) if role in ("text", "title", "code") else _rect(shp)))
        for i in range(len(cands)):
            for j in range(i + 1, len(cands)):
                ra, ga, sa, a = cands[i]
                rb, gb, sb, b = cands[j]
                if ga == gb:
                    continue
                if ra not in BLOCKING_ROLES and rb not in BLOCKING_ROLES and not (ra == "panel" and rb == "panel"):
                    continue
                area, iw, ih = _inter(a, b)
                if area > 0.004 and iw > 0.03 and ih > 0.03:
                    issues.append(_issue("error", "overlap", f"'{sa['name']}' overlaps '{sb['name']}' ({iw:.2f}x{ih:.2f}in).", n))
        # slide number
        if layout not in FRAMELESS and theme.get("footer", {}).get("slide_numbers"):
            num = [x for x in shapes if parse_name(x["name"])[2] == "slide-number"]
            if not num:
                issues.append(_issue("error", "numbering", "Slide number missing.", n))
            elif (num[0].get("text") or "").strip() != str(n):
                issues.append(_issue("error", "numbering", f"Slide number shows '{num[0].get('text')}', expected {n}.", n))
        # images
        if s.get("visual"):
            if not any(parse_name(x["name"])[0] == "image" for x in shapes):
                issues.append(_issue("error", "missing_image", "Visual was specified but no image was placed.", n))
        elif isinstance(s.get("content"), dict) and isinstance(s["content"].get("visual"), dict) \
                and s["content"]["visual"].get("kind") not in (None, "none"):
            issues.append(_issue("info", "visual_fallback", f"Requested {s['content']['visual']['kind']} unavailable; "
                                                            "no-image layout variant used.", n))

    # ---------------- content-level checks (plan slides)
    content_slides = [s for s in slides if s.get("plan_slide")]
    max_words = settings.gen("max_words_per_content_slide", 60)
    words: dict[int, set] = {}
    for s in content_slides:
        c = contents.get(s["plan_slide"])
        if c is None:
            continue
        if s["layout"] == "diagram":   # labels inside computed diagrams are not prose; count the text around them
            c = c.model_copy(update={k: None for k in ("grid", "beam", "chain", "drift", "pose_effect") if hasattr(c, k)})
        txt = on_slide_text(c)
        from ppt_agent.render_spec import strip_citations
        shown = c.model_copy(update={"illustrative_source": None}) if hasattr(c, "illustrative_source") else c
        leaked = sorted(set(re.findall(r"\bB\d{4}\b", strip_citations(on_slide_text(shown)))))  # rendered fields only
        if leaked:   # reading block ids are instructor references; learners must never see them
            issues.append(_issue("error", "block_id_on_slide", f"Reading block id(s) {', '.join(leaked)} appear in the "
                                 "on-slide text; describe the item in plain words instead.", s["number"], fixable=True))
        # spec 17.7: a slide may name a drawing only if one is drawn. Checked on the content before the vision review.
        from ppt_agent.beginner_checks import DRAWING_LAYOUTS, DRAWING_WORDS
        if s["layout"] in DRAWING_LAYOUTS and not s.get("visual"):
            m = DRAWING_WORDS.search(txt)
            if m:
                issues.append(_issue("error", "label_without_drawing",
                                     f"The slide names a drawing ('{m.group(0)}') but no drawing or image is on the slide "
                                     "(only the 'diagram' layout draws a diagram from a specification). Remove the label "
                                     "and describe the idea in words, or the plan must use the diagram layout.",
                                     s["number"], source="beginner", fixable=True))
        wc = len(re.findall(r"\w+", re.sub(r"`[^`]*`", "x", txt)))
        limit = int(max_words * 1.5) if s["layout"] == "objectives" else max_words
        if s["layout"] not in ("code", "terminal", "table", "section") and wc > limit:
            sev = "error" if wc > limit * 1.3 else "warning"   # far too dense -> auto-condense
            issues.append(_issue(sev, "dense", f"{wc} words on slide (target <= {limit}).", s["number"]))
        ws = set(w.lower() for w in re.findall(r"[A-Za-z]{4,}", txt))
        if len(ws) >= 12:
            words[s["number"]] = ws
    nums = sorted(words)
    for i in range(len(nums)):
        for j in range(i + 1, len(nums)):
            a, b = words[nums[i]], words[nums[j]]
            jac = len(a & b) / len(a | b)
            if jac >= 0.6:
                issues.append(_issue("warning", "near_duplicate", f"Slides {nums[i]} and {nums[j]} share {jac:.0%} of their wording.", nums[j]))
    titles = defaultdict(list)
    for s in content_slides:
        if s["layout"] != "section":
            titles[s["title"].strip().lower()].append(s["number"])
    for t, ns in titles.items():
        if len(ns) > 1:
            issues.append(_issue("warning", "duplicate_title", f"Title '{t}' used on slides {ns}.", ns[-1]))
    run, prev = 1, None
    for s in content_slides:
        if s["layout"] == prev and s["layout"] != "code":
            run += 1
            if run == settings.qa("max_consecutive_same_layout", 2) + 1:
                issues.append(_issue("warning", "layout_repetition", f"{run} consecutive '{s['layout']}' slides.", s["number"]))
        else:
            run = 1
        prev = s["layout"]

    # ---------------- instructor text must not reach the student slides or the student notes
    from ppt_agent.beginner_checks import leak_findings
    for f in leak_findings(spec, contents):
        issues.append(_issue(f["severity"], f["code"], f["message"], f["slide"], source="beginner", fixable=f["severity"] == "error"))

    # ---------------- technical findings mapped onto deck numbering
    plan_to_deck = {s["plan_slide"]: s["number"] for s in content_slides}
    for f in extra_findings or []:
        n = plan_to_deck.get(f.get("slide")) if f.get("slide") else None
        sev = f["severity"]
        from ppt_agent.beginner_checks import FIXABLE_BEGINNER
        issues.append(_issue(sev, f["code"], f["message"], n, source="technical", fixable=f["code"] in FIXABLE_BEGINNER))

    return summarise(issues, len(slides), measure is not None)


def summarise(issues: list[dict], n_slides: int, render_verified: bool) -> dict:
    per = defaultdict(list)
    for i in issues:
        per[i["slide"]].append(i)
    status = {}
    for n in range(1, n_slides + 1):
        sev = {i["severity"] for i in per.get(n, [])}
        status[n] = "fail" if "error" in sev else "warn" if "warning" in sev else "pass"
    errors = sum(1 for i in issues if i["severity"] == "error")
    return {
        "passed": errors == 0 and render_verified,
        "render_verified": render_verified,
        "errors": errors,
        "warnings": sum(1 for i in issues if i["severity"] == "warning"),
        "infos": sum(1 for i in issues if i["severity"] == "info"),
        "slide_status": status,
        "issues": issues,
    }


# Coherence kinds: the slide text refers to something the slide does not show, or a legend/label does not match the
# drawing (errors: the fix loop regenerates the slide), or the speaker notes describe visuals that are not drawn
# (warning: reported and passed to a regeneration, but never blocks a deck on a model judgement alone).
COHERENCE_ERRORS = {"missing_referent", "legend_mismatch"}


def _flat(x, skip=("visual", "illustration_prompt", "source_image_block", "alt", "icon")) -> list[str]:
    if isinstance(x, str):
        return [x]
    if isinstance(x, dict):
        return [t for k, v in x.items() if k not in skip for t in _flat(v, skip)]
    if isinstance(x, list):
        return [t for v in x for t in _flat(v, skip)]
    return []


def slide_text_for_review(s: dict, limit: int = 2500) -> str:
    """The on-slide words the renderer received (content, code, diagram labels), for the coherence check."""
    parts = _flat(s.get("content") or {}) + _flat(s.get("diagram") or {}, skip=("style", "color", "x", "y", "w", "h"))
    if s.get("code"):
        parts += _flat(s["code"])
    return " | ".join(t for t in parts if isinstance(t, str) and t.strip())[:limit]


def vision_review(spec: dict, measure: dict, llm, model: str | None, max_workers: int = 4,
                  only: set[int] | None = None) -> list[dict]:
    """A vision model looks at each rendered content slide together with its text and speaker notes: visual problems
    (advisory warnings) and slide-notes-drawing coherence (missing referents and legend mismatches are errors that the
    fix loop regenerates). `only`: deck slide numbers to (re)review."""
    from concurrent.futures import ThreadPoolExecutor

    jobs = [(s, m) for s, m in zip(spec["slides"], measure["slides"]) if s["layout"] not in ("welcome", "closing")
            and (only is None or s["number"] in only)]

    def work(job):
        s, m = job
        prompt = Template(load_prompt("vision_review")).safe_substitute(
            number=s["number"], title=s["title"], layout=s["layout"], slide_text=slide_text_for_review(s) or "(none)",
            notes=(s.get("notes") or "(none)")[:2500])
        try:
            r: VisionReview = llm.structured(task=f"vision_s{s['number']:02d}", system="You are a meticulous presentation QA reviewer.",
                                             user=prompt, schema=VisionReview, model=model, images=[m["image"]])
            out = []
            for x in r.issues:
                if s["layout"] == "section" and x.kind in COHERENCE_ERRORS:
                    continue   # spec 17.8: "the picture shows what the title names" does not apply to dividers
                sev = "error" if x.kind in COHERENCE_ERRORS else "warning"
                fixable = x.kind in ("clipped_text", "notes_mismatch") or x.kind in COHERENCE_ERRORS
                out.append(_issue(sev, f"vision_{x.kind}", x.description, s["number"], source="vision", fixable=fixable))
            return out
        except Exception as e:  # noqa: BLE001
            return [_issue("info", "vision_unavailable", f"Vision review failed: {type(e).__name__}", s["number"], source="vision", fixable=False)]

    out = []
    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        for res in ex.map(work, jobs):
            out += res
    return out
