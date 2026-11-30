"""Click-by-click builds for process flows (no PowerPoint needed)."""
from pptx import Presentation
from pptx.oxml.ns import qn
from pptx.util import Inches

from ppt_agent.builds import _click_groups, add_step_builds


def test_click_order():
    names = ["title:frame:title", "panel:step0:card", "text:step0:text", "connector:arrow0:arrow", "panel:step1:card",
             "connector:arrow1:arrow", "text:step2:text", "connector:loop:1", "text:callout:text"]
    assert _click_groups(names) == [["connector:arrow0:arrow", "panel:step1:card"],
                                    ["connector:arrow1:arrow", "text:step2:text"],
                                    ["connector:loop:1"], ["text:callout:text"]]


def test_builds_written_only_for_process_slides(tmp_path):
    prs = Presentation()
    for _ in range(2):
        s = prs.slides.add_slide(prs.slide_layouts[6])
        for i, nm in enumerate(["panel:step0:card", "connector:arrow0:arrow", "text:step1:text"]):
            sh = s.shapes.add_textbox(Inches(i), Inches(1), Inches(1), Inches(1))
            sh.name = nm
            sh.text_frame.text = "x"
    f = tmp_path / "d.pptx"
    prs.save(f)
    assert add_step_builds(f, ["process", "concept"]) == [1]
    out = Presentation(f)
    assert out.slides[0]._element.find(qn("p:timing")) is not None
    assert out.slides[1]._element.find(qn("p:timing")) is None
    assert add_step_builds(f, ["process", "concept"]) == [1]          # idempotent: replaces, never duplicates
    assert len(Presentation(f).slides[0]._element.findall(qn("p:timing"))) == 1
