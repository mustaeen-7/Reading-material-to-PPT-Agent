"""Slide planning engine: analysis + material -> structured, reviewable slide plan."""
from __future__ import annotations

import json
from string import Template

from ppt_agent.config import Profile, Settings, load_prompt
from ppt_agent.document import Document
from ppt_agent.document_analyzer import sanitize_refs
from ppt_agent.schemas import LAYOUT_GUIDE, DocumentAnalysis, PlanRevision, SlidePlan
from ppt_agent.session import DECK_OFFSET


def _layouts_text() -> str:
    return "\n".join(f"- `{k}`: {v}" for k, v in LAYOUT_GUIDE.items())


def _style_excerpt(profile: Profile) -> str:
    g = profile.style_guide_text
    # drop the provenance header; keep the guidance
    return g.split("\n", 3)[-1] if g else "(no reference style guide supplied)"


def build_plan(doc: Document, analysis: DocumentAnalysis, profile: Profile, settings: Settings, llm,
               salt: str = "", session: dict | None = None) -> tuple[SlidePlan, list[str]]:
    from ppt_agent.session import prompt_block
    source_images = [b.id for b in doc.by_type("image") if b.local_path] or ["none available"]
    max_images = settings.max_images if settings.images_enabled else 0
    prompt = Template(load_prompt("plan")).safe_substitute(
        profile=profile.prompt_block(),
        style_guide=_style_excerpt(profile),
        layouts=_layouts_text(),
        analysis=analysis.model_dump_json(indent=1),
        document=doc.to_prompt_text(),
        source_images=", ".join(source_images),
        max_images=str(max_images),
        session=prompt_block(session),
        course_context=profile.course_context or "(no course context provided)",
        standards=load_prompt("teaching_standards"),
        golden_example=load_prompt("golden_example"),
    )
    plan: SlidePlan = llm.structured(task="plan", system=load_prompt("system"), user=prompt, schema=SlidePlan,
                                     salt=salt)
    return normalise_plan(plan, doc, session)


def revise_plan(plan: SlidePlan, feedback: str, findings: list[dict], doc: Document, profile: Profile, llm,
                session: dict | None = None, salt: str = "") -> tuple[SlidePlan, str, list[str]]:
    from ppt_agent.session import prompt_block
    prompt = Template(load_prompt("revise_plan")).safe_substitute(
        profile=profile.prompt_block(),
        feedback=feedback or "(none - only fix the validation findings)",
        findings="\n".join(f"- [{f['severity']}] slide {f.get('slide')}: {f['message']}" for f in findings) or "(none)",
        plan=plan.model_dump_json(indent=1),
        layouts=_layouts_text(),
        document=doc.to_prompt_text(),
        session=prompt_block(session),
        course_context=profile.course_context or "(no course context provided)",
        standards=load_prompt("teaching_standards"),
        golden_example=load_prompt("golden_example"),
    )
    rev: PlanRevision = llm.structured(task="revise_plan", system=load_prompt("system"), user=prompt,
                                       schema=PlanRevision, salt=salt)
    new_plan, warnings = normalise_plan(rev.plan, doc, session)
    return new_plan, rev, warnings


def normalise_plan(plan: SlidePlan, doc: Document, session: dict | None = None) -> tuple[SlidePlan, list[str]]:
    """Renumber, drop unknown citations, keep code/image references type-correct."""
    bad: list[str] = []
    warnings: list[str] = []
    if session and session.get("title") and plan.deck_title != session["title"]:
        plan.deck_title = session["title"]
    for i, s in enumerate(plan.slides, start=1):
        s.number = i
        if s.teaching_notes and s.teaching_notes.transition.strip():
            s.transition = s.teaching_notes.transition   # one transition, used by plan, guide and notes
        s.source_refs = sanitize_refs(s.source_refs, doc, bad)
        codes = sanitize_refs(s.code_block_ids, doc, bad)
        s.code_block_ids = [c for c in codes if doc.block(c).type == "code"]
        if s.visual.source_image_block:
            blk = doc.block(s.visual.source_image_block)
            if not blk or blk.type != "image" or not blk.local_path:
                warnings.append(f"Slide {i}: source image {s.visual.source_image_block} unavailable; "
                                "visual downgraded to native diagram.")
                s.visual.source_image_block = None
                if s.visual.kind == "source_image":
                    s.visual.kind = "native_diagram"
    if bad:
        warnings.append(f"Plan cited {len(set(bad))} unknown block id(s), removed: {sorted(set(bad))[:10]}")
    return plan, warnings


def plan_to_markdown(plan: SlidePlan, doc: Document, findings: list[dict] | None = None,
                     analysis: DocumentAnalysis | None = None, session: dict | None = None) -> str:
    from ppt_agent.session import _mmss, running_times
    rt = running_times(plan)
    timed = any(s.duration_minutes for s in plan.slides)
    L = [f"# Slide plan: {plan.deck_title}", "",
         f"**Module title card:** {plan.module_title}  ", f"**Content slides:** {len(plan.slides)} "
         "(+ welcome, module title and closing slides added automatically)", "",
         "## Planning rationale", plan.planning_rationale, "", "## Coverage notes", plan.coverage_notes, ""]
    if plan.quiz_split_note:
        L += ["## Quiz split", plan.quiz_split_note, ""]
    if plan.shortened_or_deferred:
        L += ["## Shortened or left-out supporting topics"] + [f"- {d.topic}: {d.reason}" for d in plan.shortened_or_deferred] + [""]
    if analysis:
        L += ["## Learning objectives"] + [f"- **{o.id}** {o.text}" for o in analysis.learning_objectives] + [""]
        if analysis.objectives:
            L += ["## Objectives (quiz and hands-on units)"] + [f"- **{o.id}** {o.label}: {o.text}"
                                                                for o in analysis.objectives] + [""]
    if plan.prerequisites:
        L += ["## Prerequisites (Before you start)"] + [f"- {x}" for x in plan.prerequisites] + [""]
    if plan.objective_coverage:
        L += ["## Hands-on coverage", "", "| Objective | Hands-on | Slide | Reason / extra minutes |", "|---|---|---|---|"]
        L += [f"| {r.objective_id} | {r.mode.replace('_', ' ')} | {r.slide or '-'} | "
              f"{(r.reason or '').strip() or (f'+{r.extra_minutes:g} min' if r.extra_minutes else '-')} |"
              for r in plan.objective_coverage] + [""]
    if analysis:
        if analysis.gaps:
            L += ["## Gaps flagged in the material"] + [f"- {g.description} ({', '.join(g.source_refs)})"
                                                        for g in analysis.gaps] + [""]
    if findings:
        L += ["## Validation findings"]
        L += [f"- **{f['severity'].upper()}** {('slide ' + str(f['slide']) + ': ') if f.get('slide') else ''}"
              f"{f['message']}" for f in findings] + [""]
    if timed:
        total = rt[-1][1]
        target = session.get("target_minutes") if session else None
        L += ["## Timeline", "", f"Planned total: **{total:g} min**" + (f" (target {target} min)" if target else ""), "",
              "| # | Clock | Min | Method | Segment | Title | Layout |", "|---|---|---:|---|---|---|---|"]
        for s, (a, b) in zip(plan.slides, rt):
            L.append(f"| {s.number} | {_mmss(a)}–{_mmss(b)} | {s.duration_minutes or 0:g} | {s.teaching_method or '-'} | "
                     f"{s.session_segment or '-'} | {s.title} | `{s.layout}` |")
        L.append("")
    L += ["## Slides", ""]
    section = None
    for s, (a, b) in zip(plan.slides, rt):
        if s.section != section:
            section = s.section
            L += [f"### Section: {section}", ""]
        clock = f" · {_mmss(a)}–{_mmss(b)} ({s.duration_minutes:g} min, {s.teaching_method})" if timed else ""
        L.append(f"#### {s.number}. {s.title}  `{s.layout}` · *{s.stage}* · deck slide {s.number + DECK_OFFSET}{clock}")
        L.append(f"- **Purpose:** {s.purpose}")
        if s.slide_goal:
            L.append(f"- **Slide goal (instructor):** {s.slide_goal}")
        if s.why_it_matters:
            L.append(f"- **Why this matters:** {s.why_it_matters}")
        if s.remember:
            L.append(f"- **Remember:** {s.remember}")
        if s.new_terms:
            L.append("- **New terms:** " + "; ".join(f"{t.term} = {t.meaning}" for t in s.new_terms))
        if s.think_first:
            L.append(f"- **Think first:** {s.think_first}")
        if s.part:
            L.append(f"- **Quiz part:** {s.part} (Quiz {'A' if s.part == 1 else 'B'})")
        if s.layout == "quiz":
            L.append(f"- **Quiz covers:** {', '.join(s.quiz_covers) or '-'}")
        if s.hands_on_origin == "proposed":
            L.append("- **Hands-on: PROPOSED, needs IDE test** (not in the reading)")
        if s.needs is not None or s.provides is not None:
            L.append(f"- **Hands-on needs / provides:** {', '.join(s.needs or []) or '-'} / "
                     f"{', '.join(s.provides or []) or '-'}")
        if s.objective_id:
            L.append(f"- **Objective:** {s.objective_id}")
        if s.slide_text:
            L.append("- **Slide text:**")
            L += [f"    - {t}" for t in s.slide_text]
        if s.prior_knowledge:
            L.append(f"- **Prior knowledge:** {'; '.join(s.prior_knowledge)}")
        if s.learning_objectives or s.concepts:
            L.append(f"- **Objectives / concepts:** {', '.join(s.learning_objectives) or '-'} / "
                     f"{', '.join(s.concepts) or '-'}")
        if s.key_points:
            L.append("- **Key points:** " + "; ".join(s.key_points))
        L.append(f"- **Explanation:** {s.explanation}")
        vis = f"{s.visual.kind}: {s.visual.description}"
        if s.visual.source_image_block:
            vis += f" (image {s.visual.source_image_block})"
        L.append(f"- **Visual:** {vis}")
        if s.code_block_ids:
            L.append(f"- **Code:** {', '.join(s.code_block_ids)}")
            for cid in s.code_block_ids[:2]:
                b = doc.block(cid)
                if b:
                    first = "\n".join(b.text.splitlines()[:6])
                    L.append(f"\n```{b.language or ''}\n{first}\n{'...' if b.text.count(chr(10)) >= 6 else ''}```\n")
        if s.supplementary:
            L.append(f"- **Supplementary (not in material):** {s.supplementary}")
        tn = s.teaching_notes
        if tn:
            L.append(f"- **Teaching intention:** {tn.intention}")
            for fb in tn.fallbacks:
                L.append(f"- **Fallback (instructor):** {fb}")
            L.append(f"- **Instructor explanation:** {tn.explanation}")
            if tn.visual_guidance:
                L.append(f"- **Visual guidance:** {tn.visual_guidance}")
            if tn.example:
                L.append(f"- **Example:** {tn.example}")
            if tn.interaction:
                it = tn.interaction
                L.append(f"- **Interaction ({it.mode.replace('_', ' ')}, {it.minutes:g} min):** {it.prompt} "
                         f"| purpose: {it.purpose} | instructions: {it.instructions} | expected: {it.expected_response} "
                         f"| debrief: {it.debrief}")
        else:
            L.append(f"- **Speaker notes:** {s.speaker_notes}")
        L.append(f"- **Sources:** {', '.join(s.source_refs) or '-'}")
        L.append(f"- **Transition:** {s.transition}")
        L.append("")
    return "\n".join(L)


def plan_hash(plan: SlidePlan) -> str:
    import hashlib

    return hashlib.sha256(json.dumps(plan.model_dump(), sort_keys=True).encode()).hexdigest()
