from ppt_agent.input_parser.markdown_parser import parse_markdown_text
from ppt_agent.document import Document
from ppt_agent.schemas import CodeContent, CodeRef, ConceptContent, PlannedSlide, PlannedVisual, TerminalContent, TerminalLine, Visual
from ppt_agent.technical_validator import cpp_issues, python_issues, resolve_code, validate_slide

MD = """# L

The pin reads HIGH above about 2.5 V. The pull-up is about 45 kΩ. Use GPIO 4 for the LED.

```cpp
#define LED_PIN 4

void setup() {
  pinMode(LED_PIN, OUTPUT);
}
```

```bash
ros2 run demo talker
```
"""


def doc():
    title, blocks = parse_markdown_text(MD)
    return Document(title=title, source_path="x.md", source_format="markdown", blocks=blocks)


def plan_slide(layout, refs, code_ids=()):
    return PlannedSlide(number=1, title="t", section="s", layout=layout, stage="concept", purpose="p",
                        learning_objectives=[], concepts=[], key_points=[], explanation="", speaker_notes="",
                        visual=PlannedVisual(kind="none", description="", source_image_block=None),
                        code_block_ids=list(code_ids), source_refs=list(refs), supplementary=None, transition="")


NOVIS = Visual(kind="none", illustration_prompt=None, source_image_block=None, alt="")


def concept(definition):
    return ConceptContent(title="t", term="Term", definition=definition, analogy="like a switch", key_facts=[],
                          visual=NOVIS, insight=None, speaker_notes="")


def codes(fs):
    return [f["code"] for f in fs]


def test_grounded_values_pass():
    d = doc()
    fs = validate_slide(concept("HIGH above **2.5 V**; pull-up about 45 kΩ on GPIO 4; `pinMode(LED_PIN, OUTPUT)`"),
                        plan_slide("concept", ["B0002"]), d)
    assert not [f for f in fs if f["severity"] != "info"], fs


def test_invented_value_gpio_and_identifier_flagged():
    d = doc()
    fs = validate_slide(concept("HIGH above 3.0 V on GPIO 13 using `analogRead(A0)`"), plan_slide("concept", ["B0002"]), d)
    c = codes(fs)
    assert c.count("unverified_value") == 2
    assert "unverified_identifier" in c


def test_terminal_lines_checked():
    d = doc()
    good = TerminalContent(title="t", window_title="Terminal", lines=[TerminalLine(kind="command", text="ros2 run demo talker")],
                           notes=[], insight=None, speaker_notes="")
    bad = TerminalContent(title="t", window_title="Terminal", lines=[TerminalLine(kind="command", text="ros2 launch demo x.py")],
                          notes=[], insight=None, speaker_notes="")
    s = plan_slide("terminal", ["B0004"])
    assert "unverified_terminal_line" not in codes(validate_slide(good, s, d))
    assert "unverified_terminal_line" in codes(validate_slide(bad, s, d))


def test_code_reference_resolution_and_range():
    d = doc()
    cid = d.by_type("code")[0].id
    c = CodeContent(title="t", code=CodeRef(block_id=cid, line_start=3, line_end=5, custom_code=None, language="cpp"),
                    annotations=[], insight=None, speaker_notes="")
    code, fs = resolve_code(c, d, plan_slide("code", [cid], [cid]))
    assert code["text"].startswith("void setup()") and code["first_line"] == 3 and not fs


def test_custom_code_is_flagged_supplementary_and_syntax_checked():
    d = doc()
    c = CodeContent(title="t", code=CodeRef(block_id=None, line_start=None, line_end=None,
                                            custom_code="digitalWrite(5, HIGH)", language="cpp"),
                    annotations=[], insight=None, speaker_notes="")
    code, fs = resolve_code(c, d, plan_slide("code", ["B0002"]))
    assert code["supplementary"] is True
    assert {"supplementary_code", "syntax"} <= set(codes(fs))


def test_syntax_helpers():
    assert cpp_issues("void setup() {\n  pinMode(4, OUTPUT);\n}") == []
    assert cpp_issues("void loop() {\n  if (x) {\n    digitalWrite(4, HIGH)\n  }\n}")
    assert cpp_issues("void f() {\n  int a = (1;\n}")
    assert python_issues("def f():\n    return 1") == []
    assert python_issues("def f(:\n  pass")
