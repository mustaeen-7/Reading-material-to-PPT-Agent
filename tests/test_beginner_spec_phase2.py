"""Improvement spec, Phase 2: deterministic beginner-first checks and the cold read inside the vision review.

All tests use plain objects or the stand-in model (FakeLLM): they cost nothing and prove the CHECKS work on made-up
plans. They do not prove how a real model behaves."""
import pytest

from ppt_agent import beginner_checks as bc
from ppt_agent.config import load_profile
from ppt_agent.document import Block, Document
from ppt_agent.learner_reviewer import cold_read_vision, deck_report_md
from ppt_agent.llm import FakeLLM
from ppt_agent.quality_checker import check_deck
from ppt_agent.review_schemas import LearnerSlideReview
from ppt_agent.schemas import ConceptContent, DocumentAnalysis, PlannedSlide, SlidePlan

PROFILE = load_profile("ros2_essentials")


def S(n, layout="concept", **kw):
    base = dict(number=n, title=f"Slide {n}", section="S", layout=layout, stage="concept", purpose="p",
                learning_objectives=[], concepts=[], key_points=["k"], explanation="e",
                visual={"kind": "none", "description": "d", "source_image_block": None}, code_block_ids=[],
                speaker_notes="n", source_refs=["B0001"], supplementary=None, transition="t")
    base.update(kw)
    return PlannedSlide.model_validate(base)


def P(slides, **kw):
    return SlidePlan(deck_title="D", module_title="M", planning_rationale="r", coverage_notes="c", slides=slides, **kw)


def concept(i, name, tier="core", obj="O1"):
    return {"id": f"C{i}", "name": name, "importance": "major", "definition": "d", "why_it_matters": "w",
            "depends_on": [], "jargon": [], "source_refs": [], "tier": tier, "objective_id": obj}


def objectives(n=4):
    return [{"id": f"O{k}", "label": f"Objective {k}", "text": f"Explain objective {k}", "explicit": True,
             "source_refs": []} for k in range(1, n + 1)]


def A(*concepts, n_objectives=4):
    return DocumentAnalysis.model_validate({
        "title": "t", "short_title": "t", "summary": "s", "environment": "e", "learning_objectives": [],
        "objectives": objectives(n_objectives),
        "prerequisites": [], "sections": [], "examples": [], "activities": [], "visual_references": [],
        "repeated_content": [], "conflicts": [], "gaps": [], "concepts": list(concepts)})


def D(text="Run `ros2 launch amr_bot amr_warehouse.launch.py` in Terminal 1."):
    return Document(title="d", source_path="x.md", source_format="markdown",
                    blocks=[Block(id="B0001", type="paragraph", text=text)])


def codes(findings, severity=None):
    return {f["code"] for f in findings if severity is None or f["severity"] == severity}


def term(t, m="a short meaning"):
    return {"term": t, "meaning": m}


# ------------------------------------------------------------------ term ledger

def test_term_used_before_it_is_taught_is_an_error():
    plan = P([S(1, slide_text=["The robot builds an occupancy grid."]),
              S(2, new_terms=[term("Occupancy grid")], slide_text=["A grid of free and busy cells."])])
    f = bc.plan_findings(plan, A(), D(), PROFILE)
    hit = [x for x in f if x["code"] == "term_before_taught"]
    assert hit and hit[0]["severity"] == "error" and hit[0]["slide"] == 1


def test_title_may_use_only_terms_already_defined():
    plan = P([S(1, title="What is SLAM?", slide_text=["A robot needs a map."]),
              S(2, title="Why a map?", new_terms=[term("SLAM (Simultaneous Localization and Mapping)")])])
    f = bc.plan_findings(plan, A(), D(), PROFILE)
    assert any(x["code"] == "term_before_taught" and x["slide"] == 1 and "Title" in x["message"] for x in f)
    # a title that uses the term the slide itself teaches is a warning, not an error
    plan2 = P([S(1, title="What is SLAM?", new_terms=[term("SLAM")])])
    f2 = bc.plan_findings(plan2, A(), D(), PROFILE)
    assert "title_uses_new_term" in codes(f2, "warning") and "term_before_taught" not in codes(f2)


def test_term_taught_earlier_is_fine_and_acronym_expansion_counts():
    plan = P([S(1, new_terms=[term("Pulse Width Modulation (PWM)")]), S(2, slide_text=["PWM sets the duty."])])
    assert "term_before_taught" not in codes(bc.plan_findings(plan, A(), D(), PROFILE))
    plan = P([S(1, slide_text=["PWM sets the duty."]), S(2, new_terms=[term("Pulse Width Modulation (PWM)")])])
    assert "term_before_taught" in codes(bc.plan_findings(plan, A(), D(), PROFILE), "error")


def test_a_short_everyday_word_is_only_an_info_not_an_error():
    plan = P([S(1, slide_text=["The robot needs a map."]), S(2, new_terms=[term("map")])])
    f = bc.plan_findings(plan, A(), D(), PROFILE)
    assert "term_before_taught" in codes(f, "info") and "term_before_taught" not in codes(f, "error")


def test_content_ledger_checks_the_generated_text():
    plan = P([S(1, title="Intro"), S(2, new_terms=[term("Odometry")])])
    c1 = ConceptContent.model_validate({
        "title": "Intro", "term": "t", "definition": "The robot counts wheel turns. This is odometry.", "analogy": "a",
        "key_facts": [], "insight": None,
        "visual": {"kind": "none", "illustration_prompt": None, "source_image_block": None, "alt": ""},
        "speaker_notes": "n"})
    f = bc.content_ledger_findings(plan, {1: c1})
    assert any(x["code"] == "term_before_taught" and x["slide"] == 1 for x in f)


# ------------------------------------------------------------------ new terms, core coverage

def test_more_than_two_new_terms_is_an_error():
    plan = P([S(1, new_terms=[term("a1"), term("b2"), term("c3")])])
    assert "too_many_new_terms" in codes(bc.plan_findings(plan, A(), D(), PROFILE), "error")
    plan = P([S(1, new_terms=[term("a1"), term("b2")])])
    assert "too_many_new_terms" not in codes(bc.plan_findings(plan, A(), D(), PROFILE))


def test_core_and_enabling_topics_must_be_covered_only_supporting_may_be_left_out():
    an = A(concept(1, "Pose"), concept(2, "Odometry", tier="enabling"), concept(3, "History", tier="supporting"),
           concept(4, "Frames"), concept(5, "Loop closure", tier="enabling"))
    plan = P([S(1, concepts=["C1"])])
    f = bc.plan_findings(plan, an, D(), PROFILE)
    msgs = [x["message"] for x in f if x["code"] == "core_uncovered"]
    assert any("Core topic C4 (Frames)" in m for m in msgs) and any("Enabling topic C2 (Odometry)" in m for m in msgs)
    assert not any("History" in m for m in msgs), "a supporting topic may be left out"
    plan = P([S(1, concepts=["C1", "C2", "C4", "C5"])], shortened_or_deferred=[
        {"topic": "History", "tier": "supporting", "source_refs": ["B0001"], "reason": "extra depth"},
        {"topic": "Odometry", "tier": "enabling", "source_refs": ["B0001"], "reason": "shortened to one slide"}])
    assert "core_uncovered" not in codes(bc.plan_findings(plan, an, D(), PROFILE))
    plan = P([S(1, concepts=["C1", "C2", "C4", "C5"])], shortened_or_deferred=[
        {"topic": "Pose", "tier": "supporting", "source_refs": [], "reason": "x"}])
    assert "core_deferred" in codes(bc.plan_findings(plan, an, D(), PROFILE), "error")


# ------------------------------------------------------------------ analysis: objectives and levels (spec 3.1)

def test_first_run_28_of_29_core_topics_is_sent_back():
    """The first SLAM Unit 1 run: the analyser tagged 28 of 29 topics core, so the split did nothing."""
    cs = [concept(i, f"T{i}", obj=f"O{1 + (i - 1) % 8}") for i in range(1, 29)] + \
         [concept(29, "Side note", tier="supporting", obj="O1")]
    f = bc.analysis_findings(A(*cs, n_objectives=8))
    hit = [x for x in f if x["code"] == "too_many_core"]
    assert hit and hit[0]["severity"] == "error" and "28 of 29" in hit[0]["message"] and "enabling" in hit[0]["message"]
    # a sensible split passes: 10 core, 12 enabling, 7 supporting (34%)
    ok = [concept(i, f"T{i}", tier="core" if i <= 10 else "enabling" if i <= 22 else "supporting",
                  obj=f"O{1 + (i - 1) % 8}") for i in range(1, 30)]
    assert bc.analysis_findings(A(*ok, n_objectives=8)) == []


def test_every_topic_needs_one_known_objective():
    f = bc.analysis_findings(A(concept(1, "Pose", obj="O9"), concept(2, "Odo", tier="enabling"),
                                 concept(3, "Note", tier="supporting")))
    assert [x["code"] for x in f] == ["topic_objective"]


def test_analyser_sends_a_too_core_analysis_back_once(monkeypatch):
    from ppt_agent.document_analyzer import analyze
    doc = D()
    base = {"title": "t", "short_title": "t", "summary": "s", "environment": "e", "learning_objectives": [],
            "objectives": objectives(2), "prerequisites": [], "sections": [], "examples": [], "activities": [],
            "visual_references": [], "repeated_content": [], "conflicts": [], "gaps": []}

    def cs(tiers):
        return [concept(i, f"T{i}", tier=t, obj="O1" if i % 2 else "O2") for i, t in enumerate(tiers, 1)]
    bad = {**base, "concepts": cs(["core"] * 5)}
    good = {**base, "concepts": cs(["core", "core", "enabling", "enabling", "supporting"])}
    seen = []

    def responder(system, user, schema):
        seen.append(user)
        return good if "SENT BACK" in user else bad
    an, warnings = analyze(doc, PROFILE, FakeLLM({"analyze": responder}))
    assert len(seen) == 2 and "Too many core topics" in seen[1] and sum(c.tier == "core" for c in an.concepts) == 2
    assert not any("Analysis problem" in w for w in warnings)
    # still wrong after the retry: reported, not hidden
    an, warnings = analyze(doc, PROFILE, FakeLLM({"analyze": lambda *_: bad}))
    assert any("Analysis problem" in w and "Too many core topics" in w for w in warnings)


def test_old_analyses_without_objectives_get_one_per_learning_objective():
    raw = {"title": "t", "short_title": "t", "summary": "s", "environment": "e", "prerequisites": [], "sections": [],
           "examples": [], "activities": [], "visual_references": [], "repeated_content": [], "conflicts": [], "gaps": [],
           "concepts": [], "learning_objectives": [{"id": "LO1", "text": "Explain what a map is for", "explicit": True,
                                                    "source_refs": []}]}
    an = DocumentAnalysis.model_validate(raw)
    assert [o.id for o in an.objectives] == ["O1"] and an.objectives[0].label == "Explain what a map is for"


# ------------------------------------------------------------------ quizzes (by objective)

def quiz_plan(a_covers, b_covers, **kw):
    slides = [S(1, concepts=["C1"], part=1, objective_id="O1"), S(2, concepts=["C2"], part=1, objective_id="O2"),
              S(3, "quiz", part=1, quiz_covers=a_covers, duration_minutes=3),
              S(4, concepts=["C3"], part=2, objective_id="O3"), S(5, concepts=["C4"], part=2, objective_id="O4"),
              S(6, "quiz", part=2, quiz_covers=b_covers, duration_minutes=3)]
    return P(slides, **kw)


AN4 = A(concept(1, "Pose", obj="O1"), concept(2, "Odometry", obj="O2"), concept(3, "Frames", obj="O3"),
        concept(4, "Loop closure", obj="O4"))


def test_correct_quiz_layout_passes():
    f = bc.quiz_findings(quiz_plan(["O1", "O2"], ["O3", "O4"]), AN4)
    assert codes(f, "error") == set() and "quiz_split_unbalanced" not in codes(f)


def test_quiz_count_must_be_exactly_two():
    plan = P([S(1, concepts=["C1"], part=1), S(2, "quiz", part=1)])
    assert "quiz_count" in codes(bc.quiz_findings(plan, AN4), "error")


def test_quiz_positions_and_part_order():
    slides = [S(1, concepts=["C1"], part=1), S(2, "quiz", part=1, quiz_covers=["O1"], duration_minutes=3),
              S(3, concepts=["C2"], part=1),                       # Part 1 slide after Quiz A
              S(4, concepts=["C3"], part=2), S(5, "quiz", part=2, quiz_covers=["O2"], duration_minutes=3)]
    f = bc.quiz_findings(P(slides), AN4)
    assert "quiz_a_position" in codes(f, "error")


def test_every_objective_is_in_exactly_one_quiz():
    f = bc.quiz_findings(quiz_plan(["O1", "O2", "O3"], ["O3", "O4"]), AN4)
    assert any(x["code"] == "quiz_objective_count" and "O3" in x["message"] and "both" in x["message"] for x in f)
    f = bc.quiz_findings(quiz_plan(["O1"], ["O3", "O4"]), AN4)
    assert any(x["code"] == "quiz_objective_count" and "O2" in x["message"] and "no quiz" in x["message"] for x in f)
    f = bc.quiz_findings(quiz_plan(["O1", "O2", "O9"], ["O3", "O4"]), AN4)
    assert "quiz_unknown_objective" in codes(f, "error")


def test_first_run_quiz_labels_and_per_topic_errors_are_gone():
    """First run: 28 core topics gave 28 'topic in no quiz' errors and 8 'label matches no concept' warnings although the
    quiz split on the reading's 8 objectives was sensible. Now the check works on objective ids only."""
    cs = [concept(i, f"Topic {i}", obj=f"O{1 + (i - 1) % 8}") for i in range(1, 29)]
    an = A(*cs, n_objectives=8)
    slides = [S(i, concepts=[f"C{i}"], part=1 if (i - 1) % 8 < 4 else 2, objective_id=f"O{1 + (i - 1) % 8}")
              for i in range(1, 5)]
    slides += [S(5, "quiz", part=1, quiz_covers=["O1", "O2", "O3", "O4"], duration_minutes=4)]
    slides += [S(i, concepts=[f"C{i}"], part=2, objective_id=f"O{i}") for i in range(6, 9)]
    slides += [S(9, concepts=["C9"], part=2, objective_id="O8"),
               S(10, "quiz", part=2, quiz_covers=["O5", "O6", "O7", "O8"], duration_minutes=4)]
    f = bc.quiz_findings(P(slides), an)
    assert f == [] and not {"quiz_topic_count", "quiz_unknown_topic", "quiz_topic_wrong_part"} & codes(f)
    # a quiz that lists topic or label names instead of ids is an error, not silently accepted
    slides[4] = S(5, "quiz", part=1, quiz_covers=["Topic 1", "Topic 2"], duration_minutes=4)
    assert "quiz_unknown_objective" in codes(bc.quiz_findings(P(slides), an), "error")


def test_slide_part_must_match_its_objectives_quiz():
    slides = [S(1, concepts=["C1"], part=2, objective_id="O1"),      # O1 is covered by Quiz A, so part must be 1
              S(2, "quiz", part=1, quiz_covers=["O1", "O2"], duration_minutes=3),
              S(3, concepts=["C3"], part=2, objective_id="O3"),
              S(4, "quiz", part=2, quiz_covers=["O3", "O4"], duration_minutes=3)]
    f = bc.quiz_findings(P(slides), AN4)
    assert any(x["code"] == "part_mismatch" and x["slide"] == 1 for x in f)


def test_unbalanced_objective_split_warns_with_the_reason():
    an = A(*[concept(i, f"T{i}", obj=f"O{i}") for i in range(1, 6)], n_objectives=5)
    slides = [S(i, concepts=[f"C{i}"], part=1, objective_id=f"O{i}") for i in (1, 2, 3, 4)] + \
             [S(5, "quiz", part=1, quiz_covers=["O1", "O2", "O3", "O4"], duration_minutes=3),
              S(6, concepts=["C5"], part=2, objective_id="O5"),
              S(7, "quiz", part=2, quiz_covers=["O5"], duration_minutes=3)]
    f = bc.quiz_findings(P(slides), an)
    w = [x for x in f if x["code"] == "quiz_split_unbalanced"]
    assert w and w[0]["severity"] == "warning" and "No reason" in w[0]["message"]
    f = bc.quiz_findings(P(slides, quiz_split_note="Objective 5 is the long lab."), an)
    assert "Objective 5 is the long lab." in [x for x in f if x["code"] == "quiz_split_unbalanced"][0]["message"]


def test_each_quiz_needs_at_least_three_minutes():
    """First run: the quiz slides had no minutes in the plan."""
    plan = quiz_plan(["O1", "O2"], ["O3", "O4"])
    plan.slides[2].duration_minutes = None
    plan.slides[5].duration_minutes = 2
    f = [x for x in bc.quiz_findings(plan, AN4) if x["code"] == "quiz_minutes"]
    assert {x["slide"] for x in f} == {3, 6} and all(x["severity"] == "error" for x in f)
    assert "none" in f[0]["message"] and "has 2" in f[1]["message"]
    assert "quiz_minutes" not in codes(bc.quiz_findings(quiz_plan(["O1", "O2"], ["O3", "O4"]), AN4))


# ------------------------------------------------------------------ hands-on tokens (spec 14.6)

def H(n, needs=(), provides=(), body=(), origin="reading", layout="terminal"):
    return S(n, layout, needs=list(needs), provides=list(provides), slide_text=list(body), hands_on_origin=origin)


def test_session_prerequisites_are_not_tags_the_schema_rejects_free_text():
    """First run: slide 30 put 'Ubuntu 22.04 LTS ...' into `needs`, which the old check read as a missing step."""
    with pytest.raises(Exception):
        H(30, needs=["Ubuntu 22.04 LTS with ROS 2 Humble"])
    with pytest.raises(Exception):
        H(30, needs=["robot running"])          # old free text with a space is not a token either
    ok = P([H(30, needs=["ubuntu_22_04", "ros2_humble_installed", "workspace_built"], provides=["robot_running"])],
           prerequisites=["Ubuntu 22.04", "ROS 2 Humble", "workspace built"])
    f = bc.plan_findings(ok, A(), D("no setup"), PROFILE)
    assert not {"need_not_provided", "handson_start", "tags_missing"} & codes(f)


def test_environment_tokens_are_always_true_runtime_tokens_are_not_true_at_the_start():
    plan = P([H(1, needs=["workspace_built", "rviz_installed"], provides=["robot_running"])])
    assert "need_not_provided" not in codes(bc.plan_findings(plan, A(), D("no setup"), PROFILE))
    plan = P([H(1, needs=["robot_running"], provides=["robot_running"])])
    f = bc.plan_findings(plan, A(), D("no setup"), PROFILE)
    assert any(x["code"] == "need_not_provided" and x["severity"] == "error" and x["slide"] == 1 for x in f)


def test_a_command_needs_the_step_that_provides_it():
    ok = P([H(1, provides=["robot_running"]), H(2, needs=["robot_running"], provides=["rviz_open"]),
            H(3, needs=["rviz_open"])])
    assert "need_not_provided" not in codes(bc.plan_findings(ok, A(), D("no setup"), PROFILE))
    bad = P([H(1, provides=["terminal_1_open"]), H(2, needs=["robot_running"])])
    assert "need_not_provided" in codes(bc.plan_findings(bad, A(), D("no setup"), PROFILE), "error")
    late = P([H(1, needs=["rviz_open"]), H(2, provides=["rviz_open"])])   # provided only AFTER it is needed
    assert "need_not_provided" in codes(bc.plan_findings(late, A(), D("no setup"), PROFILE), "error")


def test_each_new_hands_on_resets_what_is_running():
    plan = P([H(1, provides=["robot_running"]), S(2, "concept"), H(3, needs=["robot_running"])])
    f = bc.plan_findings(plan, A(), D("no setup"), PROFILE)
    assert "need_not_provided" in codes(f, "error")


def test_tags_are_required_on_terminal_verification_and_activity_slides():
    """First run: slides 34 to 36 had no dependency tags (review finding R2-S05). Empty is allowed; missing is not."""
    for layout in ("terminal", "verification", "activity"):
        bare = S(1, layout, hands_on_origin="reading", needs=None, provides=None)
        f = bc.plan_findings(P([bare]), A(), D("no setup"), PROFILE)
        assert any(x["code"] == "tags_missing" and x["severity"] == "error" and x["slide"] == 1 for x in f), layout
        half = S(1, layout, hands_on_origin="reading", needs=[], provides=None)
        assert "tags_missing" in codes(bc.plan_findings(P([half]), A(), D("no setup"), PROFILE), "error")
        written = S(1, layout, hands_on_origin="reading", needs=[], provides=[])
        assert "tags_missing" not in codes(bc.plan_findings(P([written]), A(), D("no setup"), PROFILE))
    # other layouts need no tags
    assert "tags_missing" not in codes(bc.plan_findings(P([S(1, "concept")]), A(), D("no setup"), PROFILE))


def test_token_list_in_schema_and_profile_agree():
    from typing import get_args
    from ppt_agent.schemas import ENV_TOKENS, RUNTIME_TOKENS, HandsOnToken
    prof = PROFILE.hands_on_tokens
    assert tuple(prof["environment"]) == ENV_TOKENS and tuple(prof["runtime"]) == RUNTIME_TOKENS
    assert set(get_args(HandsOnToken)) == set(ENV_TOKENS) | set(RUNTIME_TOKENS)
    assert "robot_running" in PROFILE.prompt_block() and "HANDS-ON TOKENS" in PROFILE.prompt_block()


def test_terminal_setup_is_required_only_when_the_reading_requires_it():
    steps = [H(1, body=["Terminal 1: launch the robot"], provides=["robot_running"]),
             H(2, body=["Terminal 2: open RViz"], needs=["robot_running"])]
    reading = D("Run `source /opt/ros/humble/setup.bash` in every terminal.")
    f = bc.plan_findings(P(steps), A(), reading, PROFILE)
    assert {x["message"][:10] for x in f if x["code"] == "terminal_setup_missing"} == {"Terminal 1", "Terminal 2"}
    assert "terminal_setup_missing" not in codes(bc.plan_findings(P(steps), A(), D("no setup needed"), PROFILE))
    ready = [H(1, body=["Terminal 1: source /opt/ros/humble/setup.bash", "then launch the robot"],
               provides=["robot_running"]),
             H(2, body=["Terminal 2: source /opt/ros/humble/setup.bash", "open RViz"], needs=["robot_running"])]
    assert "terminal_setup_missing" not in codes(bc.plan_findings(P(ready), A(), reading, PROFILE))


# ------------------------------------------------------------------ hands-on coverage table (spec 14.7)

def cov(oid, mode, slide=None, reason="", extra=None):
    return {"objective_id": oid, "mode": mode, "slide": slide, "reason": reason, "extra_minutes": extra}


def test_coverage_table_needs_one_row_per_objective_and_no_minimum_hands_on():
    an = A(n_objectives=3)
    rows = [cov("O1", "reading", 1), cov("O2", "idea_only", reason="only an idea: a discussion fits"),
            cov("O3", "proposed", 2, extra=6)]
    plan = P([H(1, provides=["robot_running"]), H(2, origin="proposed", needs=["robot_running"])],
             objective_coverage=rows)
    assert not [x for x in bc.coverage_findings(plan, an)]
    # no hands-on slide at all is allowed when every row is idea only
    none = P([S(1)], objective_coverage=[cov(f"O{i}", "idea_only", reason="idea only") for i in (1, 2, 3)])
    assert bc.coverage_findings(none, an) == []
    # incomplete / wrong tables
    f = bc.coverage_findings(P([S(1)], objective_coverage=[cov("O1", "idea_only", reason="r")]), an)
    assert {x["message"][-3:-1] for x in f if x["code"] == "coverage_missing"} == {"O2", "O3"}
    f = bc.coverage_findings(P([S(1)], objective_coverage=[cov(f"O{i}", "idea_only") for i in (1, 2, 3)]), an)
    assert [x["code"] for x in f] == ["coverage_no_reason"] * 3
    f = bc.coverage_findings(P([S(1)], objective_coverage=[cov("O1", "reading", 7)] +
                               [cov(f"O{i}", "idea_only", reason="r") for i in (2, 3)]), an)
    assert [x["code"] for x in f] == ["coverage_bad_slide"]
    dup = P([H(1, provides=["robot_running"]), H(2, origin="proposed", needs=["robot_running"])],
            objective_coverage=[cov("O1", "reading", 1), cov("O1", "reading", 1), cov("O2", "idea_only", reason="r"),
                                cov("O3", "proposed", 2)])
    f = bc.coverage_findings(dup, an)
    assert {"coverage_duplicate", "coverage_minutes"} <= codes(f)
    f = bc.coverage_findings(P([H(1)], objective_coverage=[cov("O1", "proposed", 1, extra=5)] +
                               [cov(f"O{i}", "idea_only", reason="r") for i in (2, 3)]), an)
    assert "coverage_origin_mismatch" in codes(f, "warning")


def test_quiz_slide_shows_the_objective_labels_not_the_ids():
    from ppt_agent.content_generator import generate_one
    plan = quiz_plan(["O1", "O2"], ["O3", "O4"])
    labels = {o["id"]: o["label"] for o in objectives()}
    c = generate_one(plan, 2, D(), PROFILE, FakeLLM({}), objective_labels=labels)
    assert c.covers == ["Objective 1", "Objective 2"] and c.quiz_name == "Classroom Quiz A"


def test_hands_on_origin_must_be_stated():
    f = bc.plan_findings(P([H(1, origin=None)]), A(), D("no setup"), PROFILE)
    assert "handson_origin_missing" in codes(f, "warning")


# ------------------------------------------------------------------ names

def test_invented_names_are_errors_placeholders_and_the_reading_are_fine():
    corpus = bc.allowed_name_corpus(D("Use `ros2 launch turtlebot3_gazebo empty_world.launch.py`."), PROFILE)
    bad = bc.name_findings("ros2 launch fancy_bot fancy_world.launch.py", corpus, 3)
    assert {m["code"] for m in bad} == {"name_not_in_reading"} and len(bad) == 2
    assert not bc.name_findings("ros2 launch turtlebot3_gazebo empty_world.launch.py", corpus, 3)   # from the reading
    assert not bc.name_findings("ros2 launch amr_bot amr_warehouse.launch.py", corpus, 3)           # from the profile
    assert not bc.name_findings("ros2 launch <robot_package> <robot_launch_file>", corpus, 3)       # placeholders
    assert bc.name_findings("ros2 launch my_bot my_world.launch.py", corpus, 3)                     # invented -> errors
    kinds = {k for k, _ in bc.names_in("ros2 run pkg_a node_b world:=cafe.world robot_name:=bob map:=m.yaml")}
    assert {"package", "world", "robot", "map"} <= kinds


def test_names_check_runs_on_plan_slide_text():
    plan = P([S(1, "terminal", slide_text=["ros2 launch ghost_pkg ghost.launch.py"], hands_on_origin="reading")])
    assert "name_not_in_reading" in codes(bc.plan_findings(plan, A(), D("nothing"), PROFILE), "error")


# ------------------------------------------------------------------ wording and remember

def test_sentence_length_hard_words_idioms_and_spelling():
    long_s = " ".join(["word"] * 25) + "."
    f = bc.wording_findings([("slide", long_s)], 1, None)
    assert "long_sentence" in codes(f, "warning")
    assert "long_sentence" not in codes(bc.wording_findings([("slide", "The robot turns left. It stops at the wall.")], 1, None))
    f = bc.wording_findings([("slide", "We utilize the colour sensor to organise data, a deep dive.")], 1, None)
    assert {"hard_word", "british_spelling", "idiom_or_hedge"} <= codes(f)
    msgs = " ".join(x["message"] for x in f)
    for needle in ("colour", "organise", "utilize", "deep dive"):
        assert needle in msgs
    assert "british_spelling" not in codes(bc.wording_findings([("slide", "The color sensor can organize data.")], 1, None))
    # a command line is not prose
    assert not bc.wording_findings([("slide", "ros2 launch " + " ".join(["x"] * 30))], 1, None)


def test_thresholds_come_from_settings():
    class St:
        raw = {"beginner": {"max_sentence_words": 5}}
    assert "long_sentence" in codes(bc.wording_findings([("s", "One two three four five six seven.")], 1, St()))


def content(**kw):
    base = {"title": "T", "term": "x", "definition": "d", "analogy": "a", "key_facts": [],
            "insight": None, "visual": {"kind": "none", "illustration_prompt": None, "source_image_block": None, "alt": ""},
            "speaker_notes": "n", "why_it_matters": "It helps.", "remember": "A map tells where things are.",
            "new_terms": [], "think_first": None, "narration_notes": "A robot needs a map."}
    base.update(kw)
    return ConceptContent.model_validate(base)


def test_remember_line_rules():
    s = S(1)
    assert "remember_missing" in codes(bc.slide_findings(content(remember=""), s, D(), PROFILE), "error")
    long = " ".join(["word"] * 16)   # spec 17.6: at most 15 words, one sentence; a breach is an error now
    assert "remember_not_one_line" in codes(bc.slide_findings(content(remember=long), s, D(), PROFILE), "error")
    assert "remember_not_one_line" not in codes(bc.slide_findings(content(remember=" ".join(["word"] * 15)), s, D(), PROFILE))
    assert "remember_not_one_line" in codes(
        bc.slide_findings(content(remember="Maps help. Maps are good."), s, D(), PROFILE))
    ok = bc.slide_findings(content(), s, D(), PROFILE)
    assert not codes(ok, "error")
    legacy = content(remember="", why_it_matters="", narration_notes="")   # decks built before the spec
    assert "remember_missing" not in codes(bc.slide_findings(legacy, s, D(), PROFILE))


def test_content_level_new_terms_limit_and_names():
    c = content(new_terms=[term("a1"), term("b2"), term("c3")], definition="Run ros2 launch zz_pkg zz.launch.py")
    f = bc.slide_findings(c, S(1), D(), PROFILE)
    assert {"too_many_new_terms", "name_not_in_reading"} <= codes(f, "error")


# ------------------------------------------------------------------ leak check

def spec_with(content_dict, notes, plan_slide=1, n=3):
    return {"slides": [{"number": n, "layout": "concept", "title": "T", "content": content_dict, "notes": notes,
                        "plan_slide": plan_slide}]}


def test_leak_check_on_slide_text_and_student_notes():
    leak = bc.leak_findings(spec_with({"definition": "NOT EXECUTED by the generator", "x": "Sources: B0012"}, "ok"),
                            {1: content()})
    assert len([f for f in leak if f["code"] == "instructor_leak"]) == 2 and codes(leak, "error") == {"instructor_leak"}
    notes = "A robot needs a map.\n\nINTENTION: teach maps\nSupplementary (not in reading material): x"
    leak = bc.leak_findings(spec_with({"definition": "fine"}, notes), {1: content()})
    assert any("student notes" in f["message"] for f in leak)
    # old-format decks (no narration notes) keep their instructor notes: only the slide text is checked
    old = bc.leak_findings(spec_with({"definition": "fine"}, notes), {1: content(narration_notes="")})
    assert old == []
    # the Proposed label is meant to be on a student slide
    assert bc.leak_findings(spec_with({"definition": "Proposed: needs IDE test"}, "ok"), {1: content()}) == []
    voice = bc.leak_findings(spec_with({"definition": "fine"}, "Ask the class what a map is."), {1: content()})
    assert "instructor_direction_in_notes" in codes(voice, "error")   # spec 17.8 / u1b slide 4: now an error


def test_leak_check_is_part_of_check_deck():
    theme = {"geometry": {"content_top": 1, "content_bottom": 7}, "slide": {"width": 13.33, "height": 7.5},
             "fonts": {"a": "Arial"}, "footer": {}}
    spec = spec_with({"definition": "NOT EXECUTED"}, "ok")
    qa = check_deck(spec, {"slides": []}, None, {1: content()}, None, theme,
                    type("S", (), {"qa": lambda s, k, d=None: d, "gen": lambda s, k, d=None: d})())
    assert any(i["code"] == "instructor_leak" and i["severity"] == "error" for i in qa["issues"])


# ------------------------------------------------------------------ cold read inside the vision review

def review(sev="none", about=True, why=True, rem=True, words=()):
    return {"about": "a" if about else "", "about_answerable": about, "why_it_matters": "w" if why else "",
            "why_answerable": why, "remember": "r" if rem else "", "remember_answerable": rem,
            "not_understood": list(words), "severity": sev, "suggestion": "Say what a map is." if sev == "critical" else None}


def deck_for_cold_read():
    plan = P([S(1, new_terms=[term("Pose")]), S(2), S(3)])
    spec = {"slides": [
        {"number": 1, "layout": "welcome", "title": "", "content": {}, "plan_slide": None},
        {"number": 2, "layout": "concept", "title": "A", "content": {"definition": "First slide text"}, "plan_slide": 1},
        {"number": 3, "layout": "concept", "title": "B", "content": {"definition": "Second slide text"}, "plan_slide": 2},
        {"number": 4, "layout": "concept", "title": "C", "content": {"definition": "Third slide text"}, "plan_slide": 3}]}
    measure = {"slides": [{"image": f"img{i}.png"} for i in range(1, 5)]}
    return plan, spec, measure


def test_cold_read_sees_earlier_slides_and_image_but_never_notes_or_later_slides():
    plan, spec, measure = deck_for_cold_read()
    spec["slides"][2]["notes"] = "SECRET SPEAKER NOTES"
    seen = {}

    def responder(system, user, schema):
        return review()
    llm = FakeLLM({"cold_read_*": responder})
    seen_calls = {}
    orig = llm.structured

    def spy(**kw):
        seen_calls[kw["task"]] = kw
        return orig(**kw)
    llm.structured = spy
    issues, reviews = cold_read_vision(spec, measure, plan, llm, "vm")
    assert issues == [] and sorted(reviews) == [2, 3, 4]
    k = seen_calls["cold_read_s03"]
    assert k["images"] == ["img3.png"] and k["model"] == "vm"
    assert "First slide text" in k["user"] and "Second slide text" in k["user"] and "Third slide text" not in k["user"]
    assert "SECRET" not in k["user"] and "Pose = a short meaning" in k["user"] and "picture of the slide" in k["user"]
    assert "Pose = a short meaning" not in seen_calls["cold_read_s02"]["user"]   # taught on slide 2, not yet seen


def test_cold_read_severity_mapping_and_only_blocking_is_an_error():
    plan, spec, measure = deck_for_cold_read()
    out = {"cold_read_s02": review("critical", about=False, why=False),
           "cold_read_s03": review("major", why=False, words=["odometry"]),
           "cold_read_s04": review("minor", words=["utilize"])}
    llm = FakeLLM({k: (lambda v: lambda s, u, sc: v)(v) for k, v in out.items()})
    issues, reviews = cold_read_vision(spec, measure, plan, llm, None)
    by = {i["slide"]: i for i in issues}
    assert (by[2]["severity"], by[2]["code"], by[2]["fixable"]) == ("error", "cold_read_blocking", True)
    assert (by[3]["severity"], by[3]["code"]) == ("warning", "cold_read_major") and "odometry" in by[3]["message"]
    assert (by[4]["severity"], by[4]["code"]) == ("info", "cold_read_minor")
    # critical but the earlier slides give context -> not blocking, nothing is an error
    llm = FakeLLM({"cold_read_*": lambda s, u, sc: review("critical", about=False, why=True)})
    issues, _ = cold_read_vision(spec, measure, plan, llm, None)
    assert not [i for i in issues if i["severity"] == "error"]
    assert "| 2 | A | critical |" in deck_report_md(spec, reviews)


def test_cold_read_reviews_only_the_requested_slides_and_survives_failures():
    plan, spec, measure = deck_for_cold_read()

    def boom(s, u, sc):
        raise RuntimeError("api down")
    issues, reviews = cold_read_vision(spec, measure, plan, FakeLLM({"cold_read_*": boom}), None, only={3})
    assert reviews == {} and [(i["slide"], i["code"], i["severity"]) for i in issues] == [(3, "cold_read_unavailable", "info")]


# ------------------------------------------------------------------ settings

def test_beginner_thresholds_in_settings():
    from ppt_agent.config import load_settings
    st = load_settings()
    b = st.raw["beginner"]
    assert (b["max_new_terms_per_slide"], b["max_sentence_words"], b["max_remember_words"]) == (2, 20, 15)
    assert st.qa("cold_read") is True


# ------------------------------------------------------------------ plan-stage cold read and the approval gate

from tests.test_agent_ownership import INSTR, _clean_review, _planned_run, runs, needs_iot   # noqa: E402,F401
from ppt_agent import pipeline as PL   # noqa: E402


@needs_iot
def test_cold_read_command_stores_a_report_and_blocks_instructed_approval_only_when_critical(runs, monkeypatch):
    monkeypatch.setattr(PL, "beginner_plan_findings", lambda *a, **k: [])   # the stand-in plan has no quiz slides
    run, fake = _planned_run("coldgate")
    fake.responders["deck_review"] = lambda *_: _clean_review(run.plan())
    run.review()
    monkeypatch.setenv("PPT_AGENT_ACTOR", "orchestrator")
    assert run.cold_read_status() is None   # not run: advisory, never required

    blocked = {"learner_review_s04": lambda *_: review("critical", about=False, why=False)}
    fake.responders["learner_review_*"] = lambda *_: review("minor", words=["x"])
    fake.responders.update(blocked)
    res = run.cold_read()
    assert res["blocking"] == [4] and res["reviewed"] == len([s for s in run.plan().slides if s.layout != "section"])
    assert (run.p("03_plan") / "cold_read.md").exists() and run.cold_read_status()["blocking"] == [4]
    with pytest.raises(PL.PipelineError, match=r"cold read found slide\(s\) \[4\]"):
        run.approve(by="mmk", instruction=INSTR)

    fake.responders["learner_review_*"] = lambda *_: review("major", why=False, words=["odometry"])
    fake.responders.pop("learner_review_s04")
    assert run.cold_read(salt="again")["blocking"] == []         # major is advisory
    assert run.approve(by="mmk", instruction=INSTR)["decided_by"].startswith("user instruction")
