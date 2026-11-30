"""Pilot of the reference-conditioned visual style: one boy, one girl, one robotics illustration.

Uses the production path (build_prompt + reference images + image QA + capped regeneration) and records
costs under run_id 'style_pilot'. Output: runs/style_pilot/ (images, results.json, comparison.png)
usage: python tools/style_pilot.py [round_label]
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from ppt_agent.config import CONFIG_DIR, load_profile, load_settings  # noqa: E402
from ppt_agent.cost_db import CostDB, CostRecorder, write_cost_report  # noqa: E402
from ppt_agent.image_director import ImageBrief  # noqa: E402
from ppt_agent.llm import LLM  # noqa: E402
from ppt_agent.visual_generator import _best, _produce  # noqa: E402

RUN_ID = "style_pilot"
REFS = CONFIG_DIR / "themes" / "nxtwave" / "style_refs"

CASES = [
    ("boy", dict(slide=901, decision="illustration", category="character", rationale="pilot", priority=5,
                 main_subject="Arjun at his laptop starting a robot simulation",
                 scene="sits at a laptop (screen shows only abstract coloured shapes), turns towards the viewer and "
                       "points excitedly at the screen with one hand, the other hand on the keyboard",
                 technical_details=["the laptop screen shows no readable text"],
                 must_be_fully_visible=["Arjun's whole head and hair", "his glasses", "both hands", "the laptop"],
                 character_id="arjun", framing="medium_shot", camera="eye level, slight three-quarter view")),
    ("girl", dict(slide=902, decision="illustration", category="character", rationale="pilot", priority=5,
                  main_subject="Maya curiously inspecting a small LiDAR sensor",
                  scene="holds a compact cylindrical 2D LiDAR sensor in both hands and looks at it with a curious, "
                        "thoughtful expression; a faint glowing blue scan ring circles the sensor",
                  technical_details=["the LiDAR is a short cylinder with a rotating top window and a cable"],
                  must_be_fully_visible=["Maya's whole head and long wavy hair", "both hands", "the LiDAR sensor"],
                  character_id="maya", framing="medium_shot", camera="eye level, slight three-quarter view")),
    ("robotics", dict(slide=903, decision="illustration", category="robotics", rationale="pilot", priority=5,
                      main_subject="a compact differential-drive research robot like the course's scout robot",
                      scene="the robot stands still with a 2D LiDAR spinning on its top plate, soft blue scan rings "
                            "spreading across the light floor around it",
                      technical_details=["two large drive wheels and a small caster wheel", "a 2D LiDAR on the top plate",
                                         "a small front camera", "stacked plates joined by metal standoffs",
                                         "a compact onboard computer and neat cables"],
                      must_be_fully_visible=["both drive wheels", "the caster wheel", "the LiDAR", "the camera"],
                      character_id=None, framing="object_full", camera="slightly elevated three-quarter front view")),
]


def tile(path, w, title, sub, colour):
    im = Image.open(path).convert("RGB")
    h = int(w * im.height / im.width)
    t = Image.new("RGB", (w, h + 70), "white")
    t.paste(im.resize((w, h), Image.LANCZOS), (0, 70))
    d = ImageDraw.Draw(t)
    d.text((6, 4), title, fill=colour, font=ImageFont.truetype("segoeuib.ttf", 22))
    d.text((6, 38), sub[:95], fill=(71, 85, 105), font=ImageFont.truetype("segoeui.ttf", 16))
    return t


def main(label="round1"):
    out = ROOT / "runs" / RUN_ID / label
    out.mkdir(parents=True, exist_ok=True)
    settings = load_settings()
    db = CostDB(ROOT / "runs" / "costs.sqlite")
    db.upsert_run(RUN_ID, presentation_name="Visual style pilot (boy, girl, robotics)", profile="ros2_essentials",
                  text_model=settings.model, image_model=settings.image_model, n_slides=3)
    llm = LLM(settings, recorder=CostRecorder(RUN_ID, db))
    profile = load_profile("ros2_essentials")
    results = []
    for name, b in CASES:
        brief = ImageBrief(**b)
        res = _produce(brief, profile, settings, llm, out, style_ref=None)
        best = _best(res["attempts"])
        results.append({"name": name, "brief": b, "attempts": res["attempts"], "best": best})
        v = best.get("vision") or {}
        print(f"{name:<9} attempts={len(res['attempts'])} final={best['verdict']} style_match={v.get('style_match')} "
              f"photoreal={v.get('photorealistic_human')} quality={v.get('quality_score')} problems={best['problems']}")
    (out / "results.json").write_text(json.dumps(results, indent=1, default=str), encoding="utf-8")
    # comparison sheet: reference | attempts
    ref_for = {"boy": REFS / "character_boy.png", "girl": REFS / "character_girl.png", "robotics": REFS / "robotics.png"}
    rows = []
    for r in results:
        row = [tile(ref_for[r["name"]], 420, f"REFERENCE ({r['name']})", "course style reference", (30, 64, 175))]
        for a in r["attempts"]:
            v = a.get("vision") or {}
            col = (21, 128, 61) if a["verdict"] == "pass" else (180, 83, 9)
            row.append(tile(a["path"], 600, f"{r['name'].upper()} attempt {a['attempt']}: {a['verdict'].upper()}",
                            f"style {v.get('style_match')}/5, quality {v.get('quality_score')}/5, photoreal "
                            f"{v.get('photorealistic_human')} | {'; '.join(a['problems'])[:60]}", col))
        rows.append(row)
    W = max(sum(t.width for t in r) + 20 * (len(r) + 1) for r in rows)
    H = sum(max(t.height for t in r) + 20 for r in rows) + 20
    sheet = Image.new("RGB", (W, H), (236, 240, 245))
    y = 20
    for r in rows:
        x = 20
        for t in r:
            sheet.paste(t, (x, y)); x += t.width + 20
        y += max(t.height for t in r) + 20
    sheet.save(out / "comparison.png")
    rep = write_cost_report(db, RUN_ID, ROOT / "runs" / RUN_ID / "report")
    print("comparison:", out / "comparison.png")
    print("cost:", rep["summary"]["total_cost_usd"], rep["summary"]["cost_label"])


if __name__ == "__main__":
    main(*(sys.argv[1:2] or ["round1"]))
