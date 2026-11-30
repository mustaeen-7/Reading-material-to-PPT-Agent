"""End-to-end pipeline with a fake LLM (no network): parse -> analyse -> plan -> approve -> content
-> render -> PowerPoint QA -> report -> export. Verifies plumbing, grounding and the approval gate."""
import json
import os
from pathlib import Path

import pytest

from ppt_agent import pipeline as P
from ppt_agent.llm import FakeLLM
from ppt_agent.ppt_renderer import node_available
from ppt_agent.schemas import CONTENT_MODELS
from ppt_agent.slide_renderer import powerpoint_available

ROOT = Path(__file__).resolve().parent.parent
IOT = ROOT / "benchmarks" / "applied_iot" / "input_reading_material.docx"
FIX = json.loads((ROOT / "tests" / "fixtures" / "sample_slides.json").read_text(encoding="utf-8"))
FIX_BY_LAYOUT = {s["layout"]: s for s in FIX}

pytestmark = pytest.mark.skipif(not (IOT.exists() and node_available()), reason="benchmark or node missing")


def make_fake(doc):
    code_ids = [b.id for b in doc.by_type("code")]
    blink = next(b.id for b in doc.by_type("code") if "delay(250)" in b.text)
    setup = next(b.id for b in doc.by_type("code") if b.text.startswith("void setup() {\n  pinMode(4, OUTPUT);"))
    img = next(b.id for b in doc.by_type("image") if "GPIO 7" in (b.alt or ""))
    h = [b.id for b in doc.headings()]

    def analysis(*_):
        return {"title": doc.title, "short_title": "Digital Signals", "summary": "Digital I/O on the ESP32-S3.",
                "environment": "ESP32-S3, Wokwi, Arduino C/C++",
                "learning_objectives": [{"id": "LO1", "text": "Explain HIGH and LOW", "explicit": True, "source_refs": ["B0009"]},
                                        {"id": "LO2", "text": "Control an LED", "explicit": True, "source_refs": ["B0009"]}],
                "prerequisites": [], "sections": [{"title": "Digital World", "source_refs": [h[2]], "concept_ids": ["C1"]}],
                "concepts": [{"id": "C1", "name": "Digital signal", "importance": "major", "definition": "two levels",
                              "why_it_matters": "x", "depends_on": [], "jargon": [], "source_refs": ["B0027"]},
                             {"id": "C2", "name": "GPIO output", "importance": "major", "definition": "drive pin",
                              "why_it_matters": "x", "depends_on": ["C1"], "jargon": [], "source_refs": ["B0060"]}],
                "examples": [], "activities": [{"id": "A1", "title": "Build", "kind": "build", "summary": "x", "source_refs": ["B0146"]}],
                "visual_references": [], "repeated_content": [], "conflicts": [], "gaps": [{"description": "none", "source_refs": ["BXXXX"]}]}

    layouts = ["objectives", "scenario", "section", "concept", "explanation", "comparison", "table", "process",
               "code", "predict", "activity", "terminal", "architecture", "verification", "troubleshooting",
               "knowledge_check", "recap"]

    def plan(*_):
        slides = []
        for i, lay in enumerate(layouts, 1):
            f = FIX_BY_LAYOUT[lay]
            slides.append({"number": i, "title": f["title"], "section": f.get("label") or "Digital World", "layout": lay,
                           "stage": "concept", "purpose": "p", "learning_objectives": ["LO1"] if i < 9 else ["LO2"],
                           "concepts": ["C1"] if i < 9 else ["C2"], "key_points": ["k"], "explanation": "e",
                           "visual": {"kind": "source_image" if lay == "activity" else "none", "description": "d",
                                      "source_image_block": img if lay == "activity" else None},
                           "code_block_ids": [blink] if lay == "code" else [setup] if lay == "predict" else [],
                           "speaker_notes": "n", "source_refs": ["B0027", "BNOPE"], "supplementary": None,
                           "transition": "t"})
        return {"deck_title": doc.title, "module_title": "Digital Signals", "planning_rationale": "r",
                "coverage_notes": "c", "slides": slides}

    def content(system, user, schema):
        lay = next(k for k, v in CONTENT_MODELS.items() if v is schema)
        c = dict(FIX_BY_LAYOUT[lay]["content"])
        c.setdefault("title", FIX_BY_LAYOUT[lay]["title"])
        c.setdefault("speaker_notes", "notes")
        if lay == "code":
            c["code"] = {**c["code"], "block_id": blink}
        if lay == "predict":
            c["code"] = {**c["code"], "block_id": setup}
        if lay == "activity":
            c["visual"] = {**c["visual"], "source_image_block": img}
        return schema.model_validate(c)

    responders = {"analyze": analysis, "plan": plan}
    for lay in layouts:
        for i in range(1, 30):
            responders[f"content_s{i:02d}_{lay}"] = content
    return FakeLLM(responders)


def test_full_pipeline_with_fake_llm(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "RUNS_DIR", tmp_path)
    run = P.Run.create(str(IOT), "applied_iot", run_id="fake")
    doc = run.parse()
    run.set_llm(make_fake(doc))
    run.settings.raw["images"]["enabled"] = False
    run.analyze()
    plan = run.make_plan()
    assert len(plan.slides) == 17
    assert all("BNOPE" not in s.source_refs for s in plan.slides), "unknown citations are stripped"
    md = run.p("03_plan", "slide_plan.md").read_text(encoding="utf-8")
    assert "Slide plan" in md and "pinMode" in md

    with pytest.raises(P.PipelineError):
        run.generate_content()  # not approved yet
    run.approve(by="test")
    # editing the plan invalidates the approval
    data = json.loads(run.p("03_plan", "slide_plan.json").read_text(encoding="utf-8"))
    data["slides"][0]["title"] = "Edited title"
    run.p("03_plan", "slide_plan.json").write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(P.PipelineError):
        run.require_approval()
    with pytest.raises(P.PipelineError):      # a changed plan is an edit: editor and reason are required
        run.reload_edited_plan()
    run.reload_edited_plan(actor="human", reason="test edit of slide 1 title")
    run.approve(by="test")

    run.generate_content()
    res = run.render_and_qa(max_fix=0, vision=False)
    qa = res["qa"]
    assert Path(res["deck"]).exists()
    report = Path(res["report"]).read_text(encoding="utf-8")
    assert "Requires practical verification" in report and "NOT EXECUTED" in report
    if powerpoint_available():
        assert qa["render_verified"]
        errors = [i for i in qa["issues"] if i["severity"] == "error"]
        assert not errors, errors
        assert Path(res["contact_sheet"]).exists()
    out = run.export()
    assert Path(out[0]).exists()
    # notes carry sources and verification status
    from pptx import Presentation
    prs = Presentation(res["deck"])
    code_slide = prs.slides[2 + 8]  # bookends(2) + plan slide 9 (code)
    notes = code_slide.notes_slide.notes_text_frame.text
    assert "Sources:" in notes and "NOT EXECUTED" in notes
