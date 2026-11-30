"""Assemble the renderer input (render_spec.json) from plan + content + visuals.

Content decisions end here; the renderer only lays out what this spec says.
"""
from __future__ import annotations

from pydantic import BaseModel

from ppt_agent.config import Profile
from ppt_agent.document import Document
from ppt_agent.schemas import DocumentAnalysis, SlidePlan
from ppt_agent.technical_validator import PRACTICAL_LAYOUTS, resolve_code
from ppt_agent.visual_generator import source_image
from ppt_agent.diagram_engine import compute as compute_diagram


import re as _re

_CITE = _re.compile(r"\s*\(\s*(?:see\s+)?B\d{4}(?:\s*(?:[,;–-]|and)\s*B?\d{4})*\s*\)", _re.I)


def strip_citations(obj):
    """Block-id citations like '(B0037)' are for instructors (speaker notes), not for learners on the slide."""
    if isinstance(obj, str):
        return _CITE.sub("", obj)
    if isinstance(obj, list):
        return [strip_citations(x) for x in obj]
    if isinstance(obj, dict):
        return {k: (v if k in ("speaker_notes", "block_id", "source_image_block", "table_block_id", "illustrative_source")
                    else strip_citations(v)) for k, v in obj.items()}
    return obj


# 'deck slide 6' / 'plan slide 4' are already explicit and are left alone
_SLIDE_REF = _re.compile(r"(?<![Dd]eck )(?<![Pp]lan )\b([Ss]lides?)(\s+)(\d+(?:\s*(?:[–-]|,|and|or|to)\s*\d+)*)")


def deck_slide_refs(obj, n_plan: int, offset: int):
    """Content is written with PLAN slide numbers ('see slide 16'); learners and instructors see DECK numbers
    (plan + welcome/title bookends). Rewrites 'slide N' / 'slides N-M' references to deck numbers."""
    if isinstance(obj, str):
        def fix(m):
            nums = _re.sub(r"\d+", lambda d: str(int(d.group()) + offset) if 1 <= int(d.group()) <= n_plan
                           else d.group(), m.group(3))
            return m.group(1) + m.group(2) + nums
        return _SLIDE_REF.sub(fix, obj)
    if isinstance(obj, list):
        return [deck_slide_refs(x, n_plan, offset) for x in obj]
    if isinstance(obj, dict):
        return {k: deck_slide_refs(v, n_plan, offset) for k, v in obj.items()}
    return obj


def instructor_notes(s, content: BaseModel | None) -> dict:
    """What the INSTRUCTOR guide carries for a slide in addition to the plan's teaching notes: the as-built
    point-to line, sources, supplementary content, verification status and hands-on label."""
    out: dict = {}
    drawn = (getattr(content, "speaker_notes", "") or "").strip() if content is not None else ""
    if drawn:
        out["say_or_point"] = ("SAY" if s.layout == "section" else "POINT TO", drawn)
    if s.source_refs:
        out["sources"] = list(s.source_refs)
    if s.supplementary:
        out["supplementary"] = s.supplementary
    if s.layout in PRACTICAL_LAYOUTS:
        out["verification_status"] = "NOT EXECUTED by the generator - verify practically before class."
    if getattr(s, "hands_on_origin", None) == "proposed":
        out["hands_on"] = "Proposed: needs IDE test (steps are not in the reading)"
    tn = getattr(s, "teaching_notes", None)
    if tn is not None and getattr(tn, "fallbacks", None):
        out["fallbacks"] = list(tn.fallbacks)
    return out


def _student_notes(s, content: BaseModel) -> str:
    """Notes in the deck when the content writer produced student narration: simple spoken English only. The
    facilitation script, sources, supplementary labels and verification status are written to the instructor guide
    (session.timing_guide_md), never into the deck."""
    parts = [content.narration_notes.strip()]
    if s.layout == "knowledge_check":
        letters = "ABCD"
        ci = getattr(content, "correct_index", 0)
        parts.append(f"ANSWER: {letters[ci] if 0 <= ci < 4 else '?'} - {getattr(content, 'explanation', '')}")
    if s.layout == "predict":
        parts.append(f"ANSWER (reveal after learners predict): {getattr(content, 'answer', '')}")
    return "\n\n".join(p for p in parts if p)


def _notes(s, content: BaseModel, code: dict | None, profile: Profile) -> str:
    if (getattr(content, "narration_notes", "") or "").strip():
        return _student_notes(s, content)
    parts = []
    tn = getattr(s, "teaching_notes", None)
    if tn:
        parts.append(f"INTENTION: {tn.intention}")
        parts.append(f"EXPLAIN: {tn.explanation}")
        # what to point at must describe the slide as built: the content step writes it from its own content; the
        # plan's visual_guidance (written before the slide existed) is the fallback
        drawn = (getattr(content, "speaker_notes", "") or "").strip()
        if drawn:
            # a section divider shows only its title and subtitle: its note is a line to say, not something to point at
            parts.append(f"{'SAY' if s.layout == 'section' else 'POINT TO'}: {drawn}")
        elif tn.visual_guidance:
            parts.append(f"POINT TO: {tn.visual_guidance}")
        if tn.example:
            parts.append(f"EXAMPLE: {tn.example}")
        if tn.interaction:
            it = tn.interaction
            parts.append(f"ASK ({it.mode.replace('_', ' ')}, {it.minutes:g} min): {it.prompt}\nInstructions: "
                         f"{it.instructions}\nExpected: {it.expected_response}\nDebrief: {it.debrief}")
    else:
        sn = getattr(content, "speaker_notes", "") or s.speaker_notes
        if sn:
            parts.append(sn.strip())
    if s.explanation and s.layout != "section":
        parts.append(f"Explanation: {s.explanation.strip()}")
    if s.layout == "knowledge_check":
        letters = "ABCD"
        ci = getattr(content, "correct_index", 0)
        parts.append(f"ANSWER: {letters[ci] if 0 <= ci < 4 else '?'} - {getattr(content, 'explanation', '')}")
    if s.layout == "predict":
        parts.append(f"ANSWER (reveal after learners predict): {getattr(content, 'answer', '')}")
    if tn:
        parts.append(f"TRANSITION: {tn.transition}")
    elif s.transition:
        parts.append(f"Transition: {s.transition}")
    meta = []
    if s.source_refs:
        meta.append("Sources: " + ", ".join(s.source_refs))
    if s.supplementary:
        meta.append("Supplementary (not in reading material): " + s.supplementary)
    if code and code.get("supplementary"):
        meta.append("Code on this slide is supplementary (not from the reading material).")
    if s.layout in PRACTICAL_LAYOUTS:
        meta.append("Verification status: NOT EXECUTED by the generator - verify practically before class.")
    if meta:
        parts.append("\n".join(meta))
    return "\n\n".join(parts)


def build_spec(plan: SlidePlan, contents: dict[int, BaseModel], doc: Document, analysis: DocumentAnalysis | None,
               profile: Profile, theme: dict, illustrations: dict[int, dict], title_overrides: dict[int, str] | None = None,
               session: dict | None = None, notes_addenda: dict[int, str] | None = None) -> dict:
    title_overrides = title_overrides or {}
    notes_addenda = notes_addenda or {}
    slides = []

    def add(layout, title="", label="", content=None, **kw):
        slides.append({"number": len(slides) + 1, "layout": layout, "title": title, "label": label,
                       "content": content or {}, **kw})

    add("welcome", content={"word": theme.get("bookends", {}).get("welcome", "WELCOME")}, plan_slide=None)
    card_title = (session or {}).get("title") or plan.module_title
    sub = " · ".join(x for x in ((session or {}).get("module"), (session or {}).get("unit")) if x) or None
    add("module_title", title=card_title, content={"subtitle": sub} if sub else {}, plan_slide=None,
        notes=f"{plan.deck_title}\n\n{analysis.summary if analysis else ''}".strip())
    for s in plan.slides:
        content = contents.get(s.number)
        if content is None:
            raise ValueError(f"No content generated for slide {s.number}")
        code, _ = resolve_code(content, doc, s) if s.layout in ("code", "predict") else (None, [])
        visual = None
        v = getattr(content, "visual", None)
        if v is not None:
            chosen = illustrations.get(s.number)  # image director's decision (illustration or source image)
            if chosen:
                visual = {k: chosen[k] for k in ("path", "dims", "alt", "source", "category", "qa_verdict") if k in chosen}
            elif v.kind == "source_image":
                visual = source_image(doc, v.source_image_block or s.visual.source_image_block)
        if visual is None and s.visual.kind == "source_image" and hasattr(content, "visual"):
            visual = source_image(doc, s.visual.source_image_block)
        label = s.section if profile.section_label_from == "section" else profile.course_label
        dumped = content.model_dump()
        if s.layout in ("terminal", "verification"):   # spec 17.2: commands are shown without the $ prompt
            for ln in dumped.get("lines") or []:
                if ln.get("kind") == "command":
                    ln["text"] = _re.sub(r"^\s*\$\s+", "", ln["text"])
        rem = (getattr(content, "remember", "") or "").strip()
        if rem and "insight" in dumped:   # the Remember line takes the callout's fixed place on every slide
            dumped["insight"] = {"icon": "idea", "text": rem}
        add(s.layout, title=title_overrides.get(s.number, s.title), label=label or profile.course_label,
            content=strip_citations(dumped), code=code, visual=visual, notes=_notes(s, content, code, profile),
            plan_slide=s.number, diagram=compute_diagram(content) if s.layout == "diagram" else None)
        if (getattr(content, "narration_notes", "") or "").strip():
            continue   # student notes carry narration only; instructor material is in the instructor guide
        if notes_addenda.get(s.number):
            slides[-1]["notes"] +="\n\nVALIDATION NOTE: " + notes_addenda[s.number].strip()
        if s.layout == "diagram" and getattr(content, "diagram_kind", "") == "beam_geometry" and content.notes:
            slides[-1]["notes"] += "\n\nOn-slide notes (shown in the diagram/talk track): " + " | ".join(content.notes)
        if s.layout == "diagram" and getattr(content, "diagram_kind", "") == "beam_geometry":
            extra = [x for x in (getattr(content, "lead", None),
                                 getattr(getattr(content, "insight", None), "text", None)) if x]
            if extra:   # the slide shows the computed assumptions instead; keep the model's wording for the talk
                slides[-1]["notes"] += "\n\nSay / ask: " + " | ".join(extra)
    from ppt_agent.session import DECK_OFFSET
    n_plan = len(plan.slides)
    for sl in slides:
        if sl.get("plan_slide"):
            for key in ("content", "notes", "title"):
                sl[key] = deck_slide_refs(sl[key], n_plan, DECK_OFFSET)
    for word in theme.get("bookends", {}).get("closing", ["THANK YOU"]):
        add("closing", content={"word": word}, plan_slide=None)
    return {"theme": theme, "meta": {"title": plan.deck_title, "subject": profile.name, "author": "PPT Generation Agent"},
            "slides": slides}
