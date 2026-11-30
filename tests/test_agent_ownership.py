"""Agent ownership of planning: provenance, finding-level revision + second review, agent-driven module/unit
proposals with human approval before session specs, the Claude Code guard hook, and failure without fallback.
Fake LLM, no network."""
import importlib.util
import json
from pathlib import Path

import pytest

from ppt_agent import config as C
from ppt_agent import module_planner as MP
from ppt_agent import pipeline as P
from ppt_agent.llm import FakeLLM, LLMError
from ppt_agent.provenance import Provenance, sha256
from ppt_agent.session import load_session, session_origin

from tests.test_deck_review import _review
from tests.test_pipeline_fake import IOT, make_fake

ROOT = Path(__file__).resolve().parent.parent
needs_iot = pytest.mark.skipif(not IOT.exists(), reason="benchmark missing")


@pytest.fixture
def runs(tmp_path, monkeypatch):
    for mod in (C, P, MP):
        monkeypatch.setattr(mod, "RUNS_DIR", tmp_path)
    return tmp_path


def _planned_run(run_id="own"):
    run = P.Run.create(str(IOT), "applied_iot", run_id=run_id)
    doc = run.parse()
    fake = make_fake(doc)
    run.set_llm(fake)
    run.analyze()
    run.make_plan()
    return run, fake


def _entries(run, artifact):
    return [e for e in run.prov.entries() if e["artifact"] == artifact]


# ----------------------------------------------------------------------------- 1. provenance
@needs_iot
def test_provenance_of_model_and_deterministic_artifacts(runs):
    run, _ = _planned_run()
    doc = _entries(run, "01_document.json")[-1]
    assert doc["producer"] == "agent-deterministic" and doc["action"] == "created" and doc["sha256"] == sha256(run.p("01_document.json"))
    an = _entries(run, "02_analysis.json")[-1]
    assert an["producer"] == "agent-model" and an["request_ids"] and an["request_ids"][0]["task"] == "analyze"
    assert {"prompts/analyze.md", "prompts/system.md"} <= {i["path"] for i in an["inputs"]}
    plan = _entries(run, "03_plan/slide_plan.json")[-1]
    assert plan["producer"] == "agent-model" and plan["request_ids"][0]["task"] == "plan"
    assert any(i["path"] == "01_document.json" and i["sha256"] for i in plan["inputs"])
    ver = _entries(run, "03_plan/verification.md")[-1]
    assert ver["producer"] == "agent-deterministic" and not ver["request_ids"]
    assert "ppt_agent/plan_verifier.py" in {i["path"] for i in ver["inputs"]}
    assert all(e["invoked_by"] == "human" for e in run.prov.entries())


# ----------------------------------------------------------------------------- 2. revalidation vs edit
@needs_iot
def test_unchanged_revalidation_is_not_an_edit_and_real_edits_need_an_actor(runs):
    run, _ = _planned_run()
    run.approve(by="Test Person")
    hist = sorted(run.p("03_plan", "history").glob("*.json")) if run.p("03_plan", "history").exists() else []
    run.reload_edited_plan()                                         # nothing changed
    e = _entries(run, "03_plan/slide_plan.json")[-1]
    assert e["action"] == "revalidated" and e["producer"] == "agent-deterministic"
    assert run.state["stages"]["plan"]["note"] == "revalidated (content unchanged)"
    assert run.p("03_plan", "approval.json").exists()                # approval survives a no-op revalidation
    assert (sorted(run.p("03_plan", "history").glob("*.json")) if run.p("03_plan", "history").exists() else []) == hist

    data = json.loads(run.p("03_plan", "slide_plan.json").read_text(encoding="utf-8"))
    data["slides"][0]["title"] = "Edited outside the agent"
    run.p("03_plan", "slide_plan.json").write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(P.PipelineError, match="--actor"):
        run.reload_edited_plan()
    with pytest.raises(P.PipelineError):
        run.reload_edited_plan(actor="orchestrator", reason="  ")
    run.reload_edited_plan(actor="orchestrator", reason="shorten title of slide 1")
    e = _entries(run, "03_plan/slide_plan.json")[-1]
    assert e["action"] == "modified" and e["producer"] == "orchestrator" and e["note"] == "shorten title of slide 1"
    assert "edited by orchestrator" in run.state["stages"]["plan"]["note"]
    assert not run.p("03_plan", "approval.json").exists()


# ----------------------------------------------------------------------------- 3 + 4. findings, ledger, 2nd review
def _revise_responder(old_plan_getter, responses):
    def revise(system, user, schema):
        new = old_plan_getter().model_copy(deep=True)
        new.slides[1].title = "Signals in Two Levels"
        return {"change_summary": "Reframed slide 2.",
                "changes": [{"new_slide": 2, "old_slide": 2, "change": "Retitled", "reason": "review"}],
                "retained_without_changes": [1], "unresolved_questions": ["Which board revision?"],
                "finding_responses": responses, "plan": new.model_dump()}
    return revise


@needs_iot
def test_every_finding_has_an_id_and_missing_or_unresolved_responses_are_reported(runs):
    run, fake = _planned_run()
    fake.responders["deck_review"] = lambda *_: _review(run.plan())
    run.review()
    ids = [f["id"] for f in run.review_rounds()[0]["findings"]]
    assert ids == sorted(set(ids), key=ids.index) and {"R1-P02-1", "R1-N02", "R1-T03"} <= set(ids)
    fake.responders["revise_plan"] = _revise_responder(run.plan, [
        {"finding_id": "R1-P02-1", "status": "addressed", "revised_slides": [2], "change": "explained first", "reason": "ok"},
        {"finding_id": "R1-N02", "status": "not_addressed", "revised_slides": [], "change": "",
         "reason": "the reading's own heading; needs the author's decision"},
        {"finding_id": "R9-P99-1", "status": "addressed", "revised_slides": [], "change": "x", "reason": "x"}])
    run.revise("", with_review=True)
    prompt = next(u for t, u in fake.calls if t == "revise_plan")
    assert "[R1-P02-1 | plan slide 2 | slide, high]" in prompt and "R1-T03" in prompt
    led = json.loads(run.p("03_plan", "reviews", "round1_ledger.json").read_text(encoding="utf-8"))
    status = {r["id"]: r["status"] for r in led["rows"]}
    assert status["R1-P02-1"] == "addressed" and status["R1-N02"] == "not_addressed"
    assert status["R1-T03"] == "no_response"                         # silently dropped finding is caught
    assert "R1-T03" in led["unresolved"] and "R1-N02" in led["unresolved"] and "R1-P02-1" not in led["unresolved"]
    assert led["unknown_response_ids"] == ["R9-P99-1"]
    rs = run.p("03_plan", "revision_summary.md").read_text(encoding="utf-8")
    assert "**no_response**" in rs and "needs the author's decision" in rs
    cp = run.p("03_plan", "review_checkpoint.md").read_text(encoding="utf-8")
    assert "ONLY AN EARLIER VERSION WAS REVIEWED" in cp and "R1-T03" in cp


@needs_iot
def test_review_cycle_reviews_the_revised_plan_and_approval_requires_it(runs):
    run, fake = _planned_run()
    fake.responders["deck_review"] = lambda *_: _review(run.plan())
    fake.responders["revise_plan"] = _revise_responder(run.plan, [])
    run.review()
    with pytest.raises(P.PipelineError):
        run.review()                                                 # same plan version: no silent re-review
    run.revise("", with_review=True)
    assert run.review_status()["state"] == "earlier_version_reviewed_only"
    with pytest.raises(P.PipelineError, match="earlier version"):
        run.approve(by="Test Person")                                # a reviewed draft does not count
    with pytest.raises(P.PipelineError, match="CURRENT plan"):
        run.revise("", with_review=True)                             # review of an older plan cannot drive a revision
    run.review()                                                     # second review, of the revised plan
    st = run.review_status()
    assert st["state"] == "current_plan_reviewed" and st["rounds"] == 2 and st["current_review_round"] == 2
    r2 = run.review_rounds()[1]
    assert r2["plan_sha256"] == st["plan_sha256"] and all(f["id"].startswith("R2-") for f in r2["findings"])
    cp = run.p("03_plan", "review_checkpoint.md").read_text(encoding="utf-8")
    for s in ("Review round 1 (of plan", "Revision responses to round 1", "Review round 2 (of the current plan)",
              "Remaining issues for your decision", "Open findings of the latest review (high)", "Which board revision?"):
        assert s in cp, s
    ap = run.approve(by="Test Person")
    assert ap["review_status"]["state"] == "current_plan_reviewed" and not ap["accepted_unreviewed"]

    run2, fake2 = _planned_run("own2")                               # the one-call workflow
    fake2.responders["deck_review"] = lambda *_: _review(run2.plan())
    fake2.responders["revise_plan"] = _revise_responder(run2.plan, [])
    st = run2.review_cycle()
    assert st["state"] == "current_plan_reviewed" and st["rounds"] == 2
    assert [t for t, _ in fake2.calls].count("deck_review") == 2


@needs_iot
def test_orchestrator_cannot_approve_without_a_human_authorisation(runs, monkeypatch):
    from ppt_agent import provenance
    run, _ = _planned_run()
    monkeypatch.setenv("PPT_AGENT_ACTOR", "orchestrator")
    with pytest.raises(P.PipelineError, match="human decision"):
        run.approve(by="Claude")
    provenance.AUTH_FILE.write_text(json.dumps({"authorisations": [
        {"operation": "approve", "target": "own", "granted_by": "Course Lead", "reason": "approved in review",
         "expires": "2999-01-01T00:00"}]}), encoding="utf-8")
    ap = run.approve(by="Course Lead", accept_unreviewed=True)
    assert ap["decided_by"].startswith("human") and ap["authorisation"]["granted_by"] == "Course Lead"
    assert _entries(run, "03_plan/approval.json")[-1]["invoked_by"] == "orchestrator"


# ----------------------------------------------------------------------------- 5-7. module proposal
def _proposal(readings, minutes=(45, 95), bad_sum=False):
    units = []
    for i, (r, m) in enumerate(zip(readings, minutes), 1):
        prac = 30 if m > 60 else 10
        segs = [{"name": "Concepts", "minutes": m - prac, "kind": "concept", "source_sections": ["## Ideas"]},
                {"name": "Guided practical", "minutes": prac + (5 if bad_sum and i == 1 else 0),
                 "kind": "guided_practical", "source_sections": ["## Practical"]}]
        units.append({"number": i, "title": f"Unit {i} title", "readings": [{"file": r, "sections": []}],
                      "syllabus_units": [f"S{i}"], "learning_objectives": [f"Explain idea {i}"],
                      "recommended_minutes": m, "duration_reasoning": "content volume and a 30-min practical",
                      "delivery_format": "one session", "theory_minutes": m - prac, "practical_minutes": prac,
                      "segments": segs, "builds_on": ["Module 1 topics"], "depends_on_units": [] if i == 1 else [1],
                      "practical_prerequisites": ["Ubuntu 22.04"], "before_class": ["Test the lab"],
                      "fallback": ["Instructor demo"], "scope_exclusions": ["tuning"],
                      "unit_rules": [f"Unit {i}: keep the reading's names"], "risks": []})
    return {"module_title": "Module X", "summary": "s", "structure_rationale": "one unit per reading",
            "audience_note": "beginners", "environment": "ROS 2 Humble", "module_rules": ["Never claim a run"],
            "units": units, "coverage_matrix": [{"syllabus_item": "S1", "source": "syllabus", "covered_by_units": [1],
                                                 "coverage": "full", "evidence": "reading 1"},
                                                {"syllabus_item": "Tuning", "source": "brochure", "covered_by_units": [],
                                                 "coverage": "not_covered", "evidence": "readings say read-only"}],
            "dependencies": [{"item": "saved map", "needed_by_units": [1, 2], "comes_from": "Module 4",
                              "status": "taught_earlier", "risk": "high", "note": "default spawn"}],
            "gaps": [{"kind": "missing_resource", "description": "code folder not supplied", "affects_units": [2],
                      "evidence": "reading 2 says 'in the code folder'", "decision_needed": True}],
            "delivery_notes": "", "open_questions": []}


@pytest.fixture
def module_inputs(tmp_path):
    d = tmp_path / "src"
    d.mkdir()
    (d / "Unit_1_A.md").write_text("# Unit 1 A\n## Ideas\nalpha\n## Practical\nrun it\n", encoding="utf-8")
    (d / "Unit_2_B.md").write_text("# Unit 2 B\n## Ideas\nbeta\n## Practical\nlaunch\n", encoding="utf-8")
    (d / "syllabus.md").write_text("| Unit | Topic |\n|---|---|\n| 1 | S1 |\n| 2 | S2 |\n", encoding="utf-8")
    return d


def _module(runs, module_inputs, fake):
    mp = MP.ModulePlan.create("modx", "ros2_essentials", [str(module_inputs / "Unit_1_A.md"),
                                                          str(module_inputs / "Unit_2_B.md")],
                              syllabus=[str(module_inputs / "syllabus.md")], slot_minutes=60)
    mp.set_llm(fake)
    return mp


def test_agent_proposes_units_durations_and_segments(runs, module_inputs):
    fake = FakeLLM({"propose_session": lambda *_: _proposal(["Unit_1_A.md", "Unit_2_B.md"])})
    mp = _module(runs, module_inputs, fake)
    p = mp.propose()
    prompt = fake.calls[0][1]
    for s in ("Reading file: Unit_1_A.md", "Reading file: Unit_2_B.md", "| 2 | S2 |", "Teaching standards",
              "not as a target duration", "Do NOT give\n  every unit the same length"):
        assert s in prompt, s
    assert [u.recommended_minutes for u in p.units] == [45, 95]       # content-driven, not forced to the slot
    assert not [f for f in mp.findings() if f["severity"] == "error"]
    md = (mp.dir / "proposal" / "proposal.md").read_text(encoding="utf-8")
    for s in ("AWAITING YOUR APPROVAL", "Syllabus coverage matrix", "**not_covered**", "[decision needed]",
              "Why 95 minutes", "| 2 | Guided practical | guided_practical | 30 |", "propose_session#fake-1"):
        assert s in md, s
    e = mp.prov.latest("proposal/proposal.json")
    assert e["producer"] == "agent-model" and e["request_ids"][0]["response_id"] == "fake-1"
    assert any(i["path"].endswith("inputs/readings/Unit_2_B.md") and i["sha256"] for i in e["inputs"])
    assert not (mp.dir / "sessions").exists()                        # nothing generated before approval


def test_invalid_proposal_gets_one_agent_correction(runs, module_inputs):
    fake = FakeLLM({"propose_session": lambda *_: _proposal(["Unit_1_A.md", "Unit_2_B.md"], bad_sum=True),
                    "revise_proposal": lambda *_: {"change_summary": "fixed sums", "responses": [
                        {"feedback_point": "segment total", "response": "practical now 10 min"}],
                        "proposal": _proposal(["Unit_1_A.md", "Unit_2_B.md"])}})
    mp = _module(runs, module_inputs, fake)
    mp.propose()
    assert [t for t, _ in fake.calls] == ["propose_session", "revise_proposal"]
    assert "segments add up to 50" in fake.calls[1][1]
    assert mp.state["version"] == 2 and not [f for f in mp.findings() if f["severity"] == "error"]
    bad = MP.validate_proposal(MP.ModuleProposal.model_validate(_proposal(["Unit_1_A.md", "Invented.md"])),
                               ["Unit_1_A.md", "Unit_2_B.md"])
    codes = {f["code"] for f in bad}
    assert {"unknown_reading", "reading_unassigned"} <= codes


def test_session_specs_only_from_an_approved_proposal_with_provenance(runs, module_inputs, monkeypatch):
    fake = FakeLLM({"propose_session": lambda *_: _proposal(["Unit_1_A.md", "Unit_2_B.md"]),
                    "revise_proposal": lambda *_: {"change_summary": "c", "responses": [],
                                                   "proposal": _proposal(["Unit_1_A.md", "Unit_2_B.md"], (50, 95))}})
    mp = _module(runs, module_inputs, fake)
    mp.propose()
    with pytest.raises(MP.ModulePlanError, match="not approved"):
        mp.make_sessions()
    monkeypatch.setenv("PPT_AGENT_ACTOR", "orchestrator")
    with pytest.raises(MP.ModulePlanError, match="human decision"):
        mp.approve("Claude")
    monkeypatch.setenv("PPT_AGENT_ACTOR", "human")
    appr = mp.approve("Course Lead")
    assert appr["proposal_sha256"] == sha256(mp.dir / "proposal" / "proposal.json")
    files = mp.make_sessions()
    s1 = load_session(files[0])
    assert s1["target_minutes"] == 45 and [g["minutes"] for g in s1["segments"]] == [35, 10]
    assert s1["provenance"]["module_id"] == "modx" and s1["provenance"]["approved_by"] == "Course Lead"
    assert "Never claim a run" in s1["teaching_rules"] and s1["learning_objectives"] == ["Explain idea 1"]
    o = session_origin(files[0], s1)
    assert o["kind"] == "approved-agent-proposal" and o["verified"]
    assert mp.prov.latest("sessions/unit1_session.toml")["producer"] == "agent-deterministic"

    # a run planned from it records the verified origin
    run = P.Run.create(s1["reading"], "ros2_essentials", run_id="from_module", session_path=str(files[0]))
    assert run.state["session_origin"]["verified"] and run.state["session_origin"]["kind"] == "approved-agent-proposal"
    assert "approved-agent-proposal" in run.prov.latest("input/session.toml")["note"]

    # a hand-written spec is labelled as such; a tampered generated spec is no longer verified
    hand = module_inputs / "hand.toml"
    hand.write_text('title = "x"\ntarget_minutes = 60\n', encoding="utf-8")
    assert session_origin(hand, load_session(hand))["kind"] == "hand-written"
    files[1].write_text(files[1].read_text(encoding="utf-8").replace("target_minutes = 95", "target_minutes = 60"),
                        encoding="utf-8")
    o2 = session_origin(files[1], load_session(files[1]))
    assert not o2["verified"] and "changed after it was generated" in o2["note"]

    # a new proposal version invalidates the approval; a tampered proposal cannot be approved
    mp.revise("make unit 1 fifty minutes")
    assert mp.approval() is None
    with pytest.raises(MP.ModulePlanError):
        mp.make_sessions()
    pj = mp.dir / "proposal" / "proposal.json"
    pj.write_text(pj.read_text(encoding="utf-8").replace('"Module X"', '"Module Y"'), encoding="utf-8")
    with pytest.raises(MP.ModulePlanError, match="outside the agent"):
        mp.approve("Course Lead")


# ----------------------------------------------------------------------------- 8. guard hook
def _guard(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("claude_guard", ROOT / "tools" / "claude_guard.py")
    g = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(g)
    monkeypatch.setattr(g, "ROOT", tmp_path)
    monkeypatch.setattr(g, "CHANGELOG", tmp_path / "runs" / "_changelog" / "orchestrator_changes.jsonl")
    return g


def _decision(g, tool, **ti):
    out = g.pre({"tool_name": tool, "tool_input": ti})
    return out["hookSpecificOutput"]["permissionDecision"] if out else "allow"


def test_guard_hook_blocks_direct_artifact_writes_and_allows_agent_operations(tmp_path, monkeypatch):
    g = _guard(tmp_path, monkeypatch)
    root = tmp_path.as_posix()
    assert _decision(g, "Write", file_path=f"{root}/runs/r1/03_plan/slide_plan.json") == "deny"
    assert _decision(g, "Edit", file_path=f"{root}/runs/r1/04_content/slide_02.json") == "deny"
    assert _decision(g, "Edit", file_path=f"{root}/runs/_modules/m/proposal/proposal.json") == "deny"
    assert _decision(g, "Write", file_path=f"{root}/.claude/ppt_agent_authorisations.json") == "deny"
    assert _decision(g, "Edit", file_path=f"{root}/ppt_agent/pipeline.py") == "allow"
    assert _decision(g, "Bash", command="echo x >> runs/r1/03_plan/timing_review.md") == "deny"
    assert _decision(g, "Bash", command="cp notes.json runs/r1/04_content/notes_addenda.json") == "deny"
    assert _decision(g, "PowerShell", command="Remove-Item runs\\r1\\03_plan\\approval.json") == "deny"
    assert _decision(g, "Bash", command="python - <<'EOF'\np = Path('runs/r1/03_plan/slide_plan.json')\np.write_text('{}')\nEOF") == "deny"
    assert _decision(g, "Bash", command="cat runs/r1/03_plan/slide_plan.md; grep x runs/r1/run.json") == "allow"
    assert _decision(g, "Bash", command="cp runs/r1/03_plan/slide_plan.md deliverables/x.md") == "allow"
    assert _decision(g, "Bash", command="python -m ppt_agent review-cycle r1") == "allow"
    assert _decision(g, "Bash", command="python -m ppt_agent edit-content r1 --edits e.json") == "allow"
    assert _decision(g, "Bash", command="python -m ppt_agent approve r1 --by me") == "deny"
    assert _decision(g, "Bash", command="python -m ppt_agent approve-proposal m5 --by me") == "deny"
    # explicitly authorised by a person
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".claude" / "ppt_agent_authorisations.json").write_text(json.dumps({"authorisations": [
        {"operation": "edit", "target": "runs/r1/04_content/slide_02.json", "granted_by": "Lead", "reason": "typo",
         "expires": "2999-01-01T00:00"},
        {"operation": "approve-proposal", "target": "m5", "granted_by": "Lead", "reason": "approved in meeting",
         "expires": "2999-01-01T00:00"},
        {"operation": "edit", "target": "runs/r1/03_plan/*", "granted_by": "Lead", "reason": "old",
         "expires": "2000-01-01T00:00"}]}), encoding="utf-8")
    assert _decision(g, "Edit", file_path=f"{root}/runs/r1/04_content/slide_02.json") == "allow"
    assert _decision(g, "Bash", command="python -m ppt_agent approve-proposal m5 --by Lead") == "allow"
    assert _decision(g, "Write", file_path=f"{root}/runs/r1/03_plan/slide_plan.json") == "deny"   # expired
    log = (tmp_path / "runs" / "_changelog" / "orchestrator_changes.jsonl").read_text(encoding="utf-8")
    assert '"authorised_edit"' in log


def test_guard_hook_logs_prompt_and_validator_changes_with_affected_runs(tmp_path, monkeypatch):
    g = _guard(tmp_path, monkeypatch)
    (tmp_path / "prompts").mkdir()
    (tmp_path / "prompts" / "plan.md").write_text("new prompt", encoding="utf-8")
    pv = Provenance(tmp_path / "runs" / "r_uses")
    (tmp_path / "runs" / "r_uses").mkdir(parents=True)
    pv._append({"artifact": "03_plan/slide_plan.json", "action": "created", "inputs": [{"path": "prompts/plan.md", "sha256": "old"}]})
    (tmp_path / "runs" / "r_other").mkdir()
    Provenance(tmp_path / "runs" / "r_other")._append({"artifact": "x", "action": "created", "inputs": []})
    (tmp_path / "runs" / "r_legacy").mkdir()
    (tmp_path / "runs" / "r_legacy" / "run.json").write_text("{}", encoding="utf-8")
    out = g.post({"tool_name": "Edit", "tool_input": {"file_path": f"{tmp_path.as_posix()}/prompts/plan.md"}})
    assert "r_uses" in out["hookSpecificOutput"]["additionalContext"]
    e = json.loads((tmp_path / "runs" / "_changelog" / "orchestrator_changes.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert e["file"] == "prompts/plan.md" and e["affected_runs"] == ["r_uses"] and e["runs_without_provenance"] == 1
    assert e["sha256_after"] and e["at"]
    assert g.post({"tool_name": "Edit", "tool_input": {"file_path": f"{tmp_path.as_posix()}/notes.md"}}) is None


# ----------------------------------------------------------------------------- 9. failure, no fallback
@needs_iot
def test_model_failure_stops_the_stage_without_any_substitute(runs):
    run = P.Run.create(str(IOT), "applied_iot", run_id="fail")
    doc = run.parse()
    fake = make_fake(doc)
    run.set_llm(fake)
    run.analyze()

    def boom(*_):
        raise LLMError("plan failed after 4 attempts: timeout")
    fake.responders["plan"] = boom
    with pytest.raises(LLMError):
        run.make_plan()
    assert not run.p("03_plan", "slide_plan.json").exists()
    fails = [e for e in run.prov.entries() if e["action"] == "failed"]
    assert fails and fails[-1]["operation"] == "plan" and "timeout" in fails[-1]["note"]
    assert not _entries(run, "03_plan/slide_plan.json")


def test_context_files_of_any_text_type_are_read_and_input_failures_are_recorded(runs, module_inputs):
    (module_inputs / "check.sh").write_text("#!/bin/bash\nros2 pkg prefix nav2_bringup\n", encoding="utf-8")
    (module_inputs / "broken.docx").write_bytes(b"not a docx")
    fake = FakeLLM({"propose_session": lambda *_: _proposal(["Unit_1_A.md", "Unit_2_B.md"])})
    mp = MP.ModulePlan.create("modctx", "ros2_essentials", [str(module_inputs / "Unit_1_A.md"),
                                                            str(module_inputs / "Unit_2_B.md")],
                              context=[str(module_inputs / "check.sh"), str(module_inputs / "broken.docx")])
    mp.set_llm(fake)
    with pytest.raises(Exception):
        mp.propose()                                                 # unreadable input: fails, recorded, no proposal
    assert [e for e in mp.prov.entries() if e["action"] == "failed"] and not fake.calls
    assert MP.ModulePlan("modctx").state["status"] == "proposal_failed"
    (mp.dir / "inputs" / "context" / "broken.docx").unlink()          # (test only) the person removes the bad input
    mp.state["inputs"]["context"] = [c for c in mp.state["inputs"]["context"] if not c.endswith(".docx")]
    mp.save()
    mp2 = MP.ModulePlan("modctx")
    mp2.set_llm(fake)
    mp2.propose()
    assert "ros2 pkg prefix nav2_bringup" in fake.calls[0][1]
    with pytest.raises(MP.ModulePlanError, match="revise-proposal"):
        mp2.propose()


def test_proposal_failure_writes_no_proposal(runs, module_inputs):
    def boom(*_):
        raise LLMError("propose_session: AuthenticationError")
    mp = _module(runs, module_inputs, FakeLLM({"propose_session": boom}))
    with pytest.raises(LLMError):
        mp.propose()
    assert not (mp.dir / "proposal" / "proposal.json").exists() and mp.state["status"] == "proposal_failed"
    assert [e for e in mp.prov.entries() if e["action"] == "failed"]


def test_agent_has_no_claude_or_anthropic_code_path():
    for f in (ROOT / "ppt_agent").rglob("*.py"):
        t = f.read_text(encoding="utf-8").lower()
        assert "import anthropic" not in t and "from anthropic" not in t and "claude" not in t.replace(
            "claude code", "").replace("claude_guard", "").replace(".claude", ""), f


# ----------------------------------------------------------------------------- instruction-based approvals
INSTR = "I want you to run the commands; proceed with Module 5 (test instruction)"


def _clean_review(plan):
    r = _review(plan)
    for s in r["slides"]:
        s["issues"] = []
    return r


@needs_iot
def test_orchestrator_approves_on_a_quoted_instruction_only_through_the_gates(runs, monkeypatch):
    # This test is about the approval gates. Its stand-in plan is not a beginner-first plan (it has no quiz slides), so
    # the beginner plan checks (tests/test_beginner_spec_phase2.py) are switched off here.
    monkeypatch.setattr(P, "beginner_plan_findings", lambda *a, **k: [])
    run, fake = _planned_run()
    monkeypatch.setenv("PPT_AGENT_ACTOR", "orchestrator")
    with pytest.raises(P.PipelineError, match="human decision"):
        run.approve(by="mmk", instruction="ok")                      # too short to be a quoted instruction
    with pytest.raises(P.PipelineError, match="not reviewed"):
        run.approve(by="mmk", instruction=INSTR)
    fake.responders["deck_review"] = lambda *_: _review(run.plan())  # leaves a high-priority finding open
    fake.responders["revise_plan"] = _revise_responder(run.plan, [])
    run.review_cycle()
    with pytest.raises(P.PipelineError, match="high-priority"):
        run.approve(by="mmk", instruction=INSTR)
    with pytest.raises(P.PipelineError, match="reserved for the person"):
        run.approve(by="mmk", instruction=INSTR, accept_unreviewed=True)
    fake.responders["deck_review"] = lambda *_: _clean_review(run.plan())
    run.revise("", with_review=True)
    run.review(force=True)                                           # the fake revision returns the same plan
    ap = run.approve(by="mmk", instruction=INSTR)
    assert ap["decided_by"] == "user instruction (executed by orchestrator)" and ap["user_instruction"] == INSTR
    e = _entries(run, "03_plan/approval.json")[-1]
    assert e["invoked_by"] == "orchestrator" and "executed by orchestrator" in e["note"]


def test_guard_allows_approval_commands_only_with_a_quoted_instruction(tmp_path, monkeypatch):
    g = _guard(tmp_path, monkeypatch)
    assert _decision(g, "Bash", command="python -m ppt_agent approve-proposal m5 --by mmk") == "deny"
    assert _decision(g, "Bash", command=f'python -m ppt_agent approve-proposal m5 --by mmk --instruction "{INSTR}"') == "allow"
    assert _decision(g, "Bash", command="python -m ppt_agent approve r1 --by mmk --instruction-file i.txt") == "allow"
    log = (tmp_path / "runs" / "_changelog" / "orchestrator_changes.jsonl").read_text(encoding="utf-8")
    assert '"instructed_approval"' in log
