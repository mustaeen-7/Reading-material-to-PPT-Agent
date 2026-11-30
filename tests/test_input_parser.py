import os

import docx
import pytest

from ppt_agent.input_parser import parse_document
from ppt_agent.input_parser.docx_parser import guess_language, looks_like_code_line, looks_like_markdown
from ppt_agent.input_parser.markdown_parser import parse_markdown_text

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IOT_DOCX = os.path.join(ROOT, "benchmarks", "applied_iot", "input_reading_material.docx")
ROS_DOCX = os.path.join(ROOT, "benchmarks", "ros2_essentials", "input_reading_material.docx")

MD = """# Lesson Title

Intro paragraph with **bold** and `code`.

## Section A

- item one
- item two
  - nested

```cpp
void setup() {
  pinMode(4, OUTPUT);
}
```

| A | B |
|---|---|
| 1 | 2 |

> **Try it: Predict.** Do the thing.
> 1. step one

> **Assumption.** Pins vary.

![Circuit](https://example.com/c.png)

### Sub

Text.
"""


def test_markdown_blocks_and_ids():
    title, blocks = parse_markdown_text(MD)
    assert title == "Lesson Title"
    types = [b.type for b in blocks]
    assert types.count("heading") == 3
    assert [b.id for b in blocks] == [f"B{i:04d}" for i in range(1, len(blocks) + 1)]
    code = next(b for b in blocks if b.type == "code")
    assert code.language == "cpp" and "pinMode(4, OUTPUT);" in code.text
    table = next(b for b in blocks if b.type == "table")
    assert table.rows == [["A", "B"], ["1", "2"]]
    callouts = [b for b in blocks if b.type == "callout"]
    assert [c.callout_kind for c in callouts] == ["try_it", "assumption"]
    assert "1. step one" in callouts[0].text
    img = next(b for b in blocks if b.type == "image")
    assert img.src == "https://example.com/c.png" and img.alt == "Circuit"
    lst = next(b for b in blocks if b.type == "list")
    assert lst.items == ["item one", "item two", "  nested"]
    para = next(b for b in blocks if b.type == "paragraph")
    assert para.text == "Intro paragraph with **bold** and `code`."


def test_section_paths():
    _, blocks = parse_markdown_text(MD)
    sub_text = [b for b in blocks if b.type == "paragraph"][-1]
    assert sub_text.section_path == ["Lesson Title", "Section A", "Sub"]


def test_markdown_in_docx_detection(tmp_path):
    d = docx.Document()
    for line in MD.splitlines():
        d.add_paragraph(line)
    p = tmp_path / "md.docx"
    d.save(p)
    doc = parse_document(str(p))
    assert doc.source_format == "docx"
    assert any("raw Markdown" in w for w in doc.warnings)
    assert doc.by_type("code") and doc.by_type("table")


def test_structured_docx(tmp_path):
    d = docx.Document()
    d.add_heading("Robots 101", level=1)
    d.add_paragraph("A robot senses and acts.")
    d.add_heading("Topics", level=2)
    d.add_paragraph("Publisher", style="List Bullet")
    d.add_paragraph("Subscriber", style="List Bullet")
    code = d.add_paragraph()
    r = code.add_run("ros2 topic list")
    r.font.name = "Consolas"
    t = d.add_table(rows=2, cols=2)
    t.cell(0, 0).text, t.cell(0, 1).text = "Cmd", "Meaning"
    t.cell(1, 0).text, t.cell(1, 1).text = "ros2 run", "Run a node"
    p = tmp_path / "s.docx"
    d.save(p)
    doc = parse_document(str(p))
    assert doc.title == "Robots 101"
    assert [b.type for b in doc.blocks] == ["heading", "paragraph", "heading", "list", "code", "table"]
    assert doc.blocks[3].items == ["Publisher", "Subscriber"]
    assert doc.blocks[4].text == "ros2 topic list"
    assert doc.blocks[5].rows[1] == ["ros2 run", "Run a node"]


@pytest.mark.parametrize("line,expected", [
    ("import rclpy", True),
    ("    rclpy.init(args=args)", True),
    ("cd ~/ros2_ws", True),
    ("ros2 run mars_rover_systems heartbeat_executable", True),
    ("pinMode(LED_PIN, OUTPUT);", True),
    ("We define a method named main, which is standard in Python.", False),
    ("Let's get started!", False),
    ("The ROS2 team currently maintains the following client libraries:", False),
])
def test_code_line_heuristic(line, expected):
    assert looks_like_code_line(line) is expected


def test_guess_language():
    assert guess_language(["cd ~/ws", "colcon build"]) == "bash"
    assert guess_language(["import rclpy", "def main():"]) == "python"
    assert guess_language(["void setup() {", "pinMode(4, OUTPUT);"]) == "cpp"


def test_looks_like_markdown_negative():
    assert not looks_like_markdown(["Plain prose.", "More prose here."])


@pytest.mark.skipif(not os.path.exists(IOT_DOCX), reason="benchmark not present")
def test_benchmark_iot_docx():
    doc = parse_document(IOT_DOCX)
    s = doc.stats()
    assert doc.title.startswith("Digital Signals")
    assert s["heading"] >= 30 and s["code"] >= 20 and s["table"] >= 5 and s["image"] == 3
    kinds = {b.callout_kind for b in doc.by_type("callout")}
    assert {"try_it", "assumption", "teaching_model"} <= kinds
    codes = [b.text for b in doc.by_type("code")]
    assert any("pinMode(BUTTON_PIN, INPUT_PULLUP);" in c for c in codes)


@pytest.mark.skipif(not os.path.exists(ROS_DOCX), reason="benchmark not present")
def test_benchmark_ros_docx():
    doc = parse_document(ROS_DOCX)
    assert doc.title == "ROS 2 Basic Concepts"
    codes = doc.by_type("code")
    hb = [c for c in codes if "Mars rover 1 is alive" in c.text and "import rclpy" in c.text]
    assert hb and hb[0].language == "python"
    assert any(c.language == "bash" and "colcon build" in c.text for c in codes)
