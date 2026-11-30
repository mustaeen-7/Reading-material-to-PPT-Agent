"""Generation cost tracking: pricing engine + SQLite database + reports.

Database: runs/costs.sqlite (shared by all runs so presentations can be compared).
Tables: model_pricing, generation_runs, stage_timings, api_requests, text_usage,
image_requests (+ view image_regenerations), presentation_summaries.

Principles
- Prices come only from config/pricing.toml (by model and effective date).
- Token counts come from the API's usage field whenever it is returned (usage_source='api').
  Otherwise the cost is marked as an estimate (usage_source='estimated' / 'reconstructed').
- A request is recorded once per real API call. Cache hits are recorded with status
  'cache_hit' and zero cost so reuse is visible but never billed twice.
- Failed requests are recorded separately (status='failed'); they are costed at 0 unless the
  API reported usage for them.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import sqlite3
import threading
import tomllib
from contextlib import contextmanager
from pathlib import Path

from ppt_agent.config import CONFIG_DIR, RUNS_DIR

DB_PATH = RUNS_DIR / "costs.sqlite"

SCHEMA = """
CREATE TABLE IF NOT EXISTS model_pricing (
  id INTEGER PRIMARY KEY, model TEXT NOT NULL, kind TEXT NOT NULL, effective_from TEXT NOT NULL,
  input_per_1m REAL, cached_input_per_1m REAL, output_per_1m REAL,
  text_input_per_1m REAL, image_input_per_1m REAL, image_output_per_1m REAL, per_image_json TEXT,
  verified INTEGER NOT NULL DEFAULT 0, source TEXT, loaded_at TEXT,
  UNIQUE(model, kind, effective_from));
CREATE TABLE IF NOT EXISTS generation_runs (
  run_id TEXT PRIMARY KEY, presentation_name TEXT, profile TEXT, text_model TEXT, image_model TEXT,
  created_at TEXT, updated_at TEXT, status TEXT, n_slides INTEGER, slide_limit INTEGER);
CREATE TABLE IF NOT EXISTS stage_timings (
  id INTEGER PRIMARY KEY, run_id TEXT NOT NULL, stage TEXT NOT NULL, started_at TEXT, duration_s REAL);
CREATE TABLE IF NOT EXISTS api_requests (
  id INTEGER PRIMARY KEY, run_id TEXT, stage TEXT, task TEXT, kind TEXT, model TEXT, slide INTEGER,
  started_at TEXT, duration_s REAL, status TEXT, error TEXT, usage_source TEXT,
  cost_usd REAL, cost_basis TEXT, pricing_effective_from TEXT, pricing_verified INTEGER);
CREATE TABLE IF NOT EXISTS text_usage (
  request_id INTEGER PRIMARY KEY REFERENCES api_requests(id),
  input_tokens INTEGER, cached_input_tokens INTEGER, output_tokens INTEGER, reasoning_tokens INTEGER,
  images_attached INTEGER);
CREATE TABLE IF NOT EXISTS image_requests (
  request_id INTEGER PRIMARY KEY REFERENCES api_requests(id),
  slide INTEGER, category TEXT, size TEXT, quality TEXT, n_images INTEGER, attempt INTEGER,
  is_regeneration INTEGER, regeneration_reason TEXT, text_input_tokens INTEGER, image_input_tokens INTEGER,
  output_tokens INTEGER, file_path TEXT, qa_verdict TEXT, qa_notes TEXT);
CREATE VIEW IF NOT EXISTS image_regenerations AS
  SELECT a.run_id, a.started_at, i.* FROM image_requests i JOIN api_requests a ON a.id = i.request_id
  WHERE i.is_regeneration = 1;
CREATE TABLE IF NOT EXISTS presentation_summaries (
  run_id TEXT PRIMARY KEY, generated_at TEXT, presentation_name TEXT, n_slides INTEGER,
  text_model TEXT, image_model TEXT, text_requests INTEGER, failed_requests INTEGER, cache_hits INTEGER,
  input_tokens INTEGER, cached_input_tokens INTEGER, output_tokens INTEGER, reasoning_tokens INTEGER,
  images_generated INTEGER, image_attempts INTEGER, text_cost_usd REAL, image_cost_usd REAL,
  total_cost_usd REAL, usd_to_inr REAL, total_cost_inr REAL, compute_seconds REAL,
  is_estimate INTEGER, estimate_notes TEXT);
"""


def _now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


# ============================================================================ pricing
class Pricing:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or CONFIG_DIR / "pricing.toml"
        with open(self.path, "rb") as fh:
            self.raw = tomllib.load(fh)
        self.text = self.raw.get("text", [])
        self.image = self.raw.get("image", [])
        ex = self.raw.get("exchange", {})
        self.usd_to_inr = ex.get("usd_to_inr")
        self.inr_verified = ex.get("status", "verified" if ex.get("verified") else "placeholder") == "verified"

    @staticmethod
    def status_of(p: dict | None) -> str:
        if not p:
            return "unavailable"
        return p.get("status") or ("verified" if p.get("verified") else "placeholder")

    @staticmethod
    def _pick(entries: list[dict], model: str, on: str) -> dict | None:
        day = (on or _now())[:10]
        cands = [e for e in entries if e.get("model") == model and str(e.get("effective_from", "0000")) <= day]
        return max(cands, key=lambda e: str(e["effective_from"])) if cands else None

    def text_cost(self, model: str, on: str, input_tokens: int, cached: int, output: int) -> tuple[float | None, dict | None]:
        p = self._pick(self.text, model, on)
        if not p:
            return None, None
        uncached = max(0, input_tokens - cached)
        cost = (uncached * p["input_per_1m"] + cached * p.get("cached_input_per_1m", p["input_per_1m"])
                + output * p["output_per_1m"]) / 1e6
        return cost, p

    def image_cost(self, model: str, on: str, *, text_in: int, image_in: int, out: int, have_usage: bool,
                   quality: str, size: str, n: int) -> tuple[float | None, dict | None, str]:
        p = self._pick(self.image, model, on)
        if not p:
            return None, None, "no pricing entry"
        if have_usage and p.get("image_output_per_1m") is not None:
            cost = (text_in * p.get("text_input_per_1m", 0) + image_in * p.get("image_input_per_1m", 0)
                    + out * p["image_output_per_1m"]) / 1e6
            return cost, p, "API token usage x token rates"
        per = (p.get("per_image") or {}).get(f"{quality}:{size}")
        if per is not None:
            return per * n, p, f"no API usage; per-image rate for {quality}:{size} (estimate)"
        return None, p, "no API usage and no per-image rate"

    def sync_to_db(self, db: "CostDB") -> None:
        with db.tx() as c:
            for e in self.text:
                c.execute("""INSERT INTO model_pricing(model, kind, effective_from, input_per_1m, cached_input_per_1m,
                             output_per_1m, verified, source, loaded_at) VALUES (?,?,?,?,?,?,?,?,?)
                             ON CONFLICT(model, kind, effective_from) DO UPDATE SET input_per_1m=excluded.input_per_1m,
                             cached_input_per_1m=excluded.cached_input_per_1m, output_per_1m=excluded.output_per_1m,
                             verified=excluded.verified, source=excluded.source, loaded_at=excluded.loaded_at""",
                          (e["model"], "text", str(e["effective_from"]), e.get("input_per_1m"), e.get("cached_input_per_1m"),
                           e.get("output_per_1m"), int(self.status_of(e) == "verified"), e.get("source"), _now()))
            for e in self.image:
                c.execute("""INSERT INTO model_pricing(model, kind, effective_from, text_input_per_1m, image_input_per_1m,
                             image_output_per_1m, per_image_json, verified, source, loaded_at) VALUES (?,?,?,?,?,?,?,?,?,?)
                             ON CONFLICT(model, kind, effective_from) DO UPDATE SET text_input_per_1m=excluded.text_input_per_1m,
                             image_input_per_1m=excluded.image_input_per_1m, image_output_per_1m=excluded.image_output_per_1m,
                             per_image_json=excluded.per_image_json, verified=excluded.verified, source=excluded.source,
                             loaded_at=excluded.loaded_at""",
                          (e["model"], "image", str(e["effective_from"]), e.get("text_input_per_1m"), e.get("image_input_per_1m"),
                           e.get("image_output_per_1m"), json.dumps(e.get("per_image") or {}), int(self.status_of(e) == "verified"),
                           e.get("source"), _now()))


# ============================================================================ database
class CostDB:
    _lock = threading.Lock()

    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path or DB_PATH)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.tx() as c:
            c.executescript(SCHEMA)
            have = {r["name"] for r in c.execute("PRAGMA table_info(api_requests)").fetchall()}
            for col in ("response_model TEXT", "usage_json TEXT", "pricing_status TEXT", "cost_class TEXT"):
                if col.split()[0] not in have:
                    c.execute(f"ALTER TABLE api_requests ADD COLUMN {col}")
            have = {r["name"] for r in c.execute("PRAGMA table_info(presentation_summaries)").fetchall()}
            for col in ("cost_by_class_json TEXT", "cost_label TEXT"):
                if col.split()[0] not in have:
                    c.execute(f"ALTER TABLE presentation_summaries ADD COLUMN {col}")

    @contextmanager
    def tx(self):
        with self._lock:
            conn = sqlite3.connect(self.path, timeout=30)
            conn.row_factory = sqlite3.Row
            try:
                yield conn
                conn.commit()
            finally:
                conn.close()

    def query(self, sql: str, args=()) -> list[dict]:
        with self.tx() as c:
            return [dict(r) for r in c.execute(sql, args).fetchall()]

    # -------------------------------------------------------------- runs/stages
    def upsert_run(self, run_id: str, **fields) -> None:
        with self.tx() as c:
            if not c.execute("SELECT 1 FROM generation_runs WHERE run_id=?", (run_id,)).fetchone():
                c.execute("INSERT INTO generation_runs(run_id, created_at, updated_at) VALUES (?,?,?)", (run_id, _now(), _now()))
            if fields:
                cols = ", ".join(f"{k}=?" for k in fields)
                c.execute(f"UPDATE generation_runs SET {cols}, updated_at=? WHERE run_id=?", (*fields.values(), _now(), run_id))

    def add_stage(self, run_id: str, stage: str, started_at: str, duration_s: float) -> None:
        with self.tx() as c:
            c.execute("INSERT INTO stage_timings(run_id, stage, started_at, duration_s) VALUES (?,?,?,?)",
                      (run_id, stage, started_at, round(duration_s, 2)))

    # -------------------------------------------------------------- requests
    def add_request(self, *, run_id, stage, task, kind, model, slide=None, started_at=None, duration_s=0.0,
                    status="success", error=None, usage_source="api", cost_usd=None, cost_basis="",
                    pricing_effective_from=None, pricing_verified=0, text: dict | None = None,
                    image: dict | None = None, response_model=None, usage_json=None) -> int:
        with self.tx() as c:
            cur = c.execute(
                """INSERT INTO api_requests(run_id, stage, task, kind, model, slide, started_at, duration_s, status, error,
                   usage_source, cost_usd, cost_basis, pricing_effective_from, pricing_verified)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (run_id, stage, task, kind, model, slide, started_at or _now(), round(duration_s or 0, 2), status,
                 (error or "")[:500] or None, usage_source, cost_usd, cost_basis, pricing_effective_from, int(pricing_verified)))
            rid = cur.lastrowid
            c.execute("UPDATE api_requests SET response_model=?, usage_json=? WHERE id=?", (response_model, usage_json, rid))
            if text is not None:
                c.execute("""INSERT INTO text_usage(request_id, input_tokens, cached_input_tokens, output_tokens,
                             reasoning_tokens, images_attached) VALUES (?,?,?,?,?,?)""",
                          (rid, text.get("input_tokens"), text.get("cached_input_tokens"), text.get("output_tokens"),
                           text.get("reasoning_tokens"), text.get("images_attached", 0)))
            if image is not None:
                c.execute("""INSERT INTO image_requests(request_id, slide, category, size, quality, n_images, attempt,
                             is_regeneration, regeneration_reason, text_input_tokens, image_input_tokens, output_tokens,
                             file_path, qa_verdict, qa_notes) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                          (rid, image.get("slide"), image.get("category"), image.get("size"), image.get("quality"),
                           image.get("n_images", 1), image.get("attempt", 1), int(bool(image.get("is_regeneration"))),
                           image.get("regeneration_reason"), image.get("text_input_tokens"), image.get("image_input_tokens"),
                           image.get("output_tokens"), image.get("file_path"), image.get("qa_verdict"), image.get("qa_notes")))
            return rid

    def set_image_qa(self, request_id: int, verdict: str, notes: str) -> None:
        with self.tx() as c:
            c.execute("UPDATE image_requests SET qa_verdict=?, qa_notes=? WHERE request_id=?", (verdict, notes[:1000], request_id))


# ============================================================================ recorder
STAGE_BY_PREFIX = [("analyze", "analysis"), ("deck_review", "deck_review"), ("revise_plan", "plan_revision"), ("plan", "planning"),
                   ("content", "slide_content"), ("vision", "vision_qa"), ("image_director", "image_direction"),
                   ("image_qa", "image_qa")]


def stage_for(task: str, salt: str = "") -> str:
    if salt.startswith("fix"):
        return "auto_fix"
    if salt.startswith("regen"):
        return "slide_regeneration"
    for prefix, stage in STAGE_BY_PREFIX:
        if task.startswith(prefix):
            return stage
    return "other"


def _slide_of(task: str) -> int | None:
    import re
    m = re.search(r"_s(\d+)", task)
    return int(m.group(1)) if m else None


class CostRecorder:
    """Attached to the LLM client; writes one row per real API call."""

    def __init__(self, run_id: str, db: CostDB | None = None, pricing: Pricing | None = None) -> None:
        self.run_id = run_id
        self.db = db or CostDB()
        self.pricing = pricing or Pricing()
        self.pricing.sync_to_db(self.db)

    def text(self, *, task, model, salt="", started_at, duration_s, usage: dict | None, status="success",
             error=None, images_attached=0, response_model=None, usage_raw=None) -> int:
        stage = stage_for(task, salt)
        if status == "cache_hit":
            return self.db.add_request(run_id=self.run_id, stage=stage, task=task, kind="text", model=model,
                                       slide=_slide_of(task), started_at=started_at, status="cache_hit",
                                       usage_source="none", cost_usd=0.0, cost_basis="cache hit: no API call")
        if usage is None:
            basis = "failed request: no usage reported; assumed not billed" if status == "failed" else "no usage reported"
            return self.db.add_request(run_id=self.run_id, stage=stage, task=task, kind="text", model=model,
                                       slide=_slide_of(task), started_at=started_at, duration_s=duration_s, status=status,
                                       error=error, usage_source="none", cost_usd=0.0 if status == "failed" else None,
                                       cost_basis=basis, text={"images_attached": images_attached})
        cost, p = self.pricing.text_cost(model, started_at, usage["input_tokens"], usage["cached_input_tokens"],
                                         usage["output_tokens"])
        basis = "API usage x pricing.toml" if p else "no pricing entry for model"
        return self.db.add_request(run_id=self.run_id, stage=stage, task=task, kind="text", model=model,
                                   slide=_slide_of(task), started_at=started_at, duration_s=duration_s, status=status,
                                   error=error, usage_source="api", cost_usd=cost, cost_basis=basis,
                                   response_model=response_model, usage_json=usage_raw,
                                   pricing_effective_from=p and str(p["effective_from"]),
                                   pricing_verified=bool(p and p.get("verified")),
                                   text={**usage, "images_attached": images_attached})

    def image(self, *, model, started_at, duration_s, usage: dict | None, size, quality, n=1, slide=None,
              category=None, attempt=1, is_regeneration=False, reason=None, file_path=None, status="success",
              error=None, task="image_generation", usage_raw=None) -> int:
        if status == "cache_hit":
            return self.db.add_request(run_id=self.run_id, stage="image_generation", task=task, kind="image", model=model,
                                       slide=slide, started_at=started_at, status="cache_hit", usage_source="none",
                                       cost_usd=0.0, cost_basis="cache hit: image reused, no API call",
                                       image={"slide": slide, "category": category, "size": size, "quality": quality,
                                              "n_images": 0, "attempt": attempt, "is_regeneration": is_regeneration,
                                              "regeneration_reason": reason, "file_path": file_path})
        have = usage is not None
        u = usage or {}
        if status == "failed" and not have:
            cost, p, basis = 0.0, None, "failed request: no usage reported; assumed not billed"
        else:
            cost, p, basis = self.pricing.image_cost(model, started_at, text_in=u.get("text_input_tokens", 0),
                                                     image_in=u.get("image_input_tokens", 0), out=u.get("output_tokens", 0),
                                                     have_usage=have, quality=quality, size=size, n=n)
        return self.db.add_request(
            run_id=self.run_id, stage="image_generation", task=task, kind="image", model=model, slide=slide,
            started_at=started_at, duration_s=duration_s, status=status, error=error,
            usage_source="api" if have else "estimated", cost_usd=cost, cost_basis=basis, usage_json=usage_raw,
            pricing_effective_from=p and str(p["effective_from"]), pricing_verified=bool(p and p.get("verified")),
            image={"slide": slide, "category": category, "size": size, "quality": quality,
                   "n_images": n if status == "success" else 0, "attempt": attempt, "is_regeneration": is_regeneration,
                   "regeneration_reason": reason, "text_input_tokens": u.get("text_input_tokens"),
                   "image_input_tokens": u.get("image_input_tokens"), "output_tokens": u.get("output_tokens"),
                   "file_path": file_path})


# ============================================================================ repricing / classification
CLASS_LABELS = {
    "A": "API-reported usage x verified published price",
    "B": "API-reported usage x placeholder price (estimate)",
    "C": "Reconstructed historical usage (estimate; excludes hidden reasoning/image-input tokens)",
    "D": "Estimated usage (no API usage returned)",
    "E": "No applicable price (excluded from totals)",
}


def reprice_run(db: CostDB, run_id: str, pricing: Pricing) -> None:
    """Recompute every billed request's cost from stored usage and the CURRENT pricing table,
    and classify its data quality (A-E). Stored usage is never changed."""
    rows = db.query("""SELECT a.*, t.input_tokens, t.cached_input_tokens, t.output_tokens AS t_out,
                       i.text_input_tokens, i.image_input_tokens, i.output_tokens AS i_out, i.size, i.quality, i.n_images
                       FROM api_requests a LEFT JOIN text_usage t ON t.request_id=a.id
                       LEFT JOIN image_requests i ON i.request_id=a.id WHERE a.run_id=?""", (run_id,))
    # mean API-reported image usage per model/size/quality, to estimate images that have no usage
    means: dict[tuple, tuple] = {}
    for r in db.query("""SELECT a.model, i.size, i.quality, AVG(i.text_input_tokens) ti, AVG(i.image_input_tokens) ii,
                         AVG(i.output_tokens) o, COUNT(*) n FROM api_requests a JOIN image_requests i ON i.request_id=a.id
                         WHERE a.status='success' AND a.usage_source='api' GROUP BY a.model, i.size, i.quality"""):
        means[(r["model"], r["size"], r["quality"])] = (r["ti"] or 0, r["ii"] or 0, r["o"] or 0, r["n"])
    updates = []
    for r in rows:
        if r["status"] == "cache_hit":
            updates.append((0.0, "no API call", None, "cache_hit", "cache hit: no API call", r["id"]))
            continue
        if r["status"] == "failed" and r["usage_source"] in ("none", None):
            updates.append((0.0, "not billed", None, "failed", "failed request, no usage reported: assumed not billed", r["id"]))
            continue
        on = r["started_at"]
        if r["kind"] == "text":
            if r["input_tokens"] is None:
                updates.append((None, "unavailable", None, "E", "no usage recorded", r["id"]))
                continue
            cost, p = pricing.text_cost(r["model"], on, r["input_tokens"] or 0, r["cached_input_tokens"] or 0, r["t_out"] or 0)
            basis = "usage x " + (p and f"{pricing.status_of(p)} price ({p['effective_from']})" or "no price")
        else:
            have = r["i_out"] is not None
            ti, ii, o = r["text_input_tokens"] or 0, r["image_input_tokens"] or 0, r["i_out"] or 0
            basis = None
            if not have:
                m = means.get((r["model"], r["size"], r["quality"]))
                if m:
                    ti, ii, o = m[0], m[1], m[2]
                    basis = f"usage estimated from the mean of {m[3]} API-reported generations ({r['size']}, {r['quality']})"
            cost, p, b = pricing.image_cost(r["model"], on, text_in=ti, image_in=ii, out=o, have_usage=have or bool(basis),
                                            quality=r["quality"], size=r["size"], n=r["n_images"] or 1)
            basis = (basis + "; " if basis else "") + b + (p and f"; {pricing.status_of(p)} price" or "")
        status = pricing.status_of(p)
        if cost is None:
            cls = "E"
        elif r["usage_source"] == "reconstructed":
            cls = "C"
        elif r["usage_source"] == "api" and status == "verified":
            cls = "A"
        elif r["usage_source"] == "api":
            cls = "B"
        else:
            cls = "D"
        updates.append((cost, status, p and str(p["effective_from"]), cls, basis, r["id"]))
    with db.tx() as c:
        c.executemany("""UPDATE api_requests SET cost_usd=?, pricing_status=?, pricing_effective_from=?, cost_class=?,
                         cost_basis=? WHERE id=?""", updates)
        c.execute("UPDATE api_requests SET pricing_verified = (pricing_status='verified') WHERE run_id=?", (run_id,))


# ============================================================================ reports
def summarise_run(db: CostDB, run_id: str, pricing: Pricing | None = None) -> dict:
    pricing = pricing or Pricing()
    pricing.sync_to_db(db)
    reprice_run(db, run_id, pricing)
    run = (db.query("SELECT * FROM generation_runs WHERE run_id=?", (run_id,)) or [{}])[0]
    reqs = db.query("""SELECT a.*, t.input_tokens, t.cached_input_tokens, t.output_tokens AS t_out, t.reasoning_tokens,
                       i.n_images, i.attempt, i.is_regeneration, i.size, i.quality, i.category, i.qa_verdict
                       FROM api_requests a LEFT JOIN text_usage t ON t.request_id=a.id
                       LEFT JOIN image_requests i ON i.request_id=a.id WHERE a.run_id=? ORDER BY a.id""", (run_id,))
    billed = [r for r in reqs if r["status"] == "success"]
    text = [r for r in billed if r["kind"] == "text"]
    imgs = [r for r in billed if r["kind"] == "image"]
    s = lambda rows, k: int(sum((r.get(k) or 0) for r in rows))
    text_cost = sum(r["cost_usd"] or 0 for r in text)
    image_cost = sum(r["cost_usd"] or 0 for r in imgs)
    total = text_cost + image_cost
    by_class: dict[str, dict] = {}
    for r in billed:
        k = r.get("cost_class") or "E"
        b = by_class.setdefault(k, {"class": k, "label": CLASS_LABELS.get(k, k), "requests": 0, "cost_usd": 0.0})
        b["requests"] += 1
        b["cost_usd"] = round(b["cost_usd"] + (r["cost_usd"] or 0), 6)
    notes = []
    for k in ("B", "C", "D", "E"):
        if k in by_class:
            notes.append(f"{by_class[k]['requests']} request(s) in class {k}: {CLASS_LABELS[k]}")
    if not billed:
        label = "no billed requests"
    elif set(by_class) == {"A"}:
        label = "CALCULATED from API-reported usage x verified published prices (not an invoice)"
    else:
        label = "ESTIMATE (includes non-verified components; see cost by data quality)"
    by_stage: dict[str, dict] = {}
    for r in billed:
        st = by_stage.setdefault(r["stage"], {"stage": r["stage"], "requests": 0, "input_tokens": 0, "output_tokens": 0,
                                              "reasoning_tokens": 0, "images": 0, "cost_usd": 0.0, "seconds": 0.0})
        st["requests"] += 1
        st["input_tokens"] += r.get("input_tokens") or 0
        st["output_tokens"] += r.get("t_out") or 0
        st["reasoning_tokens"] += r.get("reasoning_tokens") or 0
        st["images"] += r.get("n_images") or 0
        st["cost_usd"] += r["cost_usd"] or 0
        st["seconds"] += r["duration_s"] or 0
    stages = db.query("SELECT stage, SUM(duration_s) AS s FROM stage_timings WHERE run_id=? GROUP BY stage", (run_id,))
    compute = sum(x["s"] or 0 for x in stages)
    rate = pricing.usd_to_inr
    summ = {
        "run_id": run_id, "generated_at": _now(), "presentation_name": run.get("presentation_name"),
        "n_slides": run.get("n_slides"), "text_model": run.get("text_model"), "image_model": run.get("image_model"),
        "text_requests": len(text), "failed_requests": sum(1 for r in reqs if r["status"] == "failed"),
        "cache_hits": sum(1 for r in reqs if r["status"] == "cache_hit"),
        "input_tokens": s(text, "input_tokens"), "cached_input_tokens": s(text, "cached_input_tokens"),
        "output_tokens": s(text, "t_out"), "reasoning_tokens": s(text, "reasoning_tokens"),
        "images_generated": s(imgs, "n_images"), "image_attempts": len([r for r in reqs if r["kind"] == "image" and r["status"] != "cache_hit"]),
        "text_cost_usd": round(text_cost, 4), "image_cost_usd": round(image_cost, 4), "total_cost_usd": round(total, 4),
        "usd_to_inr": rate, "total_cost_inr": round(total * rate, 2) if rate else None,
        "compute_seconds": round(compute, 1), "is_estimate": int(bool(notes)), "estimate_notes": "; ".join(notes),
        "cost_by_class_json": json.dumps(by_class), "cost_label": label,
    }
    with db.tx() as c:
        cols = ", ".join(summ)
        c.execute(f"INSERT OR REPLACE INTO presentation_summaries({cols}) VALUES ({','.join('?' * len(summ))})",
                  tuple(summ.values()))
    models = db.query("""SELECT kind, model, response_model, COUNT(*) n FROM api_requests WHERE run_id=? AND status='success'
                         GROUP BY kind, model, response_model""", (run_id,))
    return {"summary": summ, "by_stage": sorted(by_stage.values(), key=lambda x: -x["cost_usd"]), "requests": reqs,
            "stage_timings": stages, "inr_verified": pricing.inr_verified, "by_class": by_class, "models": models,
            "pricing": pricing}


def write_cost_report(db: CostDB, run_id: str, out_dir: Path, pricing: Pricing | None = None) -> dict:
    pricing = pricing or Pricing()
    data = summarise_run(db, run_id, pricing)
    S = data["summary"]
    out_dir.mkdir(parents=True, exist_ok=True)
    est = f" ({S['cost_label']})"
    L = [f"# Generation cost report: {S['presentation_name'] or run_id}", "",
         "| Item | Value |", "|---|---|",
         f"| Presentation | {S['presentation_name']} |", f"| Run ID | `{run_id}` |",
         f"| Slides | {S['n_slides']} |", f"| Text model | {S['text_model']} |", f"| Image model | {S['image_model']} |",
         f"| Text API requests (billed) | {S['text_requests']} |",
         f"| Failed requests | {S['failed_requests']} |", f"| Cache hits (not billed) | {S['cache_hits']} |",
         f"| Input tokens | {S['input_tokens']:,} (cached {S['cached_input_tokens']:,}) |",
         f"| Output tokens | {S['output_tokens']:,} (of which reasoning {S['reasoning_tokens']:,}) |",
         f"| Images generated | {S['images_generated']} |", f"| Image generation attempts | {S['image_attempts']} |",
         f"| Text API cost | ${S['text_cost_usd']:.4f} |", f"| Image API cost | ${S['image_cost_usd']:.4f} |",
         f"| **Total API cost** | **${S['total_cost_usd']:.4f}{est}** |"]
    if S["total_cost_inr"] is not None:
        L.append(f"| Total in INR (estimate @ {S['usd_to_inr']} INR/USD{'' if data['inr_verified'] else ', unverified rate'}) "
                 f"| ₹{S['total_cost_inr']:.2f} |")
    L.append(f"| Generation compute time | {S['compute_seconds']:.0f} s (excludes time waiting for human approval) |")
    L += ["", "## Cost by data quality", "", "| Class | Meaning | Requests | Cost USD |", "|---|---|---|---|"]
    for k in sorted(data["by_class"]):
        b = data["by_class"][k]
        L.append(f"| {k} | {b['label']} | {b['requests']} | {b['cost_usd']:.4f} |")
    L += ["", "Only class A is calculated from verified data; classes B-D are estimates; class E is excluded.",
          "A calculated cost is not an invoice - the OpenAI usage dashboard is the billing record."]
    L += ["", "## Models and pricing provenance", "", "| Kind | Requested model | Model reported by API | Requests |", "|---|---|---|---|"]
    for m in data["models"]:
        L.append(f"| {m['kind']} | {m['model']} | {m['response_model'] or '(not recorded)'} | {m['n']} |")
    L.append("")
    for e in data["pricing"].text + data["pricing"].image:
        L.append(f"- `{e['model']}` from {e['effective_from']}: **{Pricing.status_of(e)}** "
                 f"(checked {e.get('checked_on', '-')}) - {e.get('source', '')}")
    L.append(f"- USD->INR {data['pricing'].usd_to_inr}: {'verified' if data['inr_verified'] else 'placeholder rate (INR is a rough estimate)'}")
    L += ["", "## Cost by stage", "", "| Stage | Requests | Input tok | Output tok | Reasoning tok | Images | Cost USD | API time s |",
          "|---|---|---|---|---|---|---|---|"]
    for st in data["by_stage"]:
        L.append(f"| {st['stage']} | {st['requests']} | {st['input_tokens']:,} | {st['output_tokens']:,} | "
                 f"{st['reasoning_tokens']:,} | {st['images']} | {st['cost_usd']:.4f} | {st['seconds']:.0f} |")
    L += ["", "## Stage timings", ""] + [f"- {x['stage']}: {x['s']:.0f} s" for x in data["stage_timings"]]
    L += ["", "## Image requests", "", "| Slide | Category | Size | Quality | Attempt | Regeneration | Status | QA | Cost USD | Basis |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for r in data["requests"]:
        if r["kind"] == "image":
            L.append(f"| {r['slide']} | {r['category']} | {r['size']} | {r['quality']} | {r['attempt']} | "
                     f"{'yes' if r['is_regeneration'] else 'no'} | {r['status']} | {r['qa_verdict'] or '-'} | "
                     f"{(r['cost_usd'] or 0):.4f} | {r['cost_basis']} |")
    L += ["", "Per-request detail: `cost_requests.csv`. Prices: `config/pricing.toml`."]
    md = out_dir / "cost_report.md"
    md.write_text("\n".join(L) + "\n", encoding="utf-8")
    with open(out_dir / "cost_requests.csv", "w", newline="", encoding="utf-8") as fh:
        cols = ["id", "started_at", "stage", "task", "kind", "model", "response_model", "slide", "status", "usage_source",
                "cost_class", "pricing_status", "input_tokens",
                "cached_input_tokens", "t_out", "reasoning_tokens", "n_images", "size", "quality", "attempt",
                "is_regeneration", "qa_verdict", "duration_s", "cost_usd", "cost_basis", "pricing_verified"]
        w = csv.writer(fh)
        w.writerow([c if c != "t_out" else "output_tokens" for c in cols])
        for r in data["requests"]:
            w.writerow([r.get(c) for c in cols])
    with open(out_dir / "cost_summary.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(list(S))
        w.writerow(list(S.values()))
    return {"md": str(md), "csv": str(out_dir / "cost_requests.csv"), **data}


def compare_runs(db: CostDB, out_csv: Path | None = None) -> list[dict]:
    rows = db.query("SELECT * FROM presentation_summaries ORDER BY generated_at")
    if out_csv and rows:
        with open(out_csv, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    return rows
