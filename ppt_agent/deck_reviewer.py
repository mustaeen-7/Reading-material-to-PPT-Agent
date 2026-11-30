"""Whole-deck pedagogical and technical review, and revision reporting (reusable for any course).

review_deck()            -> DeckReview (one LLM call over the full sequence, with course context)
review_report_md()       -> review_report.md
review_to_feedback()     -> structured feedback text for the plan-revision stage
revision_summary_md()    -> revision_summary.md (model's change list + deterministic before/after diff)
"""
from __future__ import annotations

import json
from string import Template

from pydantic import BaseModel

from ppt_agent.config import Profile, load_prompt
from ppt_agent.document import Document
from ppt_agent.review_schemas import DeckReview
from ppt_agent.schemas import PlanRevision, SlidePlan
from ppt_agent.session import prompt_block, running_times
from ppt_agent.technical_validator import on_slide_text

from ppt_agent.session import DECK_OFFSET as BOOKENDS  # noqa: E402


def serialise_deck(plan: SlidePlan, contents: dict[int, BaseModel], session: dict | None = None) -> str:
    out = []
    for s, (a, b) in zip(plan.slides, running_times(plan)):
        c = contents.get(s.number)
        slide_text = s.slide_text or ([on_slide_text(c)] if c is not None else [])
        notes = getattr(c, "speaker_notes", "") if c is not None else ""
        out.append({
            "deck_slide": s.number + BOOKENDS, "plan_slide": s.number, "title": s.title, "layout": s.layout,
            "section": s.section, "session_segment": s.session_segment, "clock": f"{a:g}-{b:g} min",
            "duration_minutes": s.duration_minutes, "teaching_method": s.teaching_method, "purpose": s.purpose,
            "key_points": s.key_points, "on_slide_text": slide_text, "visual": f"{s.visual.kind}: {s.visual.description}",
            "speaker_notes": notes or s.speaker_notes, "transition": s.transition, "sources": s.source_refs,
            "supplementary": s.supplementary, "prior_knowledge": s.prior_knowledge,
            "teaching_notes": s.teaching_notes.model_dump() if s.teaching_notes else None,
        })
    se = session or {}
    deck = {"presentation_title": se.get("title") or plan.deck_title,
            "course_module_unit": " / ".join(str(se[k]) for k in ("course", "module", "unit") if se.get(k)),
            "bookends": f"Deck slides 1-{BOOKENDS} (welcome, title card showing the presentation title and "
                        "course/module/unit) and the closing slide are generated automatically and are not timed; "
                        "the timed content slides below must add up to the session target.",
            "timed_total_minutes": sum(x.duration_minutes or 0 for x in plan.slides),
            "slides": out}
    return json.dumps(deck, indent=1, ensure_ascii=False)


def review_deck(plan: SlidePlan, contents: dict, doc: Document, profile: Profile, session: dict | None, llm,
                salt: str = "") -> DeckReview:
    prompt = Template(load_prompt("deck_review")).safe_substitute(
        profile=profile.prompt_block(), course_context=profile.course_context or "(not provided)",
        session=prompt_block(session), standards=load_prompt("teaching_standards"),
        deck=serialise_deck(plan, contents, session), document=doc.to_prompt_text())
    return llm.structured(task="deck_review", system=load_prompt("system"), user=prompt, schema=DeckReview, salt=salt)


def review_report_md(review: DeckReview, plan: SlidePlan, title: str, round_no: int | None = None) -> str:
    n_eff = sum(1 for s in review.slides if s.effective)
    counts = {p: sum(1 for s in review.slides for i in s.issues if i.priority == p) for p in ("high", "medium", "low")}
    L = [f"# Review report: {title}" + (f" (review round {round_no})" if round_no else ""), "",
         f"Slides reviewed: {len(review.slides)} content slides (deck numbering includes the welcome and title "
         f"slides). Effective as they are: {n_eff}. Issues: {counts['high']} high, {counts['medium']} medium, "
         f"{counts['low']} low.", "", "## Overall assessment", review.overall_assessment, "",
         "## Timing", review.timing_assessment, "", "## Practical session", review.practical_assessment, ""]
    if review.sequence_issues:
        L += ["## Sequence-level issues", "", "| Priority | Issue | Reason | Recommendation | Changes |", "|---|---|---|---|---|"]
        for k, i in enumerate(review.sequence_issues, 1):
            fid = f"R{round_no}-S{k:02d} " if round_no else ""
            L.append(f"| {fid}{i.priority} | {i.issue} | {i.reason} | {i.recommendation} | {', '.join(i.change_types)} |")
        L.append("")
    L += ["## Slide by slide", ""]
    for s in review.slides:
        mark = "✅ effective, no change needed" if s.effective and not s.issues else ""
        L += [f"### Slide {s.deck_slide}: {s.current_title} {mark}".rstrip(), "",
              f"- **Objective:** {s.learning_objective}", f"- **Prerequisites:** {s.prerequisites}",
              f"- **Title framing:** {s.title_framing} · **Speaker notes:** {s.notes_quality} · "
              f"**Visual helps:** {'yes' if s.visual_helps else 'no'} · "
              f"**Term introduced too early:** {'yes' if s.introduces_term_too_early else 'no'}"]
        for k, i in enumerate(s.issues, 1):
            fid = f"`R{round_no}-P{s.plan_slide:02d}-{k}` " if round_no else ""
            L.append(f"- {fid}**[{i.priority.upper()}] {i.issue}** — {i.reason} → *{i.recommendation}* "
                     f"(changes: {', '.join(i.change_types)})")
        if s.activity:
            a = s.activity
            L.append(f"- **Activity:** {a.description} — purpose: {a.purpose}; ready: {'yes' if a.students_ready else 'no'}; "
                     f"instructions clear: {'yes' if a.instructions_clear else 'no'}; expected answer clear: "
                     f"{'yes' if a.expected_response_clear else 'no'}; realistic time {a.realistic_minutes:g} min → "
                     f"**{a.recommendation}**")
        if s.transition_to_next:
            t = s.transition_to_next
            ok = "answered by the next slide" if t.answered_by_next_slide else f"**not answered** — missing: {t.missing_link}"
            L.append(f"- **Transition:** learned \"{t.student_just_learned}\" → natural question \"{t.natural_question}\" → {ok}")
        L.append("")
    if review.unresolved_questions:
        L += ["## Unresolved questions", ""] + [f"- {q}" for q in review.unresolved_questions]
    return "\n".join(L) + "\n"


def review_findings(review: DeckReview, round_no: int) -> list[dict]:
    """Every actionable review finding with a stable, unique id (deterministic numbering, not model-chosen):
    R<round>-S<nn> sequence issue · R<round>-P<slide>-<k> slide issue · R<round>-T<slide> unanswered transition ·
    R<round>-A<slide> activity recommendation · R<round>-N<slide> problem-framed title."""
    F: list[dict] = []
    add = lambda fid, kind, slide, prio, issue, rec: F.append(  # noqa: E731
        {"id": fid, "round": round_no, "kind": kind, "plan_slide": slide, "priority": prio, "issue": issue,
         "recommendation": rec})
    for k, i in enumerate(review.sequence_issues, 1):
        add(f"R{round_no}-S{k:02d}", "sequence", None, i.priority, i.issue, i.recommendation)
    for s in review.slides:
        n = s.plan_slide
        for k, i in enumerate(s.issues, 1):
            add(f"R{round_no}-P{n:02d}-{k}", "slide", n, i.priority, i.issue, i.recommendation)
        t = s.transition_to_next
        if t and not t.answered_by_next_slide:
            add(f"R{round_no}-T{n:02d}", "transition", n, "medium", f'students will ask "{t.natural_question}"',
                f"missing: {t.missing_link}")
        if s.activity and s.activity.recommendation != "keep":
            add(f"R{round_no}-A{n:02d}", "activity", n, "medium", s.activity.description, s.activity.recommendation)
        if s.title_framing == "negative_or_problem_framed":
            add(f"R{round_no}-N{n:02d}", "title", n, "low", f"title '{s.current_title}' is problem-framed",
                f"reframe '{s.current_title}' constructively")
    return F


_ORDER = {"high": 0, "medium": 1, "low": 2}


def review_to_feedback(review: DeckReview, min_priority: str = "low", round_no: int = 1) -> str:
    keep = [f for f in review_findings(review, round_no) if _ORDER[f["priority"]] <= _ORDER[min_priority]]
    L = ["Findings of the whole-deck review (apply them; slide numbers are PLAN numbers). Answer EVERY finding id "
         "in `finding_responses`:", ""]
    for f in keep:
        where = f"plan slide {f['plan_slide']}" if f["plan_slide"] else "sequence"
        L.append(f"- [{f['id']} | {where} | {f['kind']}, {f['priority']}] {f['issue']} -> {f['recommendation']}")
    return "\n".join(L)


def finding_ledger(findings: list[dict], rev: PlanRevision) -> dict:
    """Deterministic accounting of the revision against the review: every finding gets a response or is flagged."""
    by_id = {r.finding_id.strip(): r for r in rev.finding_responses}
    ids = {f["id"] for f in findings}
    rows = []
    for f in findings:
        r = by_id.get(f["id"])
        rows.append({**f, "status": r.status if r else "no_response", "revised_slides": r.revised_slides if r else [],
                     "change": r.change if r else "", "reason": r.reason if r else
                     "The revision returned no response for this finding."})
    unresolved = [r["id"] for r in rows if r["status"] != "addressed"]
    counts = {s: sum(1 for r in rows if r["status"] == s)
              for s in ("addressed", "partially_addressed", "not_addressed", "no_response")}
    return {"findings": len(findings), "counts": counts, "rows": rows, "unresolved": unresolved,
            "unknown_response_ids": sorted(set(by_id) - ids)}


def ledger_md(ledger: dict) -> list[str]:
    c = ledger["counts"]
    L = [f"{ledger['findings']} findings: {c['addressed']} addressed, {c['partially_addressed']} partially addressed, "
         f"{c['not_addressed']} not addressed, **{c['no_response']} with no response**.", "",
         "| Finding | Slide | Priority | Finding | Response | Revised slides | Change / reason |", "|---|---|---|---|---|---|---|"]
    for r in ledger["rows"]:
        mark = r["status"] if r["status"] == "addressed" else f"**{r['status']}**"
        detail = r["change"] if r["status"] == "addressed" else (r["change"] + " — " if r["change"] else "") + r["reason"]
        L.append(f"| {r['id']} | {r['plan_slide'] or '—'} | {r['priority']} | {_cell(r['issue'])} | {mark} | "
                 f"{', '.join(map(str, r['revised_slides'])) or '—'} | {_cell(detail)} |")
    if ledger["unknown_response_ids"]:
        L += ["", "Responses to ids that the review did not raise (ignored): " + ", ".join(ledger["unknown_response_ids"])]
    return L


def _cell(s: str) -> str:
    return " ".join(str(s).split()).replace("|", "\\|")


def revision_summary_md(old: SlidePlan, new: SlidePlan, rev: PlanRevision, review: DeckReview | None,
                        ledger: dict | None = None) -> str:
    L = ["# Revision summary", "", rev.change_summary, "",
         f"Slides: {len(old.slides)} → {len(new.slides)} content slides. Planned time: "
         f"{sum(s.duration_minutes or 0 for s in old.slides):g} → {sum(s.duration_minutes or 0 for s in new.slides):g} min.", "",
         "## Changes", "", "| New | Old | What changed | Why |", "|---|---|---|---|"]
    for c in rev.changes:
        L.append(f"| {c.new_slide or '—'} | {c.old_slide or '—'} | {c.change} | {c.reason} |")
    L += ["", "## Retained without changes", ""]
    L += [", ".join(str(n) for n in rev.retained_without_changes) or "None"]
    # before/after titles, paired by the revision's own old->new mapping (falls back to identical titles)
    old_by_no = {x.number: x for x in old.slides}
    new_to_old: dict[int, list[int]] = {}
    for c in rev.changes:
        if c.new_slide and c.old_slide:
            new_to_old.setdefault(c.new_slide, []).append(c.old_slide)
    L += ["", "## Title comparison", "", "| Revised slide | Previous slide(s) | Title change |", "|---|---|---|"]
    used: set[int] = set()
    for x in new.slides:
        olds = new_to_old.get(x.number) or [o.number for o in old.slides if o.title == x.title][:1]
        used.update(olds)
        prev = "; ".join(f"{o}. {old_by_no[o].title}" for o in olds if o in old_by_no) or "(new slide)"
        same = len(olds) == 1 and olds[0] in old_by_no and old_by_no[olds[0]].title == x.title
        L.append(f"| {x.number}. {x.title} | {prev} | {'unchanged' if same else ('merged' if len(olds) > 1 else 'retitled') if olds else 'new'} |")
    dropped = [o for o in old.slides if o.number not in used]
    if dropped:
        L += ["", "Previous slides not carried into any revised slide: "
              + "; ".join(f"{o.number}. {o.title}" for o in dropped)]
    if ledger:
        L += ["", "## Review findings and how the revision answered each one", ""] + ledger_md(ledger)
    elif review:
        L += ["", "## Review issues and how they were handled", "",
              f"The review raised {sum(len(s.issues) for s in review.slides) + len(review.sequence_issues)} issues; "
              "see review_report.md. Each change above states the reason it was made."]
    unresolved = list(rev.unresolved_questions) + (list(review.unresolved_questions) if review else [])
    L += ["", "## Unresolved technical or source questions", ""] + ([f"- {q}" for q in dict.fromkeys(unresolved)] or ["None."])
    return "\n".join(L) + "\n"
