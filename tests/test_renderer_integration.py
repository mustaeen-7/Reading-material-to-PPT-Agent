"""Integration: Node renderer + PowerPoint measurement + QA (skipped where unavailable)."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from pptx import Presentation

from ppt_agent.config import ROOT, load_settings, load_theme
from ppt_agent.ppt_renderer import node_available, render_pptx
from ppt_agent.quality_checker import check_deck
from ppt_agent.slide_renderer import powerpoint_available, render_and_measure

pytestmark = pytest.mark.skipif(not node_available(), reason="node/pptxgenjs not available")


def _spec(slides):
    for i, s in enumerate(slides, 1):
        s["number"] = i
        s.setdefault("label", "Test")
        s.setdefault("plan_slide", None)
    return {"theme": load_theme("nxtwave"), "meta": {"title": "t"}, "slides": slides}


def test_render_produces_editable_pptx(tmp_path):
    spec = _spec([
        {"layout": "process", "title": "Flow", "content": {"steps": [
            {"label": "A", "detail": "first", "tone": "blue"}, {"label": "B", "detail": "second", "tone": "green"},
            {"label": "C", "detail": "third", "tone": "red"}], "loop_back": True, "insight": None}},
        {"layout": "code", "title": "Code", "content": {"annotations": [{"line": 1, "note": "hi"}], "insight": None},
         "code": {"text": "void setup() {\n  pinMode(4, OUTPUT);\n}", "language": "cpp", "first_line": 1}},
    ])
    out = tmp_path / "t.pptx"
    manifest = render_pptx(spec, out)
    assert len(manifest["slides"]) == 2
    prs = Presentation(str(out))
    assert abs(prs.slide_width / 914400 - 10) < 0.01 and abs(prs.slide_height / 914400 - 5.625) < 0.01
    texts = [sh.text_frame.text for sh in prs.slides[1].shapes if sh.has_text_frame]
    assert any("pinMode(4, OUTPUT);" in t for t in texts), "code must be native editable text"
    names = [sh.name for sh in prs.slides[0].shapes]
    assert any(n.startswith("panel:step0") for n in names)
    pics = [sh for s in prs.slides for sh in s.shapes if sh.shape_type == 13 and sh.name.startswith("image:")]
    assert not pics, "no flattened content images on these slides"


@pytest.mark.skipif(not powerpoint_available(), reason="PowerPoint not available")
def test_qa_catches_overflow_on_real_render(tmp_path):
    long = " ".join(["overflowing"] * 400)
    spec = _spec([{"layout": "concept", "title": "Too much", "content": {
        "term": "Term", "definition": long, "analogy": long, "key_facts": [], "insight": None,
        "visual": {"kind": "none", "illustration_prompt": None, "source_image_block": None, "alt": ""}}}])
    out = tmp_path / "bad.pptx"
    manifest = render_pptx(spec, out)
    meas = render_and_measure(out, tmp_path / "png", width=800)
    r = check_deck(spec, manifest, meas, {}, None, load_theme("nxtwave"), load_settings())
    assert not r["passed"]
    assert "text_overflow" in [i["code"] for i in r["issues"]]


@pytest.mark.skipif(not powerpoint_available(), reason="PowerPoint not available")
def test_fixture_deck_passes_qa(tmp_path):
    subprocess.run([sys.executable, str(ROOT / "tools" / "render_fixture.py"), str(tmp_path)], check=True,
                   capture_output=True)
    spec = json.loads((tmp_path / "fixture.spec.json").read_text(encoding="utf-8"))
    man = json.loads((tmp_path / "fixture.manifest.json").read_text(encoding="utf-8"))
    meas = json.loads((tmp_path / "measure.json").read_text(encoding="utf-8"))
    r = check_deck(spec, man, meas, {}, None, load_theme("nxtwave"), load_settings())
    assert r["passed"], [i for i in r["issues"] if i["severity"] == "error"]
    assert (tmp_path / "contact_sheet.png").exists()


@pytest.mark.skipif(not powerpoint_available(), reason="PowerPoint not available")
def test_measurement_captures_fonts_sizes_and_wrap(tmp_path):
    """Regression: font/size/wrap capture must not silently fail (it once raised AttributeError for every shape)."""
    spec = _spec([{"layout": "code", "title": "Code", "content": {"annotations": [], "insight": None},
                   "code": {"text": "void setup() {\n  pinMode(4, OUTPUT);\n}", "language": "cpp", "first_line": 1}}])
    out = tmp_path / "m.pptx"
    render_pptx(spec, out)
    meas = render_and_measure(out, tmp_path / "png", width=640)
    text_shapes = [s for s in meas["slides"][0]["shapes"] if s.get("has_text")]
    assert text_shapes and not any("measure_error" in s for s in text_shapes)
    code = next(s for s in text_shapes if s["name"].startswith("code:") and s["name"].endswith(":text"))
    assert code["fonts"] == ["Consolas"] and code["sizes"] and code["word_wrap"] is False and code["lines"] == 3
    title = next(s for s in text_shapes if s["name"].startswith("title:"))
    assert "Montserrat" in title["fonts"] and max(title["sizes"]) >= 19
