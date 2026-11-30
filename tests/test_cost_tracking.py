import csv

import pytest

from ppt_agent.cost_db import CostDB, CostRecorder, Pricing, compare_runs, stage_for, summarise_run, write_cost_report

PRICING = """
[exchange]
usd_to_inr = 80.0
verified = true

[[text]]
model = "tm"
effective_from = "2026-01-01"
input_per_1m = 2.0
cached_input_per_1m = 0.5
output_per_1m = 10.0
verified = true

[[text]]
model = "tm"
effective_from = "2026-06-01"
input_per_1m = 1.0
cached_input_per_1m = 0.25
output_per_1m = 5.0
verified = true

[[image]]
model = "im"
effective_from = "2026-01-01"
text_input_per_1m = 5.0
image_input_per_1m = 10.0
image_output_per_1m = 40.0
verified = false
[image.per_image]
"medium:1536x1024" = 0.06
"""


@pytest.fixture
def env(tmp_path):
    p = tmp_path / "pricing.toml"
    p.write_text(PRICING, encoding="utf-8")
    pricing = Pricing(p)
    db = CostDB(tmp_path / "c.sqlite")
    return db, pricing, CostRecorder("r1", db, pricing)


def test_pricing_by_effective_date(env):
    _, pricing, _ = env
    c1, p1 = pricing.text_cost("tm", "2026-03-01T10:00:00", 1_000_000, 0, 1_000_000)
    c2, p2 = pricing.text_cost("tm", "2026-07-01T10:00:00", 1_000_000, 0, 1_000_000)
    assert (round(c1, 4), round(c2, 4)) == (12.0, 6.0)
    assert pricing.text_cost("tm", "2025-12-31", 1, 0, 1)[0] is None      # before any price
    assert pricing.text_cost("unknown", "2026-07-01", 1, 0, 1)[0] is None


def test_cached_tokens_priced_separately(env):
    _, pricing, _ = env
    c, _ = pricing.text_cost("tm", "2026-03-01", 1_000_000, 400_000, 0)
    assert round(c, 4) == round(0.6 * 2.0 + 0.4 * 0.5, 4)


def test_image_cost_usage_vs_fallback(env):
    _, pricing, _ = env
    c, _, basis = pricing.image_cost("im", "2026-03-01", text_in=1000, image_in=0, out=1_000_000, have_usage=True,
                                     quality="medium", size="1536x1024", n=1)
    assert round(c, 4) == 40.005 and "token" in basis
    c, _, basis = pricing.image_cost("im", "2026-03-01", text_in=0, image_in=0, out=0, have_usage=False,
                                     quality="medium", size="1536x1024", n=2)
    assert c == 0.12 and "estimate" in basis


def test_recorder_and_summary(env, tmp_path):
    db, pricing, rec = env
    db.upsert_run("r1", presentation_name="Deck", n_slides=5, text_model="tm", image_model="im")
    u = {"input_tokens": 1000, "cached_input_tokens": 0, "output_tokens": 500, "reasoning_tokens": 200}
    rec.text(task="analyze", model="tm", started_at="2026-03-01T00:00:00", duration_s=1, usage=u)
    rec.text(task="content_s01_concept", model="tm", started_at="2026-03-01T00:00:00", duration_s=1, usage=u)
    rec.text(task="content_s01_concept", model="tm", started_at="2026-03-01T00:00:00", duration_s=0, usage=None, status="cache_hit")
    rec.text(task="content_s02_code", model="tm", started_at="2026-03-01T00:00:00", duration_s=3, usage=None,
             status="failed", error="APIConnectionError")
    rec.image(model="im", started_at="2026-03-01T00:00:00", duration_s=9, usage=None, size="1536x1024", quality="medium",
              slide=2, category="character", attempt=1)
    rec.image(model="im", started_at="2026-03-01T00:00:00", duration_s=9, usage=None, size="1536x1024", quality="medium",
              slide=2, category="character", attempt=2, is_regeneration=True, reason="cropped top")
    rec.image(model="im", started_at="2026-03-01T00:00:00", duration_s=0, usage=None, size="1536x1024", quality="medium",
              slide=2, category="character", attempt=2, status="cache_hit")
    db.add_stage("r1", "analysis", "2026-03-01T00:00:00", 12.5)
    s = summarise_run(db, "r1", pricing)["summary"]
    assert s["text_requests"] == 2 and s["failed_requests"] == 1 and s["cache_hits"] == 2
    assert s["input_tokens"] == 2000 and s["output_tokens"] == 1000 and s["reasoning_tokens"] == 400
    assert s["images_generated"] == 2 and s["image_attempts"] == 2   # cache hit is not a new generation
    assert round(s["text_cost_usd"], 4) == round(2 * (1000 * 2 + 500 * 10) / 1e6, 4)
    assert s["image_cost_usd"] == 0.12
    assert s["total_cost_inr"] == round(s["total_cost_usd"] * 80, 2)
    assert s["is_estimate"] == 1 and "class D" in s["estimate_notes"] and s["cost_label"].startswith("ESTIMATE")
    import json as _j
    classes = _j.loads(s["cost_by_class_json"])
    assert classes["A"]["requests"] == 2 and classes["D"]["requests"] == 2   # text = verified+API, images = no usage
    assert s["compute_seconds"] == 12.5
    regen = db.query("SELECT * FROM image_regenerations")
    assert len(regen) == 1 and regen[0]["regeneration_reason"] == "cropped top"
    rep = write_cost_report(db, "r1", tmp_path / "rep", pricing)
    md = open(rep["md"], encoding="utf-8").read()
    assert "Total API cost" in md and "Cost by data quality" in md and "provenance" in md and "INR" in md and "slide_content" in md
    rows = list(csv.DictReader(open(rep["csv"], encoding="utf-8")))
    assert len(rows) == 7 and {r["status"] for r in rows} == {"success", "cache_hit", "failed"}
    out = tmp_path / "cmp.csv"
    assert compare_runs(db, out)[0]["run_id"] == "r1" and out.exists()


def test_stage_mapping():
    assert stage_for("analyze") == "analysis"
    assert stage_for("plan") == "planning" and stage_for("revise_plan") == "plan_revision"
    assert stage_for("content_s03_code") == "slide_content"
    assert stage_for("content_s03_code", "fix1") == "auto_fix"
    assert stage_for("vision_s04") == "vision_qa" and stage_for("image_qa_s02") == "image_qa"


def test_all_verified_api_usage_is_labelled_calculated_not_exact(env, tmp_path):
    db, pricing, rec = env
    db.upsert_run("r2", presentation_name="D2")
    rec2 = CostRecorder("r2", db, pricing)
    rec2.text(task="plan", model="tm", started_at="2026-03-01T00:00:00", duration_s=1,
              usage={"input_tokens": 10, "cached_input_tokens": 0, "output_tokens": 5, "reasoning_tokens": 0},
              response_model="tm-2026-03-01")
    data = summarise_run(db, "r2", pricing)
    assert data["summary"]["cost_label"].startswith("CALCULATED") and "exact" not in data["summary"]["cost_label"].lower()
    assert data["models"][0]["response_model"] == "tm-2026-03-01"
    # reconstructed rows are class C even with verified prices
    db.add_request(run_id="r2", stage="analysis", task="analyze", kind="text", model="tm", started_at="2026-03-01T00:00:00",
                   usage_source="reconstructed", text={"input_tokens": 100, "cached_input_tokens": 0, "output_tokens": 10})
    s = summarise_run(db, "r2", pricing)["summary"]
    assert "class C" in s["estimate_notes"] and s["cost_label"].startswith("ESTIMATE")


def test_llm_image_writes_image_bytes_and_records_usage(tmp_path, monkeypatch):
    """Regression: the usage JSON must never overwrite the image bytes written to out_path."""
    import base64, io
    from types import SimpleNamespace
    from PIL import Image
    from ppt_agent import llm as L
    from ppt_agent.config import load_settings

    buf = io.BytesIO(); Image.new("RGB", (8, 8), (1, 2, 3)).save(buf, "PNG")
    usage = SimpleNamespace(input_tokens=10, output_tokens=20, input_tokens_details=SimpleNamespace(text_tokens=10, image_tokens=0),
                            model_dump_json=lambda: '{"input_tokens": 10}')
    resp = SimpleNamespace(data=[SimpleNamespace(b64_json=base64.b64encode(buf.getvalue()).decode(), url=None)], usage=usage)
    s = load_settings(); s.api_key = s.api_key or "sk-test"; s.model = s.model or "m"; s.image_model = "im"
    client = L.LLM(s, use_cache=False)
    client.client = SimpleNamespace(images=SimpleNamespace(generate=lambda **kw: resp))
    monkeypatch.setattr(L, "CACHE_DIR", tmp_path / "cache")
    db = CostDB(tmp_path / "c.sqlite"); p = tmp_path / "p.toml"; p.write_text(PRICING, encoding="utf-8")
    client.recorder = CostRecorder("rx", db, Pricing(p))
    out = client.image(prompt="x", out_path=str(tmp_path / "o.png"))
    assert Image.open(out["path"]).size == (8, 8)
    row = db.query("SELECT usage_json FROM api_requests")[0]
    assert row["usage_json"] == '{"input_tokens": 10}'
