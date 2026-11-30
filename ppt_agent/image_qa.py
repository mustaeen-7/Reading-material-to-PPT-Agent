"""Image quality assurance before an illustration is inserted into PowerPoint.

Deterministic checks (free): dimensions, aspect ratio, subject touching/cut by an edge (border-strip
analysis against the background colour), sharpness (edge-filter variance), background colour.
Vision check (one API call, optional): subject matches the brief, everything required fully visible,
no embedded text, technical plausibility, style consistent with the deck's first accepted image.
"""
from __future__ import annotations

from string import Template
from typing import Literal

from PIL import Image, ImageChops, ImageFilter, ImageStat
from pydantic import BaseModel, Field

from ppt_agent.config import Settings, load_prompt


class TechIssue(BaseModel):
    issue: str
    severity: Literal["misleading", "minor"] = Field(
        description="misleading = a learner would learn something false; minor = omission/simplification")


class VisionImageCheck(BaseModel):
    matches_subject: bool
    fully_visible: bool = Field(description="False if any required element is cut by the image border")
    cropped_elements: list[str]
    text_seen: str = Field(description="Where readable or letter-like text/numbers/logos appear, e.g. 'letters on the "
                                       "laptop screen'; EMPTY string if there is none (vents, ports, grilles are not text)")
    technical_issues: list[TechIssue] = Field(description="Hardware/robot details that are wrong or simplified")
    style_consistent: bool | None = Field(description="Matches the deck's earlier accepted image; null if none given")
    style_match: int = Field(description="1-5: how closely the rendering style matches the course STYLE REFERENCE images")
    photorealistic_human: bool = Field(description="True if any person looks photographic or semi-realistic "
                                                   "instead of a stylized 3D animated character")
    character_matches_reference: bool | None = Field(description="If a reference character is given: same design "
                                                                 "(hair, eyes, glasses, clothing, proportions)? null if not applicable")
    unrequested_objects: list[str] = Field(description="Prominent objects that the brief did not ask for "
                                                       "(e.g. extra robots, arms, gadgets, icons); empty if none")
    technical_objects_convincing: bool = Field(description="Robots/boards/sensors look detailed and believable, not toy-like")
    childish_or_lowres: bool
    quality_score: int = Field(description="1-5 overall suitability for a premium educational slide")
    verdict: Literal["pass", "regenerate", "human_review"]
    correction: str = Field(description="Concrete instruction for a regeneration, or empty")


def _edge_fractions(im: Image.Image, strip: int, delta: int) -> tuple[dict, tuple]:
    rgb = im.convert("RGB")
    w, h = rgb.size
    small = rgb.resize((max(64, w // 4), max(64, h // 4)))  # speed: analyse a 1/4-scale copy
    sw, sh = small.size
    s = max(2, strip // 4)
    px = small.load()
    corners = [px[x, y] for x in (0, 1, sw - 2, sw - 1) for y in (0, 1, sh - 2, sh - 1)]
    bg = tuple(sorted(c[i] for c in corners)[len(corners) // 2] for i in range(3))

    def frac(box):
        reg = small.crop(box)
        diff = ImageChops.difference(reg, Image.new("RGB", reg.size, bg))
        r, g, b = diff.split()
        mx = ImageChops.lighter(ImageChops.lighter(r, g), b)  # per-pixel max channel distance
        hist = mx.point(lambda v: 255 if v > delta else 0).histogram()
        return hist[255] / max(1, reg.size[0] * reg.size[1])

    return {"top": frac((0, 0, sw, s)), "bottom": frac((0, sh - s, sw, sh)),
            "left": frac((0, 0, s, sh)), "right": frac((sw - s, 0, sw, sh))}, bg


def deterministic_checks(path: str, requested_size: str, settings: Settings, allowed_edges: list[str] | None = None) -> dict:
    im = Image.open(path)
    w, h = im.size
    rw, rh = (int(x) for x in requested_size.split("x"))
    problems, notes = [], []
    if min(w, h) < settings.iqa("min_short_side", 1000):
        problems.append(f"resolution too low ({w}x{h})")
    ar, rar = w / h, rw / rh
    if abs(ar - rar) / rar > settings.iqa("aspect_tolerance", 0.03):
        problems.append(f"aspect ratio {ar:.2f} differs from requested {rar:.2f}")
    edges, bg = _edge_fractions(im, settings.iqa("edge_strip_px", 6), settings.iqa("background_max_delta", 40))
    limit = settings.iqa("edge_max_fraction", 0.004)
    touching = [k for k, v in edges.items() if v > limit and k not in (allowed_edges or [])]
    if touching:
        problems.append(f"subject touches or is cut by the {', '.join(touching)} edge(s) "
                        f"({', '.join(f'{k} {edges[k]:.1%}' for k in touching)} of border pixels)")
    # sharpness = edge-strength variance inside the subject's bounding box (background excluded)
    rgb = im.convert("RGB")
    mask = ImageChops.difference(rgb, Image.new("RGB", rgb.size, bg)).convert("L").point(
        lambda v: 255 if v > settings.iqa("background_max_delta", 40) else 0)
    bbox = mask.getbbox() or (0, 0, w, h)
    sharp = ImageStat.Stat(rgb.convert("L").filter(ImageFilter.FIND_EDGES).crop(bbox)).var[0]
    if sharp < settings.iqa("min_sharpness", 120):
        problems.append(f"image looks blurry (sharpness {sharp:.0f})")
    if min(bg) < 235:
        notes.append(f"background is not white (corner colour {bg})")
    return {"size": [w, h], "edges": {k: round(v, 4) for k, v in edges.items()}, "touching": touching,
            "sharpness": round(sharp, 1), "background": bg, "problems": problems, "notes": notes,
            "passed": not problems}


def vision_check(path: str, brief, llm, settings: Settings, style_ref: str | None,
                 references: list[str] | None = None) -> VisionImageCheck:
    refs = list(references or [])[:3]
    extra = [style_ref] if style_ref and style_ref not in refs else []
    ref_text = (f"Images 2-{1 + len(refs)} are the course STYLE REFERENCES (target look)." if refs else
                "No course style reference images are attached.")
    if extra:
        ref_text += f" Image {2 + len(refs)} is the deck's previously accepted illustration (for consistency)."
    prompt = Template(load_prompt("image_qa")).safe_substitute(
        category=brief.category, subject=brief.main_subject, scene=brief.scene,
        details="; ".join(brief.technical_details) or "-", visible="; ".join(brief.must_be_fully_visible) or "-",
        reference=ref_text, person="yes" if (brief.category == "character" or brief.character_id) else "no")
    images = [path] + refs + extra
    return llm.structured(task=f"image_qa_s{brief.slide:02d}", system="You are a strict art director for educational slides.",
                          user=prompt, schema=VisionImageCheck, model=settings.vision_model, images=images)


def judge(det: dict, vis: VisionImageCheck | None, settings: Settings) -> tuple[str, list[str], str]:
    """Returns (verdict, problems, correction). verdict: pass | regenerate | human_review"""
    problems = list(det["problems"])
    corr = []
    if det["touching"]:
        corr.append(f"The subject was cut by the {', '.join(det['touching'])} edge: zoom out and leave at least "
                    "12% empty white margin on every side; keep the whole head/hair and all hardware inside the frame.")
    if any("blurry" in p for p in det["problems"]):
        corr.append("Render with sharp focus and crisp detail.")
    if vis is not None:
        if not vis.matches_subject:
            problems.append("does not match the slide subject")
        if not vis.fully_visible or vis.cropped_elements:
            problems.append("cropped: " + ", ".join(vis.cropped_elements or ["required element"]))
        if vis.text_seen.strip():
            problems.append(f"contains text/letters ({vis.text_seen.strip()[:80]})")
            corr.append("Remove all text, letters, numbers and labels.")
        wrong = [t.issue for t in vis.technical_issues if t.severity == "misleading"]
        if wrong:
            problems.append("misleading technical details: " + "; ".join(wrong))
        if vis.style_consistent is False:
            problems.append("style inconsistent with the deck")
        if vis.photorealistic_human:
            problems.append("STYLE FAILURE: realistic/semi-realistic human instead of a stylized 3D animated character")
            corr.append("Render every person as a stylized 3D animated character exactly like the reference "
                        "students: larger head, large glossy expressive eyes, smooth simplified skin, sculpted hair.")
        if vis.character_matches_reference is False:
            problems.append("character does not match the reference character design")
        if vis.style_match < settings.iqa("min_style_match", 3):
            problems.append(f"style match {vis.style_match}/5 vs course references")
        if vis.unrequested_objects:
            problems.append("unrequested objects: " + ", ".join(vis.unrequested_objects))
            corr.append("Remove these objects that were not requested: " + ", ".join(vis.unrequested_objects)
                        + ". Show only the subject and the props named in the scene.")
        if not vis.technical_objects_convincing:
            problems.append("technical objects look generic or toy-like")
        if vis.childish_or_lowres:
            problems.append("childish or low-detail look")
        if vis.quality_score < settings.iqa("min_quality_score", 3):
            problems.append(f"quality score {vis.quality_score}/5")
        if vis.correction:
            corr.append(vis.correction)
    if not problems:
        return "pass", [], ""
    if vis is not None and vis.verdict == "human_review" and not det["problems"]:
        return "human_review", problems, " ".join(corr)
    return "regenerate", problems, " ".join(dict.fromkeys(corr))
