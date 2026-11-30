"""Render the four native diagram types with the SLAM reading's values for visual inspection."""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ppt_agent.config import load_settings, load_theme
from ppt_agent.contact_sheet import build_contact_sheet
from ppt_agent.diagram_engine import compute
from ppt_agent.ppt_renderer import render_pptx
from ppt_agent.quality_checker import check_deck
from ppt_agent.schemas import DiagramContent
from ppt_agent.slide_renderer import render_and_measure

W = lambda c0, r0, c1, r1: {"col0": c0, "row0": r0, "col1": c1, "row1": r1}
CASES = [
    ("One Beam, Three Regions", {"diagram_kind": "occupancy_grid", "grid": {"cols": 12, "rows": 8, "robot_col": 2, "robot_row": 3,
        "heading_deg": 0, "walls": [W(9, 1, 9, 6)], "beam_angles_deg": [-30, -15, 0, 15, 30], "max_range_cells": 10,
        "mode": "single", "emphasis": "beam_regions"}, "notes": ["Cells along a beam become **free**.", "The end cell becomes **occupied**.", "Cells behind the wall stay **unknown**."]}),
    ("What One Scan Adds", {"diagram_kind": "occupancy_grid", "grid": {"cols": 10, "rows": 7, "robot_col": 2, "robot_row": 3,
        "heading_deg": 0, "walls": [W(7, 0, 7, 6)], "beam_angles_deg": [-40, -20, 0, 20, 40], "max_range_cells": 9,
        "mode": "before_after", "emphasis": "none"}, "notes": []}),
    ("Place the Beam Hit", {"diagram_kind": "beam_geometry", "beam": {"distance_m": 2.0, "angle_deg": 30, "robot_x": 1.0,
        "robot_y": 1.0, "heading_deg": 0, "sensor_offset_x": 0.0}, "notes": []}),
    ("Which Frame Is This In?", {"diagram_kind": "frame_chain", "chain": {"links": [
        {"parent": "map", "child": "odom", "provider": "SLAM", "state": "missing"},
        {"parent": "odom", "child": "base_link", "provider": "scout_diff_drive", "state": "dynamic"},
        {"parent": "base_link", "child": "lidar_link", "provider": "robot_state_publisher", "state": "static"}]}, "notes": []}),
    ("One Degree Over Ten Metres", {"diagram_kind": "drift", "drift": {"distance_m": 10, "heading_error_deg": 1,
        "show_loop_closure": True}, "notes": []}),
]
def main(out=ROOT / "runs" / "_diagram_fixture"):
    out.mkdir(parents=True, exist_ok=True)
    slides = []
    for i, (title, c) in enumerate(CASES, 1):
        full = {"title": title, "grid": None, "beam": None, "chain": None, "drift": None, "insight": None, "speaker_notes": "", **c}
        content = DiagramContent.model_validate(full)
        slides.append({"number": i, "layout": "diagram", "title": title, "label": "SLAM", "content": content.model_dump(),
                       "diagram": compute(content), "plan_slide": None})
    spec = {"theme": load_theme("nxtwave"), "meta": {"title": "diagram fixture"}, "slides": slides}
    man = render_pptx(spec, out / "diagrams.pptx")
    meas = render_and_measure(out / "diagrams.pptx", out / "png", width=1600)
    qa = check_deck(spec, man, meas, {}, None, load_theme("nxtwave"), load_settings())
    print("QA", qa["passed"], [(i["slide"], i["code"], i["message"][:90]) for i in qa["issues"] if i["severity"] != "info"])
    build_contact_sheet([s["image"] for s in meas["slides"]], out / "sheet.png", cols=2, thumb_w=800,
                        labels=[s["title"] for s in slides])
    (out / "computed.json").write_text(json.dumps([s["diagram"] for s in slides], indent=1), encoding="utf-8")
if __name__ == "__main__":
    main()
