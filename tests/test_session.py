from pathlib import Path

from ppt_agent.schemas import PlannedSlide, PlannedVisual, SlidePlan
from ppt_agent.session import load_session, prompt_block, running_times, timing_findings, timing_guide_md

ROOT = Path(__file__).resolve().parent.parent
SESSION = load_session(ROOT / "benchmarks" / "ros2_essentials" / "module4" / "unit1_session.toml")


def slide(n, d, method="explanation", seg="Recap and knowledge check", layout="concept"):
    return PlannedSlide(number=n, title=f"S{n}", section="x", layout=layout, stage="concept", purpose="p",
                        learning_objectives=[], concepts=[], key_points=[], explanation="e", speaker_notes="n",
                        visual=PlannedVisual(kind="none", description="", source_image_block=None), code_block_ids=[],
                        source_refs=["B0001"], supplementary=None, transition="t", duration_minutes=d,
                        teaching_method=method, session_segment=seg)


def plan(*slides):
    return SlidePlan(deck_title="d", module_title="m", planning_rationale="r", coverage_notes="c", slides=list(slides))


def codes(fs):
    return [f["code"] for f in fs]


def test_session_file_totals_60():
    assert SESSION["target_minutes"] == 60 and sum(g["minutes"] for g in SESSION["segments"]) == 60
    block = prompt_block(SESSION)
    assert "60 minutes" in block and "SLAM Toolbox" in block and "session_segment" in block


def test_timing_total_must_match():
    ok = plan(slide(1, 30, "demonstration"), slide(2, 30, "knowledge_check"))
    assert "timing_total" not in codes(timing_findings(ok, SESSION))
    bad = plan(slide(1, 30, "demonstration"), slide(2, 25, "knowledge_check"))
    assert "timing_total" in codes(timing_findings(bad, SESSION))


def test_missing_duration_method_and_long_slides():
    fs = timing_findings(plan(slide(1, None, None), slide(2, 9, "demonstration"), slide(3, 51, "knowledge_check")), SESSION)
    c = codes(fs)
    assert {"duration_missing", "method_missing", "slide_too_long"} <= set(c)


def test_running_times_and_guide():
    p = plan(slide(1, 5, "explanation", "Introduction: a robot in an unknown building"), slide(2, 55, "knowledge_check"))
    assert running_times(p) == [(0, 5), (5, 60)]
    g = timing_guide_md(p, SESSION)
    assert "0:00–5:00" in g and "5:00–60:00" in g and "Planned: **60 min**" in g


def test_old_plans_without_timing_still_load():
    data = slide(1, 1).model_dump()
    for k in ("duration_minutes", "teaching_method", "session_segment"):
        data.pop(k)
    s = PlannedSlide.model_validate(data)
    assert s.duration_minutes is None and s.teaching_method is None
