"""Reading review and update workflow (fake LLM, small synthetic reading/deck/run; no network)."""
import importlib.util
import json
from pathlib import Path

import pytest
from pptx import Presentation
from pptx.util import Inches

from ppt_agent import config as C
from ppt_agent import pipeline as P
from ppt_agent import reading_review as RR
from ppt_agent.llm import FakeLLM, LLMError
from ppt_agent.provenance import sha256

ROOT = Path(__file__).resolve().parent.parent

READING = """# Unit 1: Building a Map

## 1. Introduction
SLAM builds a map while the robot localises itself.

## 2. Launching SLAM Toolbox
Start mapping with:

```bash
ros2 launch slam_toolbox online_async_launch.py
```

The map appears on the /map topic.

## 3. Saving the map
Save it when the walls are closed.
"""


def _deck(path: Path) -> Path:
    prs = Presentation()
    for i, (text, notes) in enumerate([("Welcome", ""), ("Building a Map", ""),
                                       ("Launch SLAM Toolbox\n$ ros2 launch slam_toolbox online_async_launch.py \\\n"
                                        "    slam_params_file:=$HOME/slam_config/slam_params.yaml use_sim_time:=true",
                                        "Always pass use_sim_time:=true with the simulator."),
                                       ("Check /map\nros2 topic echo /map --once", "Transient local QoS."),
                                       ("Thank you", "")], 1):
        s = prs.slides.add_slide(prs.slide_layouts[6])
        tb = s.shapes.add_textbox(Inches(0.5), Inches(0.5), Inches(8), Inches(3))
        tb.text_frame.text = text
        if notes:
            s.notes_slide.notes_text_frame.text = notes
    prs.save(path)
    return path


@pytest.fixture
def setup(tmp_path, monkeypatch):
    for mod in (C, P, RR):
        monkeypatch.setattr(mod, "RUNS_DIR", tmp_path / "runs")
    src = tmp_path / "src"
    src.mkdir()
    reading = src / "Unit_1_Building.md"
    reading.write_text(READING, encoding="utf-8")
    deck = _deck(src / "final_unit1.pptx")
    run = tmp_path / "runs" / "m_u1"
    (run / "04_content").mkdir(parents=True)
    (run / "03_plan").mkdir(parents=True)
    (run / "run.json").write_text("{}", encoding="utf-8")
    (run / "04_content" / "content_edits.json").write_text(json.dumps([
        {"slide": 1, "edits": [{"path": "command", "set": "add use_sim_time:=true"}], "note": "final validation",
         "at": "2026-11-20"}]), encoding="utf-8")
    (run / "04_content" / "notes_addenda.json").write_text(json.dumps({"2": "Checked on a substitute robot."}), encoding="utf-8")
    (run / "02_analysis.json").write_text(json.dumps({"conflicts": [{"description": "launch lacks sim time"}], "gaps": []}),
                                          encoding="utf-8")
    syl = src / "syllabus.md"
    syl.write_text("| Unit | Topic |\n|---|---|\n| 1 | SLAM |\n", encoding="utf-8")
    ref = src / "transcript.md"
    ref.write_text("$ ros2 topic echo /map --once\nheader: ...\n", encoding="utf-8")
    return {"reading": reading, "deck": deck, "run": "m_u1", "syl": syl, "ref": ref, "tmp": tmp_path}


def _finding(**kw):
    base = {"category": "command_or_configuration", "change_type": "technical_correction",
            "reading_section": "2. Launching SLAM Toolbox", "ppt_slides": [3],
            "current_reading_content": "launch without parameters", "change_needed": "add the params file and sim time",
            "rationale": "the deck was corrected", "operation": "replace",
            "reading_anchor": "ros2 launch slam_toolbox online_async_launch.py",
            "proposed_text": "ros2 launch slam_toolbox online_async_launch.py \\\n    slam_params_file:=$HOME/slam_config/slam_params.yaml use_sim_time:=true",
            "evidence": [{"source": "ppt_notes", "reference": "notes of deck slide 3",
                          "quote": "Always pass use_sim_time:=true with the simulator."}],
            "confidence": "high", "uncertainty": "", "requires_sme_review": False}
    base.update(kw)
    return base


FINDINGS = [
    _finding(),
    _finding(category="missing_or_insufficient_explanation", change_type="missing_explanation",
             reading_section="2. Launching SLAM Toolbox", ppt_slides=[4], operation="insert_after",
             reading_anchor="The map appears on the /map topic.",
             proposed_text="Check it once with `ros2 topic echo /map --once`; the topic uses transient local QoS.",
             evidence=[{"source": "ppt_slide", "reference": "deck slide 4", "quote": "ros2 topic echo /map --once"}]),
    _finding(category="pedagogical_simplification_only", change_type="no_change", operation="none", reading_anchor="",
             proposed_text="", reading_section="1. Introduction", ppt_slides=[2],
             change_needed="the deck title is shorter; the reading should keep its fuller introduction"),
    _finding(change_type="terminology_alignment", category="terminology_inconsistency", reading_anchor="Save it when walls close",
             proposed_text="Save it once the walls are closed.", reading_section="3. Saving the map", ppt_slides=[]),
    _finding(change_type="optional_enhancement", category="concept_missing_from_reading", ppt_slides=[9],
             operation="insert_after", reading_anchor="Save it when the walls are closed.",
             proposed_text="Use `ros2 topic list --bogus` to check.", reading_section="3. Saving the map",
             requires_sme_review=True, uncertainty="flag not in any source"),
]


def _create(setup):
    return RR.ReadingReview.create("rev1", "ros2_essentials",
                                   [{"reading": setup["reading"], "deck": setup["deck"], "run": setup["run"]}],
                                   syllabus=[setup["syl"]], references=[setup["ref"]])


def _compared(setup):
    rr = _create(setup)
    fake = FakeLLM({"reading_compare_u1": lambda *_: {"summary": "Mostly aligned.", "findings": FINDINGS,
                                                       "unresolved_questions": ["Is the params file installed?"]}})
    rr.set_llm(fake)
    rr.compare()
    return rr, fake


def test_inputs_are_copied_and_extracted_without_touching_the_originals(setup):
    before = sha256(setup["reading"])
    rr = _create(setup)
    ud = rr.dir / "inputs" / "unit1"
    deck = (ud / "deck_text.md").read_text(encoding="utf-8")
    assert "### Deck slide 3" in deck and "slam_params_file:=$HOME" in deck
    assert "**Speaker notes (deck slide 3):**\nAlways pass use_sim_time:=true" in deck
    corr = (ud / "corrections.md").read_text(encoding="utf-8")
    assert "deck slide 3: command -> add use_sim_time:=true" in corr        # plan slide 1 + 2 bookends
    assert "deck slide 4: Checked on a substitute robot." in corr
    assert "launch lacks sim time" in (ud / "analysis.md").read_text(encoding="utf-8")
    assert sha256(setup["reading"]) == before and sha256(ud / "original" / "Unit_1_Building.md") == before
    e = rr.prov.latest("inputs/unit1/deck_text.md")
    assert e["producer"] == "agent-deterministic" and e["inputs"][0]["sha256"] == sha256(setup["deck"])
    assert rr.state["units"][0]["n_slides"] == 5


def test_agent_compares_and_every_finding_is_numbered_and_checked(setup):
    rr, fake = _compared(setup)
    task, prompt = fake.calls[0]
    for s in ("ORIGINAL READING", "Start mapping with:", "### Deck slide 4", "Checked on a substitute robot",
              "| 1 | SLAM |", "$ ros2 topic echo /map --once", "launch lacks sim time", "pedagogical simplifications"):
        assert s in prompt, s
    fs = {f["id"]: f for f in rr.findings()}
    assert list(fs) == ["U1-F01", "U1-F02", "U1-F03", "U1-F04", "U1-F05"]
    assert not fs["U1-F01"]["checks"]["errors"] and not fs["U1-F02"]["checks"]["errors"]
    assert any("not found verbatim" in x for x in fs["U1-F04"]["checks"]["errors"])          # invented anchor
    assert any("do not exist" in x for x in fs["U1-F05"]["checks"]["errors"])                # slide 9 of 5
    md = (rr.dir / "proposal" / "proposal.md").read_text(encoding="utf-8")
    for s in ("AWAITING YOUR APPROVAL", "U1-F01", "technical correction", "**SME review**", "Proposed text",
              "Blocked by automated checks: U1-F04, U1-F05", "Is the params file installed?"):
        assert s in md, s
    e = rr.prov.latest("findings/unit1_v1.json")
    assert e["producer"] == "agent-model" and e["request_ids"][0]["task"] == "reading_compare_u1"
    assert not (rr.dir / "updated").exists()


def test_approval_is_human_only_and_respects_checks(setup, monkeypatch):
    rr, _ = _compared(setup)
    with pytest.raises(RR.ReadingReviewError, match="no approval"):
        rr.apply()
    monkeypatch.setenv("PPT_AGENT_ACTOR", "orchestrator")
    with pytest.raises(RR.ReadingReviewError, match="human decision"):
        rr.approve("Claude", approve_all=True)
    monkeypatch.setenv("PPT_AGENT_ACTOR", "human")
    with pytest.raises(RR.ReadingReviewError, match="blocked"):
        rr.approve("Lead", approve_all=True)
    with pytest.raises(RR.ReadingReviewError, match="no change"):
        rr.approve("Lead", approve_ids=["U1-F03"])
    with pytest.raises(RR.ReadingReviewError, match="unknown"):
        rr.approve("Lead", approve_ids=["U9-F01"])
    appr = rr.approve("Lead", approve_all=True, reject_ids=["U1-F04", "U1-F05"])
    assert appr["approved"] == ["U1-F01", "U1-F02"] and appr["rejected"] == ["U1-F04", "U1-F05"]
    assert rr.prov.latest("approval.json")["producer"] == "human"


def test_apply_changes_only_approved_sections_of_a_copy(setup):
    rr, _ = _compared(setup)
    rr.approve("Lead", approve_ids=["U1-F02"], reject_ids=["U1-F04", "U1-F05"])
    before = sha256(setup["reading"])
    res = rr.apply()
    assert res[1] == {"applied": ["U1-F02"], "not_applied": []}
    new = (rr.dir / "updated" / "Unit_1_Building.md").read_text(encoding="utf-8")
    assert "The map appears on the /map topic.\n\nCheck it once with `ros2 topic echo /map --once`" in new
    assert "ros2 launch slam_toolbox online_async_launch.py\n```" in new          # U1-F01 not approved: untouched
    assert new.replace("\n\nCheck it once with `ros2 topic echo /map --once`; the topic uses transient local QoS.", "") == READING
    assert sha256(setup["reading"]) == before
    ch = json.loads((rr.dir / "changes" / "unit1.json").read_text(encoding="utf-8"))
    assert ch[0]["before"] == "The map appears on the /map topic." and ch[0]["status"] == "applied"
    assert rr.prov.latest("updated/Unit_1_Building.md")["producer"] == "agent-deterministic"


def test_tampered_proposal_or_original_blocks_apply(setup):
    rr, _ = _compared(setup)
    rr.approve("Lead", approve_ids=["U1-F01"], reject_ids=["U1-F04", "U1-F05"])
    setup["reading"].write_text(READING + "\nedited\n", encoding="utf-8")
    with pytest.raises(RR.ReadingReviewError, match="original reading"):
        rr.apply()
    setup["reading"].write_text(READING, encoding="utf-8")
    pf = rr.dir / "proposal" / "findings.json"
    pf.write_text(pf.read_text(encoding="utf-8").replace("Mostly aligned.", "Edited."), encoding="utf-8")
    with pytest.raises(RR.ReadingReviewError, match="changed after approval"):
        rr.apply()


def test_validate_and_export_package(setup):
    rr, fake = _compared(setup)
    rr.approve("Lead", approve_all=True, reject_ids=["U1-F04", "U1-F05"])
    rr.apply()
    fake.responders["reading_alignment_u1"] = lambda *_: {
        "summary": "Aligned after the update.", "unresolved": ["Params file location differs by machine."],
        "finding_checks": [{"finding_id": "U1-F01", "resolved": True, "note": "launch line updated"},
                           {"finding_id": "U1-F02", "resolved": True, "note": "check added"}],
        "items": [{"topic": "Launch", "ppt_slides": [3], "reading_section": "2. Launching SLAM Toolbox",
                   "status": "aligned", "note": ""},
                  {"topic": "Saving", "ppt_slides": [], "reading_section": "3. Saving the map",
                   "status": "still_different", "note": "deck has no saving slide"}]}
    with pytest.raises(RR.ReadingReviewError, match="validate"):
        rr.export(setup["tmp"] / "pkg")
    checks = rr.validate()
    c = checks["1"]
    assert all(x["text_present"] for x in c["findings"]) and c["unaccounted_length_change"] == 0 and c["original_unchanged"]
    cmd = {x["command"]: x for x in c["commands"]}
    assert cmd["ros2 topic echo /map --once"]["new"] and cmd["ros2 topic echo /map --once"]["humble_syntax"] == "ok"
    prompt = next(u for t, u in fake.calls if t == "reading_alignment_u1")
    assert "U1-F01" in prompt and "U1-F04" in prompt and "UPDATED READING" in prompt
    files = rr.export(setup["tmp"] / "pkg")
    names = {f.name for f in files}
    assert {"Unit_1_Building.md", "CHANGELOG.md", "ALIGNMENT_REPORT.md", "UNRESOLVED.md", "PROVENANCE.md", "README.md"} <= names
    assert sorted(p.name for p in (setup["tmp"] / "pkg").iterdir()) == ["Unit_1_Building.md"]   # deliverables: readings only
    rep = rr.dir / "export"
    cl = (rep / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "**Original:**" in cl and "slam_params_file" in cl
    un = (rep / "UNRESOLVED.md").read_text(encoding="utf-8")
    assert "deck has no saving slide" in un and "U1-F05 needs subject-matter review (not approved)" in un and "U1-F04 was rejected" in un
    pv = (rep / "PROVENANCE.md").read_text(encoding="utf-8")
    assert "| human | 1:" in pv and "agent-model" in pv
    # never written over an original
    orig_pkg = setup["tmp"] / "orig_pkg"
    orig_pkg.mkdir(parents=True)
    rr.state["units"][0]["original_source"] = str(orig_pkg / "Unit_1_Building.md")
    (orig_pkg / "Unit_1_Building.md").write_text(READING, encoding="utf-8")
    with pytest.raises(RR.ReadingReviewError, match="overwrite an original"):
        rr.export(orig_pkg)


def _rev(f, ids, disp, why="reason"):
    return {**f, "original_ids": ids, "disposition": disp, "disposition_reason": why}


def test_revision_keeps_ids_and_records_every_disposition(setup, monkeypatch):
    rr, fake = _compared(setup)
    merged = _finding(change_type="technical_correction", reading_section="2. Launching SLAM Toolbox", ppt_slides=[3, 4],
                      operation="replace", reading_anchor="The map appears on the /map topic.",
                      proposed_text="The map appears on the /map topic; check it once with `ros2 topic echo /map --once`.")
    unresolved = _finding(change_type="missing_explanation", operation="none", reading_anchor="", proposed_text="",
                          reading_section="3. Saving the map", ppt_slides=[], requires_sme_review=True,
                          uncertainty="no source gives the save flags")
    sme = _finding(change_type="terminology_alignment", category="terminology_inconsistency", operation="replace",
                   reading_anchor="Save it when the walls are closed.", proposed_text="Save the map once the walls close.",
                   reading_section="3. Saving the map", ppt_slides=[], requires_sme_review=True, uncertainty="wording")
    fake.responders["reading_revise_u1_v2"] = lambda *_: {
        "summary": "Revised.", "unresolved_questions": [],
        "findings": [_rev(FINDINGS[0], ["U1-F01"], "unchanged"),
                     _rev(merged, ["U1-F02", "U1-F05"], "consolidated", "same passage"),
                     _rev(FINDINGS[2], ["U1-F03"], "unchanged"),
                     _rev(unresolved, ["U1-F04"], "unresolved", "anchor not supported"),
                     _rev(sme, [], "new", "feedback asked for it")],
        "removed": []}
    s = rr.revise(1, "Consolidate F02/F05; leave F04 unresolved.")
    fs = {f["id"]: f for f in rr.findings()}
    assert list(fs) == ["U1-F01", "U1-F02", "U1-F03", "U1-F04", "U1-F06"]       # ids kept; new one numbered after
    assert fs["U1-F02"]["disposition"] == "consolidated" and fs["U1-F02"]["original_ids"] == ["U1-F02", "U1-F05"]
    assert fs["U1-F04"]["disposition"] == "unresolved" and not fs["U1-F04"]["approvable"] and not fs["U1-F04"]["checks"]["errors"]
    assert s["unresolved"] == ["U1-F04"] and s["sme_review"] == ["U1-F06"] and s["proposed_changes"] == 3
    md = (rr.dir / "proposal" / "proposal.md").read_text(encoding="utf-8")
    for x in ("Original readings unchanged: **yes**", "final decks unchanged: **yes**", "Part 2: changes that need subject",
              "Part 3: unresolved", "**U1-F02** merges U1-F02, U1-F05", "Disposition:** consolidated (from U1-F02, U1-F05)"):
        assert x in md, x
    # approval: --all leaves SME findings out; SME needs explicit resolution; unresolved/no-change cannot be approved
    with pytest.raises(RR.ReadingReviewError, match="no change"):
        rr.approve("Lead", approve_ids=["U1-F04"])
    with pytest.raises(RR.ReadingReviewError, match="subject-matter review"):
        rr.approve("Lead", approve_ids=["U1-F06"])
    appr = rr.approve("Lead", approve_all=True)
    assert appr["approved"] == ["U1-F01", "U1-F02"] and appr["undecided"] == ["U1-F06"]


def test_revision_must_account_for_every_previous_id(setup):
    rr, fake = _compared(setup)
    fake.responders["reading_revise_u1_v2"] = lambda *_: {
        "summary": "Revised.", "unresolved_questions": [],
        "findings": [_rev(FINDINGS[0], ["U1-F01"], "revised"), _rev(FINDINGS[1], ["U1-F99"], "revised")],
        "removed": [{"id": "U1-F05", "reason": "classroom pacing only"}]}
    rr.revise(1, "x")
    u = json.loads((rr.dir / "proposal" / "findings.json").read_text(encoding="utf-8"))["units"]["1"]
    assert u["unaccounted_previous_ids"] == ["U1-F02", "U1-F03", "U1-F04"]
    assert any("U1-F99" in p for p in u["id_problems"]) and u["removed"][0]["id"] == "U1-F05"
    assert {f["id"] for f in rr.findings()} == {"U1-F01", "U1-F06"}           # bogus id gets a fresh number
    md = (rr.dir / "proposal" / "proposal.md").read_text(encoding="utf-8")
    assert "Revision accounting problems" in md and "**U1-F05** (unit 1, removed in version 2): classroom pacing only" in md


def test_revision_and_failure_without_fallback(setup):
    rr, fake = _compared(setup)
    fixed = [_rev(f, [f"U1-F0{i}"], "unchanged") for i, f in enumerate(FINDINGS[:3], 1)]
    fake.responders["reading_revise_u1_v2"] = lambda *_: {
        "summary": "Revised.", "findings": fixed, "unresolved_questions": [],
        "removed": [{"id": "U1-F04", "reason": "invented anchor"}, {"id": "U1-F05", "reason": "invented flag"}]}
    s = rr.revise(1, "Drop the invented flag and fix the anchor.")
    assert s["blocked_by_checks"] == [] and rr.unit(1)["version"] == 2
    assert "Drop the invented flag" in next(u for t, u in fake.calls if t == "reading_revise_u1_v2")

    def boom(*_):
        raise LLMError("reading_compare_u1 failed after 4 attempts: timeout")
    rr2 = RR.ReadingReview.create("rev2", "ros2_essentials", [{"reading": setup["reading"], "deck": setup["deck"]}])
    rr2.set_llm(FakeLLM({"reading_compare_u1": boom}))
    with pytest.raises(LLMError):
        rr2.compare()
    assert not (rr2.dir / "proposal").exists() and not (rr2.dir / "findings").exists()
    assert [e for e in rr2.prov.entries() if e["action"] == "failed"]


def test_guard_protects_reviews_originals_and_final_decks(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("claude_guard", ROOT / "tools" / "claude_guard.py")
    g = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(g)
    monkeypatch.setattr(g, "ROOT", tmp_path)

    def dec(tool, **ti):
        out = g.pre({"tool_name": tool, "tool_input": ti})
        return out["hookSpecificOutput"]["permissionDecision"] if out else "allow"
    r = tmp_path.as_posix()
    assert dec("Write", file_path=f"{r}/runs/_reading_reviews/m4/updated/Unit_1_X.md") == "deny"
    assert dec("Edit", file_path=f"{r}/benchmarks/ros2_essentials/module4/Unit_2_SLAM_Toolbox.md") == "deny"
    assert dec("Bash", command="cp x.pptx deliverables/module4/Module4_Unit1.pptx") == "deny"
    assert dec("Bash", command="python -m ppt_agent approve-reading-changes m4 --by me --all") == "deny"
    assert dec("Bash", command="python -m ppt_agent review-readings m4 --profile p --decks a.pptx") == "allow"
    assert dec("Write", file_path=f"{r}/deliverables/module4_readings/notes.md") == "allow"


def test_guard_distinguishes_no_op_changes_tests_and_corrections(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("claude_guard", ROOT / "tools" / "claude_guard.py")
    g = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(g)
    monkeypatch.setattr(g, "ROOT", tmp_path)
    monkeypatch.setattr(g, "CHANGELOG", tmp_path / "runs" / "_changelog" / "orchestrator_changes.jsonl")
    monkeypatch.delenv("CLAUDE_GUARD_TEST", raising=False)
    (tmp_path / "prompts").mkdir()
    f = tmp_path / "prompts" / "plan.md"
    f.write_text("v1", encoding="utf-8")
    ev = {"tool_name": "Edit", "tool_input": {"file_path": f"{tmp_path.as_posix()}/prompts/plan.md"}}
    g.post(ev)                                   # first time seen
    out = g.post(ev)                             # same content again: a no-op
    f.write_text("v2", encoding="utf-8")
    g.post(ev)                                   # real change
    log = [json.loads(x) for x in g.CHANGELOG.read_text(encoding="utf-8").splitlines()]
    assert [e["change_kind"] for e in log] == ["first_observation", "no_content_change", "modified"]
    assert all(e["source"] == "hook" for e in log) and "no content change" in out["hookSpecificOutput"]["additionalContext"]
    monkeypatch.setenv("CLAUDE_GUARD_TEST", "1")  # test runs never write the real changelog
    g.post(ev)
    assert len(g.CHANGELOG.read_text(encoding="utf-8").splitlines()) == 3
    assert json.loads(g.CHANGELOG.with_name("guard_test_events.jsonl").read_text(encoding="utf-8"))["source"] == "test"
    monkeypatch.delenv("CLAUDE_GUARD_TEST")
    if len({e["at"] for e in log}) < 3:                       # same-second events are ambiguous: refused
        assert g.correct(["--at", log[1]["at"], "--file", "prompts/plan.md", "--reason", "x"]) == 2
        for i, e in enumerate(log):                           # give the test's own entries distinct times
            e["at"] = f"2026-01-01T00:00:0{i}"
        g.CHANGELOG.write_text("".join(json.dumps(e) + "\n" for e in log), encoding="utf-8")
    assert g.correct(["--at", log[1]["at"], "--file", "prompts/plan.md", "--reason", "test event"]) == 0
    c = json.loads(g.CHANGELOG.read_text(encoding="utf-8").splitlines()[-1])
    assert c["event"] == "correction" and c["corrects"]["file"] == "prompts/plan.md"
    assert c["verification"]["hash_unchanged_by_that_event"] is True and len(g.CHANGELOG.read_text(encoding="utf-8").splitlines()) == 4
    assert g.correct(["--at", "1999-01-01T00:00:00", "--file", "prompts/plan.md", "--reason", "x"]) == 2


def test_instructed_approval_cannot_resolve_sme_findings(setup, monkeypatch):
    rr, _ = _compared(setup)
    monkeypatch.setenv("PPT_AGENT_ACTOR", "orchestrator")
    instr = "Update the Module 4 readings with the approvable changes (test instruction)"
    with pytest.raises(RR.ReadingReviewError, match="subject-matter"):
        rr.approve("mmk", approve_ids=["U1-F01"], sme_resolved=["U1-F01"], instruction=instr)
    appr = rr.approve("mmk", approve_ids=["U1-F01"], instruction=instr)
    assert appr["approved"] == ["U1-F01"] and appr["user_instruction"] == instr



def test_export_name_follows_the_final_deck():
    assert RR.export_name({"deck_name": "Module4_Unit1_Understanding_SLAM.pptx", "reading_name": "Unit_1_Understanding_the_SLAM_Problem.md"}) == "Unit_1_Understanding_SLAM.md"
    assert RR.export_name({"deck_name": "deck.pptx", "reading_name": "Unit_1_X.md"}) == "Unit_1_X.md"
