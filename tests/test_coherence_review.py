"""Slide-notes-drawing coherence in the vision review: missing referents and legend mismatches are fixable errors
(the render/QA loop regenerates them); notes mismatches are warnings; the prompt carries slide text and notes."""
from ppt_agent import quality_checker as Q


class _LLM:
    def __init__(self, issues):
        self.issues, self.prompts = issues, []

    def structured(self, task, system, user, schema, model=None, images=None):
        self.prompts.append(user)
        return schema.model_validate({"issues": self.issues})


SPEC = {"slides": [
    {"number": 1, "layout": "welcome", "title": "Welcome"},
    {"number": 16, "layout": "activity", "title": "Mark the Two Handoffs", "plan_slide": 14,
     "content": {"steps": [{"text": "Label both blank arrows"}], "visual": {"illustration_prompt": "ignored"}},
     "notes": "POINT TO: the dash-dot return arrow."},
]}
MEASURE = {"slides": [{"image": "a.png"}, {"image": "b.png"}]}


def test_coherence_kinds_gate_and_prompt_carries_text_and_notes():
    llm = _LLM([{"severity": "warning", "kind": "missing_referent", "description": "No diagram with blank arrows."},
                {"severity": "warning", "kind": "notes_mismatch", "description": "Notes name a dash-dot arrow."},
                {"severity": "warning", "kind": "small_text", "description": "Caption is small."}])
    out = Q.vision_review(SPEC, MEASURE, llm, None)
    by = {i["code"]: i for i in out}
    assert by["vision_missing_referent"]["severity"] == "error" and by["vision_missing_referent"]["fixable"]
    assert by["vision_notes_mismatch"]["severity"] == "warning" and by["vision_notes_mismatch"]["fixable"]
    assert by["vision_small_text"]["severity"] == "warning" and not by["vision_small_text"]["fixable"]
    assert len(llm.prompts) == 1                                     # welcome/closing are not reviewed
    p = llm.prompts[0]
    assert "Label both blank arrows" in p and "dash-dot return arrow" in p and "ignored" not in p


def test_only_reviews_the_requested_slides():
    llm = _LLM([])
    assert Q.vision_review(SPEC, MEASURE, llm, None, only={99}) == [] and llm.prompts == []


def test_point_to_follows_the_built_slide_not_the_plan():
    from types import SimpleNamespace
    from ppt_agent.render_spec import _notes
    from ppt_agent.schemas import TeachingNotes
    tn = TeachingNotes(intention="i", explanation="e", visual_guidance="Trace the dash-dot return arrow.", example=None,
                       interaction=None, transition="t")
    s = SimpleNamespace(teaching_notes=tn, explanation="", layout="activity", transition="", source_refs=[],
                        supplementary="", speaker_notes="")
    built = SimpleNamespace(speaker_notes="Point to step 1, then the two arrows in the drawn chain.")
    n = _notes(s, built, None, None)
    assert "POINT TO: Point to step 1" in n and "dash-dot" not in n and "INTENTION: i" in n and "TRANSITION: t" in n
    n2 = _notes(s, SimpleNamespace(speaker_notes=""), None, None)
    assert "POINT TO: Trace the dash-dot return arrow." in n2        # plan guidance is the fallback


def test_render_lock_is_exclusive_and_released(tmp_path):
    import pytest
    from ppt_agent.slide_renderer import _RenderLock
    lock = tmp_path / "r.lock"
    with _RenderLock(lock):
        assert lock.exists()
        with pytest.raises(RuntimeError, match="timed out"):
            with _RenderLock(lock, wait_s=0.1):
                pass
    assert not lock.exists()


def test_review_ignores_content_written_for_an_earlier_plan(tmp_path, monkeypatch):
    import os, time
    from ppt_agent import pipeline as P
    run = P.Run.__new__(P.Run)
    run.dir = tmp_path
    (tmp_path / "03_plan").mkdir(); (tmp_path / "04_content").mkdir()
    old = tmp_path / "04_content" / "slide_01.json"; old.write_text("{}")
    new = tmp_path / "04_content" / "slide_02.json"
    plan = tmp_path / "03_plan" / "slide_plan.json"; plan.write_text("{}")
    t = time.time()
    os.utime(old, (t - 100, t - 100)); os.utime(plan, (t - 50, t - 50))
    new.write_text("{}"); os.utime(new, (t, t))
    monkeypatch.setattr(P.Run, "contents", lambda self: {1: "old", 2: "new"})
    monkeypatch.setattr(P.Run, "p", lambda self, *a: tmp_path.joinpath(*a))
    assert run.current_contents() == {2: "new"}
