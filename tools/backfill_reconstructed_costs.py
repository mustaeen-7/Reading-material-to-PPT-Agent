"""One-off: record the iot_m2_v1 trial's original API calls (made before cost tracking existed).

Token counts are reconstructed by re-building each prompt and tokenising prompts and cached outputs
(o200k_base). Hidden reasoning tokens and vision image-input tokens cannot be reconstructed, so every
row is marked usage_source='reconstructed' and the run's cost is flagged as an estimate.
usage: python tools/backfill_reconstructed_costs.py
"""
import glob
import json
import sys
from pathlib import Path
from string import Template

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import tiktoken  # noqa: E402

from ppt_agent import content_generator as CG  # noqa: E402
from ppt_agent.config import load_prompt  # noqa: E402
from ppt_agent.cost_db import CostDB, Pricing  # noqa: E402
from ppt_agent.document_analyzer import inventory  # noqa: E402
from ppt_agent.pipeline import Run  # noqa: E402
from ppt_agent.schemas import CONTENT_MODELS, DocumentAnalysis, SlidePlan  # noqa: E402
from ppt_agent.slide_planner import _layouts_text, _style_excerpt  # noqa: E402

RUN = "iot_m2_v1"
BASIS = "RECONSTRUCTED: visible prompt/output tokens only; hidden reasoning and image-input tokens not included"


def main():
    enc = tiktoken.get_encoding("o200k_base")
    T = lambda s: len(enc.encode(s))  # noqa: E731
    run = Run(ROOT / "runs" / RUN)
    db, pricing = CostDB(ROOT / "runs" / "costs.sqlite"), Pricing()
    pricing.sync_to_db(db)
    if db.query("SELECT 1 FROM api_requests WHERE run_id=? AND usage_source='reconstructed'", (RUN,)):
        print("already backfilled"); return
    doc, an, plan, prof = run.document(), run.analysis(), run.plan(), run.profile
    sysp = load_prompt("system")
    model = run.settings.model
    rows = []
    sch = lambda m: T(json.dumps(m.model_json_schema()))  # noqa: E731
    inv = inventory(doc)
    p = Template(load_prompt("analyze")).safe_substitute(profile=prof.prompt_block(), inventory=json.dumps(
        {k: inv[k] for k in ("outline", "code_blocks", "tables", "images", "callouts")}, indent=1), document=doc.to_prompt_text())
    rows.append(("analysis", "analyze", None, "2026-11-18T14:59:02", 134.4, T(sysp) + T(p) + sch(DocumentAnalysis), T(an.model_dump_json())))
    src = [b.id for b in doc.by_type("image") if b.local_path]
    p = Template(load_prompt("plan")).safe_substitute(profile=prof.prompt_block(), style_guide=_style_excerpt(prof),
                                                      layouts=_layouts_text(), analysis=an.model_dump_json(indent=1),
                                                      document=doc.to_prompt_text(), source_images=", ".join(src), max_images="8")
    rows.append(("planning", "plan", None, "2026-11-18T15:01:18", 176.7, T(sysp) + T(p) + sch(SlidePlan), T(plan.model_dump_json())))
    cont = run.contents()
    for i, s in enumerate(plan.slides[:10]):
        if s.layout == "section":
            continue
        p = Template(load_prompt("slide_content")).safe_substitute(
            profile=prof.prompt_block(), layout=s.layout, layout_guide=CG.LAYOUT_GUIDE[s.layout],
            extra=CG.LAYOUT_EXTRA.get(s.layout, ""), slide_plan=s.model_dump_json(indent=1),
            neighbours=CG._neighbours(plan, i), sources=CG.source_context(doc, s))
        tin, tout = T(sysp) + T(p) + sch(CONTENT_MODELS[s.layout]), T(cont[s.number].model_dump_json())
        rows.append(("slide_content", f"content_s{s.number:02d}_{s.layout}", s.number, "2026-11-18T19:15:00", 9.0, tin, tout))
        if s.number == 10:
            rows.append(("auto_fix", f"content_s{s.number:02d}_{s.layout}", s.number, "2026-11-19T10:40:00", 9.0, tin + 120, tout))
    vis_files = sorted(glob.glob(str(ROOT / "runs" / ".cache" / "llm" / "vision_*.json")))
    vin = T(load_prompt("vision_review")) + 60
    for f in vis_files:
        n = int(Path(f).name.split("_")[1][1:])
        rows.append(("vision_qa", f"vision_s{n:02d}", n, "2026-11-18T19:20:00", 3.5, vin, T(Path(f).read_text(encoding="utf-8"))))
    for stage, task, slide, at, dur, tin, tout in rows:
        cost, pr = pricing.text_cost(model, at, tin, 0, tout)
        db.add_request(run_id=RUN, stage=stage, task=task, kind="text", model=model, slide=slide, started_at=at,
                       duration_s=dur, usage_source="reconstructed", cost_usd=cost, cost_basis=BASIS,
                       pricing_effective_from=pr and str(pr["effective_from"]), pricing_verified=bool(pr and pr.get("verified")),
                       text={"input_tokens": tin, "cached_input_tokens": 0, "output_tokens": tout, "reasoning_tokens": None,
                             "images_attached": 1 if stage == "vision_qa" else 0})
    im_model, size, quality = run.settings.image_model, "1536x1024", "medium"
    cost, pr, basis = pricing.image_cost(im_model, "2026-11-18T19:16:00", text_in=0, image_in=0, out=0, have_usage=False,
                                         quality=quality, size=size, n=1)
    db.add_request(run_id=RUN, stage="image_generation", task="illustration_s02", kind="image", model=im_model, slide=2,
                   started_at="2026-11-18T19:16:00", duration_s=40, usage_source="reconstructed", cost_usd=cost,
                   cost_basis="RECONSTRUCTED: " + basis, pricing_effective_from=pr and str(pr["effective_from"]),
                   pricing_verified=bool(pr and pr.get("verified")),
                   image={"slide": 2, "category": "character (v1 generic prompt)", "size": size, "quality": quality,
                          "n_images": 1, "attempt": 1, "is_regeneration": False, "qa_verdict": "v1: no image QA",
                          "file_path": str(ROOT / "runs" / RUN / "archive" / "v1_before" / "illustration_s02.png")})
    for stage, at, secs in (("analysis", "2026-11-18T14:59:02", 134.4), ("planning", "2026-11-18T15:01:18", 176.7)):
        db.add_stage(RUN, stage, at, secs)
    print(f"backfilled {len(rows) + 1} reconstructed requests for {RUN}")


if __name__ == "__main__":
    main()
