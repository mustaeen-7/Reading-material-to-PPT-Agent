"""Cold-read learner review: a beginner reads each slide seeing only the earlier slides plus this one.

Only a critical finding on a slide that gives no context blocks approval; all other findings are advisory and are
listed in the report (owner decision, improvement spec section 11.3).
"""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from string import Template

from pydantic import BaseModel

from ppt_agent.config import Profile, load_prompt
from ppt_agent.review_schemas import LearnerSlideReview, is_blocking
from ppt_agent.schemas import SlidePlan
from ppt_agent.technical_validator import on_slide_text

log = logging.getLogger("ppt_agent.learner_review")

DEFAULT_LEVEL = ("A university student with basic English and basic Python, new to robotics, Linux and ROS 2. "
                 "You know only what the earlier slides taught you.")


def student_view(plan_slide, content: BaseModel | None) -> str:
    """What a student sees on the slide: title, on-slide text and the Remember line (never notes or instructor text)."""
    body = on_slide_text(content) if content is not None else "\n".join(plan_slide.slide_text)
    rem = (getattr(content, "remember", "") or "").strip() if content is not None else (plan_slide.remember or "")
    return f"TITLE: {plan_slide.title}\n{body}" + (f"\nREMEMBER: {rem}" if rem and rem not in body else "")


def review_slide(plan: SlidePlan, idx: int, contents: dict, profile: Profile, llm, level: str = DEFAULT_LEVEL,
                 salt: str = "") -> LearnerSlideReview:
    s = plan.slides[idx]
    earlier = "\n\n".join(f"[{p.number}] " + student_view(p, contents.get(p.number)) for p in plan.slides[:idx]) \
        or "(this is the first slide)"
    taught = "; ".join(f"{t.term} = {t.meaning}" for p in plan.slides[:idx] for t in p.new_terms) or "(none yet)"
    prompt = Template(load_prompt("learner_review")).safe_substitute(
        learner_level=level, earlier_slides=earlier, taught_terms=taught, number=s.number, layout=s.layout,
        slide=student_view(s, contents.get(s.number)), image_note="")
    return llm.structured(task=f"learner_review_s{s.number:02d}", system=load_prompt("system"), user=prompt,
                          schema=LearnerSlideReview, salt=salt)


def review_deck(plan: SlidePlan, contents: dict, profile: Profile, llm, level: str = DEFAULT_LEVEL,
                max_workers: int = 6, salt: str = "") -> dict[int, LearnerSlideReview]:
    idxs = [i for i, s in enumerate(plan.slides) if s.layout != "section"]
    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        res = list(ex.map(lambda i: review_slide(plan, i, contents, profile, llm, level, salt), idxs))
    return {plan.slides[i].number: r for i, r in zip(idxs, res)}


def blocking_slides(reviews: dict[int, LearnerSlideReview]) -> list[int]:
    return sorted(n for n, r in reviews.items() if is_blocking(r))


def report_md(plan: SlidePlan, reviews: dict[int, LearnerSlideReview]) -> str:
    titles = {s.number: s.title for s in plan.slides}
    L = ["# Cold-read learner review", "",
         f"Slides read: {len(reviews)}. **Blocking (critical, no context):** {blocking_slides(reviews) or 'none'}. "
         "All other findings are advisory.", "",
         "| Slide | Title | Severity | About | Why it matters | Remember | Not understood |", "|---|---|---|---|---|---|---|"]
    for n, r in sorted(reviews.items()):
        L.append(f"| {n} | {titles[n]} | {r.severity} | {r.about or '?'} | {r.why_it_matters or '?'} | "
                 f"{r.remember or '?'} | {', '.join(r.not_understood) or '-'} |")
    return "\n".join(L) + "\n"


# ------------------------------------------------------------------ cold read inside the vision review

IMAGE_NOTE = ("\nA picture of the slide as it is drawn is attached. It shows what you see. Judge only from the picture "
              "and the text above. The speaker notes are not given to you.\n")


def _deck_student_text(sl: dict) -> str:
    from ppt_agent.quality_checker import slide_text_for_review
    return f"TITLE: {sl.get('title', '')}\n{slide_text_for_review(sl) or '(no text)'}"


def cold_read_vision(spec: dict, measure: dict, plan: SlidePlan, llm, model: str | None, only: set[int] | None = None,
                     level: str = DEFAULT_LEVEL, max_workers: int = 4) -> tuple[list[dict], dict[int, LearnerSlideReview]]:
    """The cold read on the RENDERED slides (part of the vision review). The reader sees the slide image, its on-slide
    text and the earlier slides' text; never the notes. Returns (QA issues in deck numbering, reviews by deck number).
    critical with no context = error (the fix loop regenerates the slide); major = warning; minor with unknown words =
    info. Everything except the critical case is advisory."""
    from ppt_agent.quality_checker import _issue
    taught_by_plan = {s.number: s.new_terms for s in plan.slides}
    slides = spec["slides"]
    jobs = []
    for i, (sl, m) in enumerate(zip(slides, measure["slides"])):
        if not sl.get("plan_slide") or sl["layout"] == "section" or (only is not None and sl["number"] not in only):
            continue
        jobs.append((i, sl, m))

    def work(job):
        i, sl, m = job
        earlier = [x for x in slides[:i] if x.get("plan_slide") and x["layout"] != "section"]
        earlier_txt = "\n\n".join(f"[{x['number']}] " + _deck_student_text(x) for x in earlier) or "(this is the first slide)"
        taught = "; ".join(f"{t.term} = {t.meaning}" for x in earlier for t in taught_by_plan.get(x["plan_slide"], [])) \
            or "(none yet)"
        prompt = Template(load_prompt("learner_review")).safe_substitute(
            learner_level=level, earlier_slides=earlier_txt, taught_terms=taught, number=sl["number"],
            layout=sl["layout"], slide=_deck_student_text(sl), image_note=IMAGE_NOTE)
        try:
            r = llm.structured(task=f"cold_read_s{sl['number']:02d}", system=load_prompt("system"), user=prompt,
                               schema=LearnerSlideReview, model=model, images=[m["image"]])
            return sl["number"], r
        except Exception as e:  # noqa: BLE001
            return sl["number"], e

    issues: list[dict] = []
    reviews: dict[int, LearnerSlideReview] = {}
    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        for n, r in ex.map(work, jobs):
            if isinstance(r, Exception):
                issues.append(_issue("info", "cold_read_unavailable", f"Cold read failed: {type(r).__name__}", n,
                                     source="cold_read", fixable=False))
                continue
            reviews[n] = r
            words = ", ".join(r.not_understood[:6])
            if is_blocking(r):
                issues.append(_issue("error", "cold_read_blocking",
                                     "A beginner reading this slide cold cannot tell what it is about or why it matters. "
                                     + (f"Suggestion: {r.suggestion}" if r.suggestion else ""), n, source="cold_read",
                                     fixable=True))
            elif r.severity == "major":
                parts = ["cannot say what it is about" if not r.about_answerable else "",
                         "does not say why it matters" if not r.why_answerable else "",
                         "no clear takeaway" if not r.remember_answerable else "",
                         f"not understood: {words}" if words else ""]
                issues.append(_issue("warning", "cold_read_major", "Cold read: " + "; ".join(x for x in parts if x), n,
                                     source="cold_read", fixable=False))
            elif r.severity == "minor" and words:
                issues.append(_issue("info", "cold_read_minor", f"Cold read: hard words or long sentences: {words}", n,
                                     source="cold_read", fixable=False))
    return issues, reviews


def deck_report_md(spec: dict, reviews: dict[int, LearnerSlideReview]) -> str:
    titles = {s["number"]: s["title"] for s in spec["slides"]}
    blocking = sorted(n for n, r in reviews.items() if is_blocking(r))
    L = ["# Cold-read review of the rendered slides", "",
         f"Slides read: {len(reviews)}. **Blocking (critical, no context):** {blocking or 'none'}. "
         "All other findings are advisory.", "",
         "| Slide | Title | Severity | About | Why it matters | Remember | Not understood |", "|---|---|---|---|---|---|---|"]
    for n, r in sorted(reviews.items()):
        L.append(f"| {n} | {titles.get(n, '')} | {r.severity} | {r.about or '?'} | {r.why_it_matters or '?'} | "
                 f"{r.remember or '?'} | {', '.join(r.not_understood) or '-'} |")
    return "\n".join(L) + "\n"
