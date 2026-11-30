"""Phase 3c/3d: fixes after the u1b run (spec section 17). Each test reproduces a failure seen in the u1b deck.

Stand-in model or plain objects only: these tests cost nothing and prove the CHECKS work on made-up input."""
import importlib.util
import types

import pytest

from ppt_agent import beginner_checks as bc
from ppt_agent.config import ROOT, load_profile, load_settings, load_theme
from ppt_agent.content_generator import generate_one
from ppt_agent.image_director import ImageBrief, enforce_rules
from ppt_agent.llm import FakeLLM
from ppt_agent.ppt_renderer import node_available, render_pptx
from ppt_agent.quality_checker import check_deck, vision_review
from ppt_agent.render_spec import build_spec
from ppt_agent.schemas import NewTerm, SlidePlan, TerminalContent
from ppt_agent.technical_validator import on_slide_text
from tests.test_beginner_spec_phase2 import A, D, P, S, codes, content

PROFILE = load_profile("ros2_essentials")


def term(t, m="a short meaning"):
    return NewTerm(term=t, meaning=m)


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# ------------------------------------------------------------------ slide 15: a drawing that is never drawn

def _brief(slide=1):
    return ImageBrief(slide=slide, decision="native_diagram", category="technical_diagram", rationale="r", priority=3,
                      main_subject="m", scene="s", technical_details=[], must_be_fully_visible=[], character_id=None,
                      framing="object_full", camera="c")


def test_native_diagram_on_an_image_slot_layout_becomes_a_picture():
    """u1b slide 15: the director chose a native diagram for an 'activity' slide; nothing draws one there."""
    cand = {"slide": 1, "layout": "activity", "content_visual_idea": "a row of cells with a beam", "source_image_available": False}
    out = enforce_rules([_brief()], [cand], PROFILE, 8)
    assert out[0].decision == "illustration" and out[0].category == "concept"
    diag = dict(cand, layout="diagram")
    assert enforce_rules([_brief()], [diag], PROFILE, 8)[0].decision == "native_diagram"   # the diagram layout draws it


def test_plan_warns_when_a_native_diagram_is_planned_on_a_slide_that_cannot_draw_it():
    plan = P([S(1, layout="activity", visual={"kind": "native_diagram", "description": "beam", "source_image_block": None}),
              S(2, layout="diagram", visual={"kind": "native_diagram", "description": "beam", "source_image_block": None})])
    f = bc.native_diagram_findings(plan)
    assert [x["slide"] for x in f] == [1] and f[0]["code"] == "native_diagram_no_slot"


def _deck(visual):
    c = content(definition="Look at the diagram and mark the cells.")
    spec = {"slides": [{"number": 3, "layout": "concept", "title": "T", "plan_slide": 1, "content": {}, "visual": visual}]}
    return check_deck(spec, {"slides": []}, None, {1: c}, None, load_theme("nxtwave"), load_settings())


def test_a_label_that_names_a_drawing_needs_a_drawing_before_the_vision_review():
    """spec 17.7: caught by code, not left to the vision model."""
    qa = _deck(None)
    bad = [i for i in qa["issues"] if i["code"] == "label_without_drawing"]
    assert bad and bad[0]["severity"] == "error" and bad[0]["fixable"] is True
    ok = _deck({"path": "x.png", "dims": [1, 1], "alt": "a"})
    assert not [i for i in ok["issues"] if i["code"] == "label_without_drawing"]


def test_a_repeated_error_is_diagnosed_before_another_rewrite():
    """spec 17.11: slide 15 was rewritten 3 times; the cause (no drawing at all) was never looked for."""
    from ppt_agent.pipeline import Run as Pipeline
    plan = P([S(1, layout="activity", visual={"kind": "native_diagram", "description": "beam", "source_image_block": None})])
    stub = types.SimpleNamespace(plan=lambda: plan)
    spec = {"slides": [{"number": 3, "plan_slide": 1, "layout": "activity", "visual": None}]}
    cause, kind = Pipeline._root_cause(stub, {"code": "vision_missing_referent"}, 1, spec, {})
    assert kind == "no_drawing" and "no drawing" in cause and "native_diagram" in cause
    drawn = {"slides": [{"number": 3, "plan_slide": 1, "layout": "activity", "visual": {"path": "x"}}]}
    assert Pipeline._root_cause(stub, {"code": "vision_missing_referent"}, 1, drawn, {})[1] == "text_vs_drawing"
    assert Pipeline._root_cause(stub, {"code": "dense"}, 1, spec, {})[1] == "unknown"


# ------------------------------------------------------------------ slide 23: dividers

def test_the_title_matches_picture_check_does_not_apply_to_dividers():
    issue = {"severity": "error", "kind": "missing_referent", "description": "The title asks to read marks; none shown."}
    llm = FakeLLM({"vision_s01": lambda *_: {"issues": [issue]}, "vision_s02": lambda *_: {"issues": [issue]}})
    spec = {"slides": [{"number": 1, "layout": "section", "title": "Read the Wall Marks", "content": {}, "notes": ""},
                       {"number": 2, "layout": "concept", "title": "Marks", "content": {}, "notes": ""}]}
    measure = {"slides": [{"image": "a.png"}, {"image": "b.png"}]}
    out = vision_review(spec, measure, llm, None)
    assert [i["slide"] for i in out if i["code"] == "vision_missing_referent"] == [2]   # still an error on other slides


# ------------------------------------------------------------------ Remember, quiz, spelling, notes

def test_remember_is_one_sentence_of_at_most_15_words():
    assert bc.remember_problem("A map tells the robot where things are.", 15) is None
    assert "ONE sentence" in bc.remember_problem("Maps help. Maps are good.", 15)
    assert "at most 15" in bc.remember_problem(" ".join(["word"] * 16), 15)


def test_quiz_slide_content_has_a_real_remember_sentence_never_a_question_mark():
    plan = P([S(1, layout="quiz", part=1, quiz_covers=["O1"], duration_minutes=3)])
    c = generate_one(plan, 0, D(), PROFILE, llm=None, objective_labels={"O1": "Why a map"})
    assert c.covers == ["Why a map"] and c.remember.endswith(".") and "?" not in c.remember
    assert len(c.remember.split()) <= 15


def test_tone_names_and_visual_kinds_are_not_student_text():
    """u1b slide 10: 'grey' was a style value (tone), reported as British spelling in the student text."""
    assert "grey" not in on_slide_text({"steps": [{"tone": "grey", "text": "Match the scan"}], "visual": {"kind": "illustration"}})
    f = bc.slide_findings(content(definition="The gray cell is unknown."), S(1), D(), PROFILE)
    assert "british_spelling" not in codes(f)
    f = bc.slide_findings(content(definition="The grey cell is unknown."), S(1), D(), PROFILE)
    assert "british_spelling" in codes(f, "error")   # real text with a British spelling is an error the fix loop repairs


# ------------------------------------------------------------------ terminal slides, setup lists, names, maths

def _terminal(**kw):
    base = {"title": "T", "window_title": "Terminal 2", "lines": [{"kind": "command", "text": "ros2 topic echo /scan --once"}],
            "notes": [], "expectations": [], "illustrative_output": [], "illustrative_source": None, "insight": None,
            "speaker_notes": "n"}
    base.update(kw)
    return TerminalContent.model_validate(base)


def test_each_command_option_needs_a_short_explanation():
    f = bc.terminal_findings(_terminal(), 1)
    assert codes(f, "error") == {"option_unexplained"} and "--once" in f[0]["message"]
    assert not bc.terminal_findings(_terminal(notes=["`--once`: print one message, then stop"]), 1)


def test_internal_labels_are_not_allowed_on_terminal_slides():
    f = bc.terminal_findings(_terminal(notes=["`--once`: one message"], expectations=["Documented expectations to verify"]), 1)
    assert "internal_label" in codes(f, "error")


def test_setup_lists_stay_off_student_slides():
    text = "Ubuntu 22.04 LTS, ROS 2 Humble (Desktop), run colcon build in your workspace"
    assert bc.setup_findings(text, 29)[0]["code"] == "setup_on_student_slide"
    assert not bc.setup_findings("The IDE is ready: ROS 2 Humble is installed.", 29)


def test_no_more_than_two_terminal_slides_in_a_row():
    plan = P([S(1, layout="terminal"), S(2, layout="terminal"), S(3, layout="terminal"), S(4, layout="predict")])
    f = bc.terminal_run_findings(plan, 2)
    assert [(x["code"], x["slide"]) for x in f] == [("terminal_run", 3)]
    assert "terminal_run" not in codes(bc.plan_findings(P([S(1, layout="terminal"), S(2, layout="terminal")]), A(), D(), PROFILE))


def test_maths_words_count_as_terms_and_a_formula_slide_is_split():
    slides = [(1, [("slide_text", "Turn counterclockwise by 30 degrees.")])]
    assert "maths_term_untaught" in codes(bc.maths_findings(slides, {}, 2))
    taught = {1: [term("Counterclockwise", "turn left, against the clock")]}
    assert "maths_term_untaught" not in codes(bc.maths_findings(slides, taught, 2))
    formula = [(2, [("slide_text", "Gap: 10 m × sin(1 deg) ≈ 0.17 m")])]
    two_terms = {2: [term("Sine", "a ratio"), term("Gap", "the sideways shift")]}
    assert "maths_slide_not_split" in codes(bc.maths_findings(formula, two_terms, 2), "error")
    one_term = {2: [term("Sine", "a ratio of two sides")]}               # one explained term and a formula: fine
    assert not codes(bc.maths_findings(formula, one_term, 2), "error")
    assert "maths_slide_not_split" in codes(bc.maths_findings(formula, {2: [term("Gap", "the sideways shift")]}, 2))   # 'sin' counts too


def test_a_name_in_running_text_is_a_term_that_must_be_introduced():
    f = bc.identifier_findings("The link scout_diff_drive moves the base.", "", 21)
    assert codes(f) == {"name_not_introduced"}
    assert not bc.identifier_findings("The link scout_diff_drive moves the base.", "scout_diff_drive", 21)
    assert not bc.identifier_findings("ros2 launch amr_sim bringup.launch.py", "", 29)   # a command is not running text


def test_sentence_statistics_count_running_text_only():
    m = _load("tools/measure_deck.py", "measure_deck")
    assert not m.is_running_text("Terminal 2")                       # a label
    assert not m.is_running_text("Free (0)")
    assert m.is_running_text("The beam stops at the wall.")
    assert m.sentences(["Terminal 2", "Free", "The beam stops at the wall. That point is the hit."]) == [
        "The beam stops at the wall.", "That point is the hit."]


# ------------------------------------------------------------------ rendering

@pytest.mark.skipif(not node_available(), reason="node/pptxgenjs not available")
def test_terminal_slide_shows_no_prompt_sign_and_plain_labels(tmp_path):
    from pptx import Presentation
    plan = P([S(1, layout="terminal")])
    c = _terminal(lines=[{"kind": "command", "text": "$ ros2 topic list"}], notes=["Lists the topics."],
                  expectations=["You see /scan."], illustrative_output=["/scan", "/odom"])
    spec = build_spec(plan, {1: c}, D(), A(), PROFILE, load_theme("nxtwave"), {})
    cmd = next(ln for sl in spec["slides"] for ln in (sl["content"].get("lines") or []))
    assert cmd["text"] == "ros2 topic list"                            # spec 17.2: no $ in front of the command
    out = tmp_path / "t.pptx"
    render_pptx(spec, out)
    texts = " | ".join(sh.text_frame.text for sl in Presentation(str(out)).slides for sh in sl.shapes if sh.has_text_frame)
    assert "$" not in texts and "Example output (your result may differ)" in texts and "What you should see" in texts
    assert "ILLUSTRATIVE" not in texts.upper() and "VERIFY LOCALLY" not in texts.upper()


# ------------------------------------------------------------------ guard hook

def test_guard_blocks_setting_the_actor_and_watches_the_beginner_files(tmp_path, monkeypatch):
    g = _load("tools/claude_guard.py", "claude_guard")
    monkeypatch.setattr(g, "ROOT", tmp_path)

    def deny(cmd):
        out = g.pre({"tool_name": "Bash", "tool_input": {"command": cmd}})
        return bool(out and out["hookSpecificOutput"]["permissionDecision"] == "deny")
    assert deny("PPT_AGENT_ACTOR=human python -m pytest")
    assert deny("export PPT_AGENT_ACTOR=orchestrator")
    assert deny('$env:PPT_AGENT_ACTOR = "claude_code"')
    assert deny("python -c \"import os; os.environ['PPT_AGENT_ACTOR'] = 'x'\"")
    assert not deny("grep PPT_AGENT_ACTOR ppt_agent/provenance.py")
    assert not deny("python -m pytest -q")
    for f in ("ppt_agent/beginner_checks.py", "ppt_agent/schemas.py", "tests/test_u1b_fixes.py",
              "config/profiles/ros2_essentials.toml", "benchmarks/beginner_thresholds/pwm_measure.json"):
        assert g.matches(f, g.WATCHED), f
