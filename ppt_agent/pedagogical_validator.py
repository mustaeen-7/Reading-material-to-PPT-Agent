"""Deterministic pedagogical checks on the slide plan (before any slide is generated)."""
from __future__ import annotations

import json
import re

from ppt_agent.config import Settings
from ppt_agent.document import Document
from ppt_agent.schemas import DocumentAnalysis, SlidePlan


_NUMBERED_REF = re.compile(r"\b(?:plan |deck )?slides?\s+\d+(?:\s*(?:[-\u2013]|and|to)\s*\d+)?|\bdeck\s+\d+", re.I)


def _f(severity: str, code: str, message: str, slide: int | None = None) -> dict:
    return {"severity": severity, "code": code, "message": message, "slide": slide}


def validate_plan(plan: SlidePlan, analysis: DocumentAnalysis, doc: Document, settings: Settings) -> list[dict]:
    out: list[dict] = []
    slides = plan.slides
    n = len(slides)
    lo_min, lo_max = settings.gen("min_slides", 8), settings.gen("max_slides", 45)
    if n < lo_min:
        out.append(_f("error", "too_few_slides", f"Only {n} slides planned (minimum {lo_min})."))
    if n > lo_max:
        out.append(_f("error", "too_many_slides", f"{n} slides planned (maximum {lo_max})."))

    layouts = [s.layout for s in slides]
    if "objectives" not in layouts[:3]:
        out.append(_f("warning", "objectives_missing", "No learning-objectives slide near the start."))
    if "recap" not in layouts[-3:] and not any(s.teaching_method == "recap" for s in slides[-3:]):
        out.append(_f("warning", "recap_missing", "No recap slide near the end."))
    if layouts.count("knowledge_check") == 0 and layouts.count("quiz") == 0:
        out.append(_f("warning", "no_knowledge_check", "No knowledge-check slide."))
    if analysis.activities and not any(l in ("activity", "predict") for l in layouts):
        out.append(_f("warning", "no_activity", "Material has activities but no activity/predict slide."))
    if layouts and layouts[0] == "section":
        out.append(_f("info", "leading_section", "Deck starts with a section divider.", 1))

    # coverage of objectives and major concepts
    covered_lo = {lo for s in slides for lo in s.learning_objectives}
    for lo in analysis.learning_objectives:
        if lo.id not in covered_lo:
            out.append(_f("warning", "objective_uncovered", f"Learning objective {lo.id} is not addressed: {lo.text}"))
    first_slide: dict[str, int] = {}
    for s in slides:
        for c in s.concepts:
            first_slide.setdefault(c, s.number)
    for c in analysis.concepts:
        if c.importance == "major" and c.id not in first_slide:
            out.append(_f("warning", "concept_uncovered", f"Major concept {c.id} ({c.name}) has no slide."))
    # prerequisite order
    for c in analysis.concepts:
        if c.id not in first_slide:
            continue
        for dep in c.depends_on:
            if dep in first_slide and first_slide[dep] > first_slide[c.id]:
                out.append(_f("warning", "prerequisite_order",
                              f"{c.name} ({c.id}) is introduced before its prerequisite {dep}.", first_slide[c.id]))

    # layout variety
    max_run = settings.qa("max_consecutive_same_layout", 2)
    run = 1
    for i in range(1, n):
        if layouts[i] == layouts[i - 1] and layouts[i] not in ("code",):
            run += 1
            if run == max_run + 1:
                out.append(_f("warning", "layout_repetition",
                              f"{run}+ consecutive '{layouts[i]}' slides.", slides[i].number))
        else:
            run = 1

    # titles
    seen: dict[str, int] = {}
    for s in slides:
        key = s.title.strip().lower()
        if key in seen and s.layout != "section":
            out.append(_f("warning", "duplicate_title", f"Title repeats slide {seen[key]}: '{s.title}'.", s.number))
        seen.setdefault(key, s.number)
        if len(s.title) > 60:
            out.append(_f("warning", "long_title", f"Title is long ({len(s.title)} chars).", s.number))

    # grounding
    for s in slides:
        if s.layout != "section" and not s.source_refs:
            out.append(_f("error", "ungrounded", "Slide cites no source blocks.", s.number))
        if s.layout in ("code",) and not s.code_block_ids:
            out.append(_f("warning", "code_without_source", "Code slide has no source code block.", s.number))
        if s.visual.kind == "source_image" and not s.visual.source_image_block:
            out.append(_f("warning", "missing_source_image", "Source image requested but not available.", s.number))

    # constructive framing, complete teaching notes, purposeful interactions
    negative = [w.lower() for w in settings.gen("negative_title_words", ["problem", "fail", "failure", "wrong", "bad", "mistake"])]
    for s in slides:
        words = s.title.lower().replace("?", " ").replace(":", " ").split()
        hit = [w for w in negative if w in words]
        if hit:
            out.append(_f("warning", "negative_title", f"Title '{s.title}' frames the idea negatively ({', '.join(hit)}); "
                                                       "prefer a constructive title.", s.number))
        tn = s.teaching_notes
        if s.layout != "section" and tn is None and any(x.teaching_notes for x in slides):
            out.append(_f("warning", "teaching_notes_missing", "No structured teaching notes.", s.number))
        if tn and tn.interaction:
            it = tn.interaction
            if not (it.expected_response.strip() and it.debrief.strip() and it.purpose.strip()):
                out.append(_f("warning", "interaction_incomplete", "Interaction lacks purpose, expected response or debrief.", s.number))
            if s.duration_minutes is not None and it.minutes > s.duration_minutes:
                out.append(_f("warning", "interaction_time", f"Interaction ({it.minutes:g} min) longer than the slide "
                                                             f"({s.duration_minutes:g} min).", s.number))
        if s.teaching_method in ("learner_activity", "discussion") and not (tn and tn.interaction) and tn is not None:
            out.append(_f("warning", "activity_without_instructions", "Activity/discussion slide without a planned "
                                                                        "interaction (instructions, expected answer, debrief).", s.number))
        if s.number < n and not (s.transition or "").strip():
            out.append(_f("warning", "transition_missing", "No transition into the next slide.", s.number))

    # other slides are referred to by title: numbers shift on revision and in the exported deck
    for s in slides:
        body = json.dumps(s.model_dump(exclude={"number", "title", "source_refs"}), ensure_ascii=False)
        hits = sorted(set(m.group(0) for m in _NUMBERED_REF.finditer(body)))
        if hits:
            out.append(_f("warning", "slide_number_reference",
                          f"Refers to other slides by number ({', '.join(hits[:4])}); refer to them by title «...» instead.",
                          s.number))

    n_ill = sum(1 for s in slides if s.visual.kind == "illustration")
    cap = settings.max_images if settings.images_enabled else 0
    if n_ill > cap:
        out.append(_f("info", "image_budget", f"{n_ill} illustrations planned; only {cap} will be generated "
                                              "(the rest fall back to native visuals)."))
    stages = {s.stage for s in slides}
    for st in ("problem", "concept", "example", "activity", "verification", "recap"):
        if st not in stages:
            out.append(_f("info", "stage_missing", f"No slide in the '{st}' stage of the learning pattern."))
    return out


def has_errors(findings: list[dict]) -> bool:
    return any(f["severity"] == "error" for f in findings)
