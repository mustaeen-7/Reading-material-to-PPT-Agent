"""Whole-deck review and review-driven revision (fake LLM, no network, no rendering)."""
import json
from pathlib import Path

import pytest

from ppt_agent import pipeline as P
from ppt_agent.deck_reviewer import review_report_md, review_to_feedback, serialise_deck
from ppt_agent.pedagogical_validator import validate_plan
from ppt_agent.review_schemas import DeckReview
from ppt_agent.schemas import SlidePlan, TeachingNotes
from ppt_agent.session import timing_guide_md

from tests.test_pipeline_fake import IOT, make_fake

pytestmark = pytest.mark.skipif(not IOT.exists(), reason="benchmark missing")

NOTES = {"intention": "Learners see why X", "explanation": "Say it plainly first", "visual_guidance": "Point at the LED",
         "example": None, "transition": "So how do we ...?",
         "interaction": {"mode": "instructor_question", "prompt": "What happens if ...?", "purpose": "check C1",
                         "instructions": "Answer aloud", "expected_response": "The LED stays off", "minutes": 1.0,
                         "debrief": "Right - that leads to ..."}}


def _review(plan: SlidePlan) -> dict:
    slides = []
    for s in plan.slides:
        slides.append({"deck_slide": s.number + 2, "plan_slide": s.number, "current_title": s.title,
                       "learning_objective": "o", "prerequisites": "p", "introduces_term_too_early": False,
                       "effective": s.number != 2, "title_framing": "negative_or_problem_framed" if s.number == 2 else "neutral",
                       "notes_quality": "good", "visual_helps": True,
                       "issues": [{"issue": "Term used before it is explained", "reason": "beginners", "recommendation":
                                   "Explain in plain words first", "priority": "high", "change_types": ["content"]}]
                       if s.number == 2 else [],
                       "transition_to_next": {"student_just_learned": "a", "natural_question": "why b?",
                                              "answered_by_next_slide": s.number != 3, "missing_link": "bridge"},
                       "activity": None})
    return {"overall_assessment": "ok", "sequence_issues": [], "slides": slides, "timing_assessment": "t",
            "practical_assessment": "p", "unresolved_questions": ["Is the pin numbering board-specific?"]}


def _setup(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "RUNS_DIR", tmp_path)
    run = P.Run.create(str(IOT), "applied_iot", run_id="rev")
    doc = run.parse()
    fake = make_fake(doc)
    run.set_llm(fake)
    run.analyze()
    run.make_plan()
    return run, fake


def test_review_report_and_review_driven_revision(tmp_path, monkeypatch):
    run, fake = _setup(tmp_path, monkeypatch)
    old = run.plan()
    fake.responders["deck_review"] = lambda *_: _review(old)
    seen = {}

    def revise(system, user, schema):
        seen["user"] = user
        new = old.model_copy(deep=True)
        new.slides[1].title = "Signals in Two Levels"
        new.slides[1].teaching_notes = TeachingNotes.model_validate(NOTES)
        return {"change_summary": "Reframed slide 2.",
                "changes": [{"new_slide": 2, "old_slide": 2, "change": "Retitled", "reason": "constructive framing"}],
                "retained_without_changes": [1, 3], "unresolved_questions": [],
                "finding_responses": [{"finding_id": "R1-P02-1", "status": "addressed", "revised_slides": [2],
                                       "change": "Explained in plain words first", "reason": "done"}],
                "plan": new.model_dump()}
    fake.responders["revise_plan"] = revise

    review = run.review()
    assert isinstance(review, DeckReview)
    md = run.p("03_plan", "review_report.md").read_text(encoding="utf-8")
    assert "[HIGH] Term used before it is explained" in md and "effective, no change needed" in md
    assert "**not answered**" in md                     # slide 3 transition gap is visible
    task, prompt = next(c for c in fake.calls if c[0] == "deck_review")
    assert '"plan_slide": 1' in prompt and "Reading material" in prompt

    plan, summary = run.revise("Unit brief: keep the hands-on part.", with_review=True)
    assert "Unit brief" in seen["user"] and "Explain in plain words first" in seen["user"]
    assert "reframe" in seen["user"] and "missing: bridge" in seen["user"]
    assert plan.slides[1].title == "Signals in Two Levels"
    rs = run.p("03_plan", "revision_summary.md").read_text(encoding="utf-8")
    assert "Retitled" in rs and "Is the pin numbering board-specific?" in rs and "Signals in Two Levels" in rs
    assert not run.p("03_plan", "approval.json").exists()   # revision always needs a fresh approval
    pm = run.p("03_plan", "slide_plan.md").read_text(encoding="utf-8")
    assert "Expected response" in pm or "expected: The LED stays off" in pm


def test_feedback_filter_by_priority():
    plan = SlidePlan.model_validate({"deck_title": "d", "module_title": "m", "planning_rationale": "r",
                                     "coverage_notes": "c", "slides": []})
    rv = DeckReview.model_validate({"overall_assessment": "", "sequence_issues": [
        {"issue": "minor", "reason": "r", "recommendation": "polish", "priority": "low", "change_types": ["content"]},
        {"issue": "order", "reason": "r", "recommendation": "swap 3 and 4", "priority": "high", "change_types": ["order"]}],
        "slides": [], "timing_assessment": "", "practical_assessment": "", "unresolved_questions": []})
    assert "polish" in review_to_feedback(rv) and "polish" not in review_to_feedback(rv, "medium")
    assert "swap 3 and 4" in review_to_feedback(rv, "high")
    assert "Review report" in review_report_md(rv, plan, "T")
    d = json.loads(serialise_deck(plan, {}, {"title": "T1", "course": "C", "unit": "U"}))
    assert d["presentation_title"] == "T1" and d["course_module_unit"] == "C / U" and d["slides"] == []


def test_validator_flags_negative_titles_and_incomplete_interactions(tmp_path, monkeypatch):
    run, _ = _setup(tmp_path, monkeypatch)
    plan = run.plan()
    plan.slides[0].title = "Why Robots Fail"
    plan.slides[1].teaching_notes = TeachingNotes.model_validate(
        {**NOTES, "interaction": {**NOTES["interaction"], "debrief": " ", "minutes": 99}})
    plan.slides[1].duration_minutes = 2
    codes = {(f["code"], f["slide"]) for f in validate_plan(plan, run.analysis(), run.document(), run.settings)}
    assert ("negative_title", 1) in codes
    assert ("interaction_incomplete", 2) in codes and ("interaction_time", 2) in codes
    assert ("teaching_notes_missing", 4) in codes and ("teaching_notes_missing", 3) not in codes           # once structured notes are used, every slide needs them


def test_timing_guide_renders_structured_notes_and_practical():
    plan = SlidePlan.model_validate({"deck_title": "d", "module_title": "m", "planning_rationale": "r", "coverage_notes": "c",
                                     "slides": [{"number": 1, "title": "T", "section": "S", "layout": "concept",
                                                 "stage": "concept", "purpose": "p", "learning_objectives": [], "concepts": [],
                                                 "key_points": [], "explanation": "", "visual": {"kind": "none", "description": "",
                                                                                                "source_image_block": None},
                                                 "code_block_ids": [], "speaker_notes": "", "source_refs": [],
                                                 "supplementary": None, "transition": "old", "duration_minutes": 5,
                                                 "teaching_method": "explanation", "teaching_notes": NOTES,
                                                 "prior_knowledge": ["ROS2 topics (Module 1)"]}]})
    md = timing_guide_md(plan, {"target_minutes": 5, "title": "x",
                                "practical": {"prerequisites": ["Ubuntu 22.04 + ROS2 Humble"],
                                              "fallback": ["Instructor demo from a recording"]}})
    for s in ("Ubuntu 22.04 + ROS2 Humble", "Instructor demo from a recording", "Expected response: The LED stays off",
              "Debrief:", "Point to:** Point at the LED", "ROS2 topics (Module 1)", "So how do we ...?"):
        assert s in md, s
    assert "old" not in md.split("Transition:**")[-1]
