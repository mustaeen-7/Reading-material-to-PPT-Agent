"""Validate all four generated-image categories on representative slides from the course materials.

Each case = a brief derived from cited source blocks + a real slide layout. Images go through the
production prompt builder, image QA (deterministic + vision) and capped regeneration; costs are
recorded under run_id 'img_category_test'. Outputs: runs/img_category_test/
usage: python tools/image_category_test.py
"""
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from ppt_agent.config import load_profile, load_settings, load_theme  # noqa: E402
from ppt_agent.contact_sheet import build_contact_sheet  # noqa: E402
from ppt_agent.cost_db import CostDB, CostRecorder, write_cost_report  # noqa: E402
from ppt_agent.image_director import ImageBrief  # noqa: E402
from ppt_agent.llm import LLM  # noqa: E402
from ppt_agent.ppt_renderer import render_pptx  # noqa: E402
from ppt_agent.quality_checker import check_deck  # noqa: E402
from ppt_agent.slide_renderer import render_and_measure  # noqa: E402
from ppt_agent.visual_generator import _best, _produce  # noqa: E402

OUT = ROOT / "runs" / "img_category_test"
RUN_ID = "img_category_test"
IOT_RUN = ROOT / "runs" / "iot_m2_v1"

CASES = [
    {   # reuses the image that already passed QA in the trial deck (no new generation)
        "id": "character", "frozen": True,
        "category": "character", "profile": "applied_iot", "source": "Applied IoT M2 B0003-B0007 (plan slide 2)",
        "reuse": "iot_m2_v1:2",
        "slide": {"layout": "scenario", "label": "From Code to Interaction", "title": "Can a Button Decide?"},
    },
    {
        "id": "hardware_wiring", "frozen": True,   # documented failure -> led to the no-wiring policy
        "category": "hardware", "profile": "applied_iot", "source": "Applied IoT M2 B0088-B0094 (traffic light)",
        "brief": dict(slide=101, decision="illustration", category="hardware", rationale="Learners must recognise the "
                      "three separate LED circuits on the breadboard.", priority=5,
                      main_subject="an ESP32-S3 development board on a half-size breadboard with three 5 mm LEDs "
                                   "(red, yellow, green), each with its own series resistor",
                      scene="three LED circuits laid out neatly side by side on the breadboard like a traffic light; "
                            "the red LED is lit, the yellow and green LEDs are dark",
                      technical_details=["three separate LED circuits, each LED with its own resistor",
                                         "LED legs and resistor legs are inserted into breadboard holes",
                                         "short jumper wires run from the board's header pins to each LED row",
                                         "the ESP32-S3 board is seated across the breadboard centre gap",
                                         "only the red LED is lit"],
                      must_be_fully_visible=["the whole breadboard", "the whole ESP32-S3 board including its USB-C connector",
                                             "all three LEDs and their resistors", "every jumper wire end"],
                      character_id=None, framing="object_full", camera="slightly elevated three-quarter view"),
        "slide": {"layout": "explanation", "label": "Digital Output", "title": "A Traffic Light Is Three LED Circuits",
                  "content": {"points": [
                      {"lead": "Three circuits", "text": "Red, yellow and green LEDs, each with its **own resistor** and GPIO pin."},
                      {"lead": "Three pins", "text": "This example uses **GPIO 19, 21 and 45**."},
                      {"lead": "Sequencing", "text": "The order and timing are decisions your **program** makes."}],
                      "visual": {"kind": "illustration", "illustration_prompt": "", "source_image_block": None, "alt": ""},
                      "insight": {"icon": "idea", "text": "Each LED lights for the same reason as the first: **HIGH** drives current through its resistor."},
                      "speaker_notes": ""}},
    },
    {
        "id": "robotics", "frozen": True,
        "category": "robotics", "profile": "ros2_essentials", "source": "ROS2 Basic Concepts B0004-B0008 (heartbeat mission)",
        "brief": dict(slide=102, decision="illustration", category="robotics", rationale="A concrete rover makes the "
                      "heartbeat mission tangible before any code is shown.", priority=5,
                      main_subject="a small four-wheeled Mars-rover-style research robot with a sensor mast, camera head "
                                   "and a short antenna",
                      scene="the rover stands still, ready for its system check, with a single small status light on its "
                            "mast glowing softly as if pulsing to signal that it is alive",
                      technical_details=["four wheels on a rocker-style suspension, all touching the implied ground",
                                         "a vertical mast with a camera head", "a short antenna on the body",
                                         "one small status light glowing on the mast"],
                      must_be_fully_visible=["all four wheels", "the whole mast and camera head", "the antenna"],
                      character_id=None, framing="object_full", camera="slightly elevated three-quarter front view"),
        "slide": {"layout": "scenario", "label": "First ROS 2 Program", "title": "Mission: Is the Rover Alive?",
                  "content": {"scenario": "One of the first programs in any control mission is a **heartbeat**: a simple "
                              "system check that the rover is transmitting and operational.",
                              "question": "How can a program regularly report that the rover is alive?",
                              "visual": {"kind": "illustration", "illustration_prompt": "", "source_image_block": None, "alt": ""},
                              "speaker_notes": ""}},
    },
    {
        "id": "concept", "frozen": True,
        "category": "concept", "profile": "applied_iot", "source": "Applied IoT M2 B0015-B0016 (physical states)",
        "brief": dict(slide=103, decision="illustration", category="concept", rationale="Seeing everyday objects in "
                      "both of their states makes 'two states' concrete before voltages are introduced.", priority=4,
                      main_subject="everyday objects that each have exactly two states",
                      scene="three neat pairs arranged in a row: a small door shown closed and open, a wall light switch "
                            "shown down and up, and a push button shown released and pressed",
                      technical_details=["each object appears exactly twice, once in each state",
                                         "the two states of each pair are visually unambiguous"],
                      must_be_fully_visible=["all six objects"],
                      character_id=None, framing="object_full", camera="straight-on, slightly elevated"),
        "slide": {"layout": "concept", "label": "The Digital World", "title": "Things With Two States",
                  "content": {"term": "Physical state",
                              "definition": "A real condition with **two possibilities**, such as open or closed. A chip "
                                            "cannot see it - it can only measure an **electrical signal**.",
                              "analogy": "Like answering a yes-or-no question: is the door open?",
                              "key_facts": [], "insight": None,
                              "visual": {"kind": "illustration", "illustration_prompt": "", "source_image_block": None, "alt": ""},
                              "speaker_notes": ""}},
    },
]


CASES.append({
    "id": "hardware_component",
    "category": "hardware", "profile": "applied_iot",
    "source": "Applied IoT M1 Programming_ESP32S3_RM, 'Chip, Module and Development Board'",
    "brief": dict(slide=104, decision="illustration", category="hardware", rationale="Learners must recognise the parts "
                  "of the development board they will use all course.", priority=5,
                  main_subject="a single ESP32-S3 development board (DevKitC-1 style), unwired",
                  scene="the board rests flat on an implied white surface, angled so its components are easy to recognise",
                  technical_details=["a module with a rectangular metal shield and a PCB antenna area at one end",
                                     "two long rows of header pins along both long edges",
                                     "two USB-C connectors at the end opposite the antenna",
                                     "two small push buttons (reset and boot) near the USB connectors",
                                     "a small voltage-regulator chip and a tiny indicator LED on the board",
                                     "no wires, no breadboard, no legible markings"],
                  must_be_fully_visible=["the whole board", "both header rows", "both USB-C connectors", "the antenna end"],
                  character_id=None, framing="object_full", camera="slightly elevated three-quarter view"),
    "slide": {"layout": "explanation", "label": "ESP32-S3", "title": "Meet Your Development Board",
              "content": {"points": [
                  {"lead": "Module", "text": "The **ESP32-S3** chip, flash memory and antenna under one metal shield."},
                  {"lead": "USB + power", "text": "USB connects to your computer; a regulator turns 5 V into the **3.3 V** the chip needs."},
                  {"lead": "Pin headers", "text": "Rows of pins that bring the chip's connections out for **jumper wires**."}],
                  "visual": {"kind": "illustration", "illustration_prompt": "", "source_image_block": None, "alt": ""},
                  "insight": {"icon": "idea", "text": "The board adds everything you need to **use** the chip: USB, power, buttons and pins."},
                  "speaker_notes": ""}},
})


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    settings = load_settings()
    db = CostDB(ROOT / "runs" / "costs.sqlite")
    db.upsert_run(RUN_ID, presentation_name="Image category validation (4 slides)", profile="applied_iot+ros2_essentials",
                  text_model=settings.model, image_model=settings.image_model, n_slides=len(CASES))
    llm = LLM(settings, recorder=CostRecorder(RUN_ID, db))
    char = json.loads((IOT_RUN / "05_visuals" / "illustrations.json").read_text(encoding="utf-8"))["images"]["2"]
    anchor = char["path"]
    prev = {}
    if (OUT / "results.json").exists():
        old = json.loads((OUT / "results.json").read_text(encoding="utf-8"))
        for r, c in zip(old, CASES):
            r.setdefault("id", c["id"])
        prev = {r["id"]: r for r in old}
    results = []
    for case in CASES:
        if case.get("frozen") and case["id"] in prev:
            results.append(prev[case["id"]])
            continue
        if case.get("reuse"):
            best = next(a for a in char["attempts"] if a["path"] == char["path"])
            results.append({**case, "attempts": char["attempts"], "best": best})
            continue
        brief = ImageBrief(**case["brief"])
        prof = load_profile(case["profile"])
        style_ref = anchor if case["profile"] == "applied_iot" else None
        out = _produce(brief, prof, settings, llm, OUT / "images", style_ref)
        results.append({**case, "attempts": out["attempts"], "best": _best(out["attempts"])})
    (OUT / "results.json").write_text(json.dumps(results, indent=1, default=str), encoding="utf-8")

    # ---- render each image in a real slide layout and run slide QA
    iot_c = json.loads((IOT_RUN / "04_content" / "slide_02.json").read_text(encoding="utf-8"))
    slides = []
    for i, r in enumerate(results, 1):
        content = r["slide"].get("content") or iot_c
        im = Image.open(r["best"]["path"])
        slides.append({"number": i, "layout": r["slide"]["layout"], "title": r["slide"]["title"], "label": r["slide"]["label"],
                       "content": content, "visual": {"path": r["best"]["path"], "dims": [im.width, im.height], "alt": r["category"]},
                       "notes": f"Category test: {r['category']} - source {r['source']}", "plan_slide": None})
    spec = {"theme": load_theme("nxtwave"), "meta": {"title": "Image category test"}, "slides": slides}
    deck = OUT / "category_test.pptx"
    manifest = render_pptx(spec, deck)
    meas = render_and_measure(deck, OUT / "png", width=1600)
    qa = check_deck(spec, manifest, meas, {}, None, load_theme("nxtwave"), settings)
    (OUT / "slide_qa.json").write_text(json.dumps(qa, indent=1), encoding="utf-8")
    build_contact_sheet([s["image"] for s in meas["slides"]], OUT / "contact_sheet.png", cols=2, thumb_w=800,
                        labels=[f"{r['id'].upper()}: {r['slide']['title']}" for r in results],
                        status=[qa["slide_status"][n] for n in range(1, len(results) + 1)], title="Image category validation")
    # ---- attempts sheet
    font = ImageFont.truetype("segoeuib.ttf", 22)
    small = ImageFont.truetype("segoeui.ttf", 17)
    rows = []
    for r in results:
        tiles = []
        for a in r["attempts"]:
            im = Image.open(a["path"]).convert("RGB").resize((560, 373))
            t = Image.new("RGB", (560, 373 + 74), "white")
            t.paste(im, (0, 74))
            d = ImageDraw.Draw(t)
            col = (21, 128, 61) if a["verdict"] == "pass" else (180, 83, 9)
            d.text((6, 4), f"{r['id'].upper()} attempt {a['attempt']}: {a['verdict'].upper()}", fill=col, font=font)
            score = (a.get("vision") or {}).get("quality_score")
            d.text((6, 36), (("; ".join(a["problems"]) or "no problems") + (f"  | score {score}/5" if score else ""))[:80],
                   fill=(71, 85, 105), font=small)
            tiles.append(t)
        rows.append(tiles)
    W = max(len(r) for r in rows) * 580 + 20
    sheet = Image.new("RGB", (W, len(rows) * 467 + 20), (236, 240, 245))
    for y, r in enumerate(rows):
        for x, t in enumerate(r):
            sheet.paste(t, (20 + x * 580, 20 + y * 467))
    sheet.save(OUT / "attempts.png")
    rep = write_cost_report(db, RUN_ID, OUT / "report")
    for r in results:
        print(f"{r['id']:<20} attempts={len(r['attempts'])} final={r['best']['verdict']} problems={r['best']['problems']}")
    print("slide QA:", "PASS" if qa["passed"] else "FAIL", qa["errors"], "errors", qa["warnings"], "warnings")
    print("cost:", rep["summary"]["total_cost_usd"], rep["summary"]["cost_label"])


if __name__ == "__main__":
    main()
