"""Prepare several approved runs in parallel: slide content + illustrations (LLM/image stages only, no rendering).

PowerPoint rendering is single-instance, so `python -m ppt_agent generate <run>` is run afterwards one run at a time;
it then reuses the content (LLM cache) and the saved illustrations.

Usage: python tools/prepare_units.py RUN [RUN ...] --approved-by "who / on what basis"
"""
from __future__ import annotations

import argparse
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ppt_agent.config import RUNS_DIR  # noqa: E402
from ppt_agent.pipeline import Run  # noqa: E402


def prepare(run_id: str, approved_by: str) -> str:
    run = Run(RUNS_DIR / run_id)
    run.approve(by=approved_by)
    run.generate_content()
    illus = run.visuals(regenerate=True)
    return f"{run_id}: {len(run.contents())} slides of content, {len(illus)} illustrations"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--approved-by", required=True)
    a = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    with ThreadPoolExecutor(max_workers=len(a.runs)) as ex:
        for line in ex.map(lambda r: prepare(r, a.approved_by), a.runs):
            print(line, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
