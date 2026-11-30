"""Deck-number cross-references, instructor note addenda and argument-boundary command wrapping."""
import json
import subprocess
from pathlib import Path

import pytest

from ppt_agent.ppt_renderer import node_available
from ppt_agent.render_spec import deck_slide_refs

RENDERER = Path(__file__).resolve().parent.parent / "renderer" / "src" / "components.js"


@pytest.mark.parametrize("text,expected", [
    ("keep slide 12’s settings visible", "keep slide 14’s settings visible"),
    ("Slides 5–7: command path", "Slides 7–9: command path"),
    ("See slides 9, 11, 15 and 19", "See slides 11, 13, 17 and 21"),
    ("plan slide 4, deck slide 6", "plan slide 4, deck slide 6"),       # explicit numbering is left alone
    ("slide 99 is out of range", "slide 99 is out of range"),
    ("no reference here", "no reference here"),
])
def test_plan_references_become_deck_numbers(text, expected):
    assert deck_slide_refs(text, 22, 2) == expected


def test_nested_content_is_rewritten():
    c = {"steps": [{"text": "Use the header check on slide 16."}], "title": "Slide 3 recap"}
    assert deck_slide_refs(c, 22, 2) == {"steps": [{"text": "Use the header check on slide 18."}], "title": "Slide 5 recap"}


def test_timing_guide_includes_addenda_and_deck_refs():
    from ppt_agent.schemas import SlidePlan
    from ppt_agent.session import timing_guide_md
    plan_file = next(Path(__file__).resolve().parent.parent.glob("runs/ros2_m4_u5/03_plan/slide_plan.json"), None)
    if plan_file is None:
        pytest.skip("Module 4 run not present")
    plan = SlidePlan.model_validate_json(plan_file.read_text(encoding="utf-8"))
    md = timing_guide_md(plan, {"title": "t", "target_minutes": 60}, None, {5: "Observed: active [3]."})
    assert "**Validation note:** Observed: active [3]." in md


@pytest.mark.skipif(not node_available(), reason="node missing")
def test_long_commands_split_at_argument_boundaries():
    js = ("const src=require('fs').readFileSync(process.argv[1],'utf8');"
          "eval(src.slice(src.indexOf('function splitCommand'), src.indexOf('function terminal(')));"
          "console.log(JSON.stringify([splitCommand(process.argv[2], 60, 2), splitCommand(process.argv[3], 50, 2)]));")
    cmd = ("ros2 launch slam_toolbox online_async_launch.py "
           "slam_params_file:=$HOME/slam_config/slam_params.yaml use_sim_time:=true")
    commented = "source ~/robot_ws/amr_ws/install/setup.bash        # your workspace's install folder"
    out = subprocess.run(["node", "-e", js, str(RENDERER), cmd, commented], capture_output=True, text=True, check=True)
    long_rows, comment_rows = json.loads(out.stdout)
    texts = [r["text"] for r in long_rows]
    assert texts[0].endswith(" \\") and texts[-1].strip() == "use_sim_time:=true"
    assert any(t.strip() == "slam_params_file:=$HOME/slam_config/slam_params.yaml \\" for t in texts)   # never split mid-path
    joined = " ".join(t.rstrip(" \\").strip() for t in texts)
    assert joined == cmd                                                                                   # same command
    assert comment_rows[0] == {"kind": "comment", "text": "# your workspace's install folder", "first": True}
    assert comment_rows[1]["text"] == "source ~/robot_ws/amr_ws/install/setup.bash"
