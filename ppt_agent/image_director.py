"""Image direction: decide WHICH slides get an illustration and build a contextual prompt for each.

1. `direct()` - one LLM call reviews all slides that have an image slot and returns a structured
   brief per slide: decision, category, subject, scene, technical details, must-be-visible items,
   framing, recurring character. Diagram categories are forced to native rendering.
2. `build_prompt()` - deterministic prompt from config/image_styles.toml (deck style + category
   template + composition/safe-margin rules + accuracy + negatives) and the brief.
"""
from __future__ import annotations

import json
import os
from string import Template
from typing import Literal

from pydantic import BaseModel, Field

from ppt_agent.config import Profile, Settings, load_image_styles, load_prompt
from ppt_agent.document import Document
from ppt_agent.schemas import SlidePlan

IMAGE_SLOT_LAYOUTS = ("scenario", "concept", "explanation", "activity")
GENERATED_CATEGORIES = ("character", "hardware", "robotics", "concept")
NATIVE_CATEGORIES = ("technical_diagram", "workflow_diagram")


class ImageBrief(BaseModel):
    slide: int = Field(description="Plan slide number")
    decision: Literal["illustration", "native_diagram", "source_image", "none"]
    category: Literal["character", "hardware", "robotics", "concept", "technical_diagram", "workflow_diagram", "none"]
    rationale: str = Field(description="Why this choice helps learning (one sentence)")
    priority: int = Field(description="1-5, 5 = most valuable")
    main_subject: str
    scene: str = Field(description="What is happening, concretely, in one or two sentences")
    technical_details: list[str]
    must_be_fully_visible: list[str]
    character_id: str | None = Field(description="Recurring character id if a person appears, else null")
    framing: Literal["medium_shot", "full_body", "object_full"] = Field(
        description="medium_shot = person from the waist up (hardware large); full_body = whole person; "
                    "object_full = objects only, all fully visible")
    camera: str = Field(description="Viewpoint, e.g. 'slightly elevated three-quarter view'")


class ImageDirection(BaseModel):
    briefs: list[ImageBrief]


def candidate_slides(plan: SlidePlan, contents: dict, doc: Document) -> list[dict]:
    out = []
    for s in plan.slides:
        if s.layout not in IMAGE_SLOT_LAYOUTS or s.number not in contents:
            continue
        v = getattr(contents[s.number], "visual", None)
        src = v.source_image_block if v is not None and v.kind == "source_image" else s.visual.source_image_block
        b = doc.block(src) if src else None
        out.append({"slide": s.number, "title": s.title, "layout": s.layout, "objective": s.purpose,
                    "key_points": s.key_points, "explanation": s.explanation[:700],
                    "planned_visual": f"{s.visual.kind}: {s.visual.description}",
                    "content_visual_idea": (v.illustration_prompt or v.alt) if v is not None else None,
                    "source_image_available": bool(b and b.local_path), "source_image_alt": b.alt if b else None})
    return out


def direct(plan: SlidePlan, contents: dict, doc: Document, profile: Profile, settings: Settings, llm) -> list[ImageBrief]:
    cands = candidate_slides(plan, contents, doc)
    if not cands:
        return []
    prompt = Template(load_prompt("image_director")).safe_substitute(
        profile=profile.prompt_block(),
        image_context=f"{profile.image_style}\n{profile.image_subjects}",
        characters="\n".join(f"- {c['id']}: {c['description']}" for c in profile.characters) or "(none defined)",
        budget=str(settings.max_images),
        slides=json.dumps(cands, indent=1, ensure_ascii=False),
    )
    res: ImageDirection = llm.structured(task="image_director", system=load_prompt("system"), user=prompt,
                                         schema=ImageDirection)
    return enforce_rules(res.briefs, cands, profile, settings.max_images)


def enforce_rules(briefs: list[ImageBrief], cands: list[dict], profile: Profile, budget: int) -> list[ImageBrief]:
    """Deterministic guard-rails on the director's choices."""
    valid = {c["slide"]: c for c in cands}
    char_ids = {c["id"] for c in profile.characters}
    out = []
    for b in briefs:
        if b.slide not in valid:
            continue
        if b.category in NATIVE_CATEGORIES or b.decision == "native_diagram":
            b.decision, b.category = "native_diagram", (b.category if b.category in NATIVE_CATEGORIES else "technical_diagram")
            if valid[b.slide]["layout"] in IMAGE_SLOT_LAYOUTS and valid[b.slide].get("content_visual_idea"):
                # Only the `diagram` layout draws a native diagram. On a slide with an image slot the diagram would never
                # be drawn (u1b slide 15), so the schematic the content writer described becomes a generated picture.
                b.decision, b.category = "illustration", "concept"
                b.rationale += " (native diagrams exist only on the diagram layout; drawn as a schematic picture instead)"
        if b.decision == "illustration" and b.category not in GENERATED_CATEGORIES:
            b.decision = "none"
        if b.decision == "source_image" and not valid[b.slide]["source_image_available"]:
            b.decision = "none"
        if b.decision == "illustration" and valid[b.slide]["source_image_available"] and (
                valid[b.slide]["layout"] == "activity" or b.category == "hardware"):
            b.decision = "source_image"  # the material's own circuit image beats a generated picture
        if b.character_id and b.character_id not in char_ids:
            b.character_id = None
        if b.category == "character" and b.framing == "object_full":
            b.framing = "medium_shot"
        if b.category != "character" and b.framing != "object_full":
            b.framing = "object_full"
        out.append(b)
    ill = sorted([b for b in out if b.decision == "illustration"], key=lambda b: (-b.priority, b.slide))
    for b in ill[budget:]:
        b.decision = "none"
        b.rationale += " (dropped: image budget)"
    return sorted(out, key=lambda b: b.slide)


def reference_images(brief: ImageBrief, profile: Profile) -> list[str]:
    """Absolute paths of the style-reference images for this brief (empty if disabled)."""
    from ppt_agent.config import CONFIG_DIR
    st = load_image_styles()
    ref = st.get("references", {})
    if not ref.get("enabled", False):
        return []
    names: list[str] = []
    char = next((c for c in profile.characters if c["id"] == brief.character_id), None)
    if char:
        names += char.get("references", [])
    names += ref.get("by_category", {}).get(brief.category, [])
    base = CONFIG_DIR / ref.get("dir", "")
    paths = [str((base / n).resolve()) for n in dict.fromkeys(names)]
    return [p for p in paths if os.path.exists(p)][:4]


def allowed_edges(brief: ImageBrief) -> list[str]:
    """Edges the subject may intentionally touch (a medium shot is cut at the waist)."""
    return ["bottom"] if brief.category == "character" and brief.framing == "medium_shot" else []


SAME_OBJECT_NOTE = ("CONSISTENCY REFERENCE: the LAST attached image is not only a style reference - it shows the exact "
                    "robot/object already used on other slides of this deck. Reproduce that object's design faithfully "
                    "(same chassis shape, same number and arrangement of wheels, same sensor types and mounting "
                    "positions, same colours), but in the new composition and scene described below.")


def build_prompt(brief: ImageBrief, profile: Profile, correction: str | None = None,
                 same_object_ref: bool = False) -> str:
    st = load_image_styles()
    style, comp = st["style"], st["composition"]
    cat = st["category"][brief.category]
    character = next((c["description"] for c in profile.characters if c["id"] == brief.character_id),
                     "a stylized 3D animated student character in the course style")
    details = "; ".join(brief.technical_details) or "the objects described in the scene"
    framing_rule = " ".join(cat.get(f"framing_{brief.framing}", "").split())
    edge_exception = ("Exception: the medium-shot crop across the waist at the bottom edge is intended."
                      if allowed_edges(brief) else "Zoom out rather than in.")
    fill = dict(character=character, action=brief.scene, subject=brief.main_subject, details=details,
                framing_rule=framing_rule, edge_exception=edge_exception)

    def f(t: str) -> str:
        return " ".join(t.format(**fill).split())

    visible = "; ".join(brief.must_be_fully_visible)
    has_person = brief.category == "character" or bool(brief.character_id)
    cs = st.get("character_style", {})
    refs = reference_images(brief, profile)
    parts = [
        " ".join(st["references"]["instruction"].split()) if refs else "",
        SAME_OBJECT_NOTE if same_object_ref else "",
        f"{cat['label'].upper()} for a lecture slide in the course \"{profile.name}\".",
        " ".join(style["identity"].split()),
        " ".join(cs.get("spec", "").split()) if has_person else "",
        " ".join(cs.get("avoid", "").split()) if has_person else "",
        f"SUBJECT: {f(cat['template'])}",
        f"MAIN SUBJECT: {brief.main_subject}.",
        f"CAMERA: {brief.camera}; framing: {brief.framing.replace('_', ' ')}.",
        f"FRAMING RULES: {f(cat['framing'])}",
        f"MUST BE FULLY VISIBLE, NOT CROPPED: {visible}." if visible else "",
        f"TECHNICAL ACCURACY: {f(cat['accuracy'])}",
        f"COURSE CONTEXT: {profile.image_style} {profile.image_subjects}",
        f"LIGHTING AND MATERIALS: {' '.join(style['lighting'].split())}",
        f"PALETTE: {' '.join(style['palette'].split())}",
        f"BACKGROUND: {' '.join(style['background'].split())}",
        f"COMPOSITION: {' '.join(comp['canvas'].split())} {f(comp['safe_margin'])}",
        f"SETTING: {' '.join(comp['furniture'].split())} {' '.join(comp['places'].split())}",
        f"CONTENT LIMIT: {' '.join(comp['only_listed'].split())}",
        f"EFFECTS: {' '.join(comp['effects'].split())}",
        f"SCALE: {' '.join(comp['scale'].split())}",
        f"QUALITY: {' '.join(style['quality'].split())}",
        f"AVOID: {' '.join(style['negative'].split())}",
    ]
    if correction:
        parts.append(f"CORRECTION FROM THE PREVIOUS ATTEMPT (must be fixed): {correction}")
    return "\n".join(p for p in parts if p)
