"""Improvement spec, Phase 1: schemas, profile, prompts, quiz layout, student notes, cold-read reviewer.

All tests use the stand-in model (FakeLLM) or no model: they cost nothing and prove only that the code and prompts are
wired correctly, not that a real model follows the instructions."""
import json
from pathlib import Path
from string import Template

import pytest

from ppt_agent import learner_reviewer
from ppt_agent.config import PROMPTS_DIR, ROOT, load_profile, load_prompt, load_theme
from ppt_agent.content_generator import generate_one
from ppt_agent.llm import FakeLLM
from ppt_agent.ppt_renderer import node_available, render_pptx
from ppt_agent.render_spec import _notes, build_spec, instructor_notes
from ppt_agent.review_schemas import LearnerSlideReview, is_blocking
from ppt_agent.schemas import (CONTENT_MODELS, LAYOUT_GUIDE, LAYOUTS, ConceptContent, DocumentAnalysis, PlannedSlide,
                               QuizContent, SlidePlan)
from ppt_agent.session import timing_guide_md


def _slide(n, layout="concept", **kw):
    base = dict(number=n, title=f"Slide {n}", section="S", layout=layout, stage="concept", purpose="p",
                learning_objectives=[], concepts=[], key_points=["k"], explanation="e",
                visual={"kind": "none", "description": "d", "source_image_block": None}, code_block_ids=[],
                speaker_notes="point here", source_refs=["B0001"], supplementary=None, transition="t")
    base.update(kw)
    return PlannedSlide.model_validate(base)


def _plan(slides):
    return SlidePlan(deck_title="D", module_title="M", planning_rationale="r", coverage_notes="c", slides=slides)


# ------------------------------------------------------------------ schemas

def test_old_plan_slide_and_analysis_still_load():
    s = _slide(1)   # no new keys given: the backfill supplies them
    assert s.new_terms == [] and s.part is None and s.remember is None and s.hands_on_origin is None
    assert _plan([s]).shortened_or_deferred == []
    an = DocumentAnalysis.model_validate({
        "title": "t", "short_title": "t", "summary": "s", "environment": "e", "learning_objectives": [],
        "prerequisites": [], "sections": [], "examples": [], "activities": [], "visual_references": [],
        "repeated_content": [], "conflicts": [], "gaps": [],
        "concepts": [{"id": "C1", "name": "n", "importance": "major", "definition": "d", "why_it_matters": "w",
                      "depends_on": [], "jargon": [], "source_refs": []}]})
    assert an.concepts[0].tier == "core", "untagged concepts are treated as core (never cut)"
    assert an.learner_story.steps == [] and an.non_learner_blocks == [] and an.hands_on_gaps == []


def test_old_content_loads_and_new_fields_are_required_for_new_output():
    old = {"title": "T", "term": "x", "definition": "d", "analogy": "a", "key_facts": [], "insight": None,
           "visual": {"kind": "none", "illustration_prompt": None, "source_image_block": None, "alt": ""},
           "speaker_notes": "n"}
    c = ConceptContent.model_validate(old)
    assert c.narration_notes == "" and c.remember == "" and c.new_terms == []
    # strict structured outputs: every new field is a required property of the model's JSON schema
    req = set(ConceptContent.model_json_schema()["required"])
    assert {"why_it_matters", "remember", "new_terms", "think_first", "narration_notes"} <= req


def test_quiz_layout_is_registered_everywhere():
    assert "quiz" in LAYOUTS and "quiz" in CONTENT_MODELS and "quiz" in LAYOUT_GUIDE
    assert set(CONTENT_MODELS) == set(LAYOUTS)
    assert "questions" not in " ".join(QuizContent.model_fields), "the agent writes no quiz questions"


def test_all_json_schemas_build():
    for m in list(CONTENT_MODELS.values()) + [SlidePlan, DocumentAnalysis, LearnerSlideReview]:
        json.dumps(m.model_json_schema())


# ------------------------------------------------------------------ profile

def test_profile_example_launch_is_in_the_prompt_and_reading_wins():
    p = load_profile("ros2_essentials")
    assert p.example_launch == "ros2 launch amr_bot amr_warehouse.launch.py"
    block = p.prompt_block()
    assert "amr_warehouse.launch.py" in block and "reading always wins" in block
    assert any("Never invent a robot, package, launch file" in r for r in p.technical_rules)
    assert "EXAMPLE ROBOT LAUNCH" not in load_profile("applied_iot").prompt_block()


# ------------------------------------------------------------------ prompts

def test_prompts_carry_the_new_rules():
    ts = load_prompt("teaching_standards")
    for needle in ("Need before term", "No forward references", "At most 2 new terms", "never cut", "American English",
                   "Quiz A", "Never write quiz questions", "IDE is open and nothing is running", "Proposed: needs IDE test",
                   "Names: never invent"):
        assert needle.lower() in ts.lower(), needle
    assert "learner_story" in load_prompt("analyze") and "non_learner_blocks" in load_prompt("analyze")
    assert "hands_on_gaps" in load_prompt("analyze")
    assert "narration_notes" in load_prompt("slide_content")
    lr = load_prompt("learner_review")
    for ph in ("$earlier_slides", "$slide", "$learner_level", "$taught_terms"):
        assert ph in lr
    assert "critical" in lr


def test_golden_example_is_substituted_into_plan_and_content_prompts():
    g = load_prompt("golden_example")
    assert "Light Switch vs a Dimmer" in g
    for name in ("plan", "slide_content"):
        assert "$golden_example" in load_prompt(name)
    out = Template(load_prompt("plan")).safe_substitute(golden_example=g)
    assert "$golden_example" not in out and "Light Switch vs a Dimmer" in out


# ------------------------------------------------------------------ quiz content: deterministic, no model call

def test_quiz_slide_is_built_from_the_plan_without_a_model_call():
    q1 = _slide(2, "quiz", part=1, quiz_covers=["Pose", "Mapping"], title="Quiz Time!")
    q2 = _slide(4, "quiz", part=2, quiz_covers=["Loop closure", "Frames"], title="Quiz Time!")
    plan = _plan([_slide(1), q1, _slide(3), q2])
    llm = FakeLLM({})   # any model call would raise: there is no responder
    a = generate_one(plan, 1, doc=None, profile=load_profile("ros2_essentials"), llm=llm)
    b = generate_one(plan, 3, doc=None, profile=load_profile("ros2_essentials"), llm=llm)
    assert (a.quiz_name, a.covers) == ("Classroom Quiz A", ["Pose", "Mapping"])
    assert (b.quiz_name, b.covers) == ("Classroom Quiz B", ["Loop closure", "Frames"])
    assert llm.calls == []


def test_terms_taught_so_far_reach_the_content_prompt():
    from ppt_agent.content_generator import _neighbours
    plan = _plan([_slide(1, new_terms=[{"term": "LiDAR", "meaning": "laser distance sensor"}]),
                  _slide(2, new_terms=[{"term": "pose", "meaning": "position and direction"}])])
    text = _neighbours(plan, 1)
    assert "LiDAR (laser distance sensor)" in text and "Terms this slide defines for the first time: pose" in text


# ------------------------------------------------------------------ student notes versus instructor guide

def _concept(**kw):
    base = {"title": "T", "term": "x", "definition": "d", "analogy": "a", "key_facts": [], "insight": None,
            "visual": {"kind": "none", "illustration_prompt": None, "source_image_block": None, "alt": ""},
            "speaker_notes": "Point to the wall.", "why_it_matters": "A map shows where things are.",
            "remember": "A map tells the robot where things are.", "new_terms": [], "think_first": None,
            "narration_notes": "A robot needs a map. The map shows walls."}
    base.update(kw)
    return ConceptContent.model_validate(base)


def test_student_notes_contain_only_narration_and_no_instructor_labels():
    from ppt_agent.technical_validator import PRACTICAL_LAYOUTS
    s = _slide(1, supplementary="an analogy", teaching_notes={
        "fallbacks": ["No simulation: show the recorded video."], "intention": "i", "explanation": "e",
        "visual_guidance": None, "example": None, "interaction": None, "transition": "t"})
    notes = _notes(s, _concept(), None, load_profile("ros2_essentials"))
    assert notes == "A robot needs a map. The map shows walls."
    for banned in ("INTENTION", "POINT TO", "Sources", "Supplementary", "NOT EXECUTED"):
        assert banned not in notes
    extra = instructor_notes(s, _concept())
    assert extra["say_or_point"] == ("POINT TO", "Point to the wall.") and extra["supplementary"] == "an analogy"
    assert extra["fallbacks"] == ["No simulation: show the recorded video."] and "sources" in extra
    term = _slide(2, "terminal")
    assert "NOT EXECUTED" in instructor_notes(term, None)["verification_status"]
    assert "terminal" in PRACTICAL_LAYOUTS


def test_old_content_keeps_the_old_notes_format():
    s = _slide(1)
    old = _concept(narration_notes="", remember="")
    notes = _notes(s, old, None, load_profile("ros2_essentials"))
    assert "Sources: B0001" in notes   # unchanged behaviour for decks built before the spec


def test_remember_line_takes_the_insight_place_in_the_spec():
    plan = _plan([_slide(1)])
    spec = build_spec(plan, {1: _concept()}, doc=None, analysis=None, profile=load_profile("ros2_essentials"),
                      theme=load_theme("nxtwave"), illustrations={})
    sl = [x for x in spec["slides"] if x.get("plan_slide") == 1][0]
    assert sl["content"]["insight"] == {"icon": "idea", "text": "A map tells the robot where things are."}
    assert sl["notes"] == "A robot needs a map. The map shows walls."


def test_instructor_guide_gets_the_facilitation_material():
    s = _slide(1, slide_goal="After this slide the student can say why a robot needs a map.",
               hands_on_origin="proposed", teaching_notes={
                   "fallbacks": ["Show the recorded demo."], "intention": "i", "explanation": "e",
                   "visual_guidance": None, "example": None, "interaction": None, "transition": "t"})
    session = {"target_minutes": 60, "title": "T", "course": "C", "module": "M", "unit": "U"}
    md = timing_guide_md(_plan([s]), session, None, None, {1: _concept()})
    for needle in ("After this slide the student can say", "Proposed: needs IDE test", "Show the recorded demo.",
                   "Point to (as built):", "**Sources:** B0001"):
        assert needle in md, needle


# ------------------------------------------------------------------ quiz layout renders

@pytest.mark.skipif(not node_available(), reason="node/pptxgenjs not available")
def test_quiz_slide_renders_with_covers(tmp_path):
    from pptx import Presentation
    spec = {"theme": load_theme("nxtwave"), "meta": {"title": "t"}, "slides": [
        {"number": 1, "layout": "quiz", "title": "Quiz Time!", "label": "", "plan_slide": None,
         "content": {"title": "Quiz Time!", "quiz_name": "Classroom Quiz A", "covers": ["Pose", "Mapping", "SLAM"],
                     "remember": "Think back to what you learned in Part 1.", "speaker_notes": "n"}}]}
    out = tmp_path / "q.pptx"
    manifest = render_pptx(spec, out)
    assert not [w for w in manifest["slides"][0].get("warnings", []) if "error" in str(w).lower()]
    shapes = [sh for sh in Presentation(str(out)).slides[0].shapes if sh.has_text_frame]
    texts = " | ".join(sh.text_frame.text for sh in shapes)
    assert "Quiz Time!" in texts and "Classroom Quiz A" in texts
    # spec 17.5: one objective label per line (each label is its own text box), a real Remember sentence, no picture box
    assert all(lbl in [sh.text_frame.text for sh in shapes] for lbl in ("Pose", "Mapping", "SLAM"))
    assert "Think back to what you learned in Part 1." in texts and "?" not in texts


# ------------------------------------------------------------------ cold-read learner reviewer

def _review(**kw):
    base = dict(about="x", about_answerable=True, why_it_matters="y", why_answerable=True, remember="z",
                remember_answerable=True, not_understood=[], severity="none", suggestion=None)
    base.update(kw)
    return LearnerSlideReview.model_validate(base)


def test_only_critical_without_context_blocks():
    assert not is_blocking(_review())
    assert not is_blocking(_review(severity="major", remember_answerable=False))
    assert not is_blocking(_review(severity="critical", about_answerable=True, why_answerable=False)), \
        "critical but the slide still says what it is about: advisory"
    assert is_blocking(_review(severity="critical", about_answerable=False, why_answerable=False))


def test_cold_read_sees_only_earlier_slides_and_no_notes():
    plan = _plan([_slide(1, new_terms=[{"term": "map", "meaning": "a drawing from above"}]), _slide(2), _slide(3)])
    contents = {1: _concept(title="T1", definition="FIRST-SLIDE-TEXT"), 2: _concept(definition="SECOND-SLIDE-TEXT"),
                3: _concept(definition="THIRD-SLIDE-TEXT")}
    llm = FakeLLM({"learner_review_s*": lambda *_: _review()})
    r = learner_reviewer.review_slide(plan, 1, contents, load_profile("ros2_essentials"), llm)
    assert r.severity == "none"
    user = llm.calls[0][1]
    assert "FIRST-SLIDE-TEXT" in user and "SECOND-SLIDE-TEXT" in user
    assert "THIRD-SLIDE-TEXT" not in user, "later slides are never shown"
    assert "Point to the wall" not in user and "narration" not in user.lower(), "notes are never shown"
    assert "map = a drawing from above" in user


def test_review_deck_skips_section_dividers_and_reports_blocking():
    plan = _plan([_slide(1), _slide(2, "section"), _slide(3)])
    contents = {1: _concept(), 3: _concept(), 2: None}

    def responder(system, user, schema):
        bad = "Slide 3 " in user
        return _review(severity="critical", about_answerable=False, why_answerable=False) if bad else _review()

    llm = FakeLLM({"learner_review_s*": responder})
    reviews = learner_reviewer.review_deck(plan, contents, load_profile("ros2_essentials"), llm)
    assert sorted(reviews) == [1, 3]
    assert learner_reviewer.blocking_slides(reviews) == [3]
    assert "Blocking (critical, no context):** [3]" in learner_reviewer.report_md(plan, reviews)


# ------------------------------------------------------------------ analyser sanitising

def test_analyser_drops_unknown_blocks_and_core_shortening_candidates():
    from ppt_agent.document import Block, Document
    from ppt_agent.document_analyzer import analyze

    doc = Document(title="D", source_path="x", source_format="markdown", blocks=[Block(id="B0001", type="paragraph", text="hello"),
                                                  Block(id="B0002", type="paragraph", text="author note")])
    raw = {"title": "t", "short_title": "t", "summary": "s", "environment": "e", "learning_objectives": [],
           "objectives": [{"id": "O1", "label": "o", "text": "o", "explicit": True, "source_refs": []}],
           "prerequisites": [], "sections": [], "examples": [], "activities": [], "visual_references": [],
           "repeated_content": [], "conflicts": [], "gaps": [],
           "concepts": [{"id": "C1", "tier": "core", "objective_id": "O1", "name": "a", "importance": "major",
                         "definition": "d", "why_it_matters": "w", "depends_on": [], "jargon": [], "source_refs": ["B0001"]},
                        {"id": "C2", "tier": "supporting", "objective_id": "O1", "name": "b", "importance": "minor",
                         "definition": "d", "why_it_matters": "w", "depends_on": [], "jargon": [], "source_refs": ["B0001"]},
                        {"id": "C3", "tier": "enabling", "objective_id": "O1", "name": "c", "importance": "minor",
                         "definition": "d", "why_it_matters": "w", "depends_on": [], "jargon": [], "source_refs": ["B0001"]}],
           "non_learner_blocks": [{"block_id": "B0002", "tag": "author_note", "reason": "r"},
                                  {"block_id": "B9999", "tag": "setup", "reason": "r"}],
           "learner_story": {"steps": [{"id": "S1", "need": "n", "question": "q", "terms": ["a"], "concept_ids": ["C1"],
                                        "source_refs": ["B0001", "B7777"]}], "term_order": ["a"],
                             "shortening_candidates": [{"concept_id": "C1", "suggestion": "shorten", "reason": "r"},
                                                       {"concept_id": "C2", "suggestion": "shorten", "reason": "r"}]},
           "hands_on_gaps": [{"concept_id": "C1", "description": "d", "source_refs": ["B0001", "B8888"]}]}
    an, warnings = analyze(doc, load_profile("ros2_essentials"), FakeLLM({"analyze": lambda *_: raw}))
    assert [t.block_id for t in an.non_learner_blocks] == ["B0002"]
    assert [c.concept_id for c in an.learner_story.shortening_candidates] == ["C2"], "a core concept is never listed"
    assert an.learner_story.steps[0].source_refs == ["B0001"] and an.hands_on_gaps[0].source_refs == ["B0001"]
    assert warnings and "B9999" in warnings[0]
