"""Collect the decks of several runs into the module's deliverables folder (decks only), and their supporting files
(instructor timing guide, QA report, contact sheet, an index README.md with QA status, timing, cost and the items that
need human verification) into runs/_module_reports/<module>/, so deliverables hold only decks and readings.

Usage: python tools/collect_deliverables.py deliverables/moduleN RUN [RUN ...]
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ppt_agent.config import RUNS_DIR  # noqa: E402
from ppt_agent.schemas import SlidePlan  # noqa: E402

REVIEW_CODES = {"image_needs_review", "unverified_identifier"}


def main() -> int:
    decks = Path(sys.argv[1])
    decks.mkdir(parents=True, exist_ok=True)
    out = RUNS_DIR / "_module_reports" / decks.name           # supporting files, outside deliverables
    out.mkdir(parents=True, exist_ok=True)
    module = decks.name[:1].upper() + decks.name[1:]           # module4 -> Module4
    rows, human = [], []
    # automated flags inspected and kept during validation: {"Unit1:8:image_needs_review": "reason"} (deck slide numbers)
    reviewed_f = out / "human_reviewed.json"
    reviewed = json.loads(reviewed_f.read_text(encoding="utf-8")) if reviewed_f.exists() else {}
    accepted = []
    for rid in sys.argv[2:]:
        r = RUNS_DIR / rid
        state = json.loads((r / "run.json").read_text(encoding="utf-8"))
        session = state.get("session") or {}
        unit = (session.get("unit") or rid).split(" - ")[0].replace(" ", "")
        plan = SlidePlan.model_validate_json((r / "03_plan" / "slide_plan.json").read_text(encoding="utf-8"))
        qa = json.loads((r / "07_qa" / "qa.json").read_text(encoding="utf-8"))
        stem = f"{module}_{unit}_{session.get('title', plan.deck_title).replace(' ', '_')}"
        deck = r / "06_render" / "deck.pptx"
        shutil.copy2(deck, decks / f"{stem}.pptx")
        shutil.copy2(r / "03_plan" / "instructor_timing_guide.md", out / f"{stem}_instructor_timing_guide.md")
        shutil.copy2(r / "report" / "quality_report.md", out / f"{stem}_quality_report.md")
        if (r / "07_qa" / "contact_sheet.png").exists():
            shutil.copy2(r / "07_qa" / "contact_sheet.png", out / f"{stem}_contact_sheet.png")
        cost = ""
        cr = r / "report" / "cost_summary.csv"
        if cr.exists():
            lines = cr.read_text(encoding="utf-8").splitlines()
            cost = lines[-1] if len(lines) > 1 else ""
        status = "PASS" if qa.get("errors", 1) == 0 else f"FAIL ({qa['errors']} errors)"
        rows.append(f"| {session.get('unit', rid)} | {session.get('title', plan.deck_title)} | {len(plan.slides)} + 3 | "
                    f"{sum(s.duration_minutes or 0 for s in plan.slides):g} | {status} | {qa.get('warnings', 0)} | `{stem}.pptx` |")
        for i in qa["issues"]:
            if i["code"] in REVIEW_CODES or (i["severity"] == "error"):
                key = f"{unit}:{i.get('slide')}:{i['code']}"
                if key in reviewed:
                    accepted.append(f"- **{unit}, slide {i.get('slide')}** ({i['code']}): inspected, kept - {reviewed[key]}")
                else:
                    human.append(f"- **{unit}, slide {i.get('slide')}** ({i['code']}): {i['message']}")
    report = next(iter(sorted(out.glob("*FINAL_VALIDATION_REPORT*.md"))), None)
    L = [f"# {module} deliverables", "", f"Decks: `{decks.as_posix()}`", "",
         *([f"**Final validation report:** [{report.name}]({report.name}) - cross-unit coverage, corrections, "
            "commands executed vs still needing classroom validation, timing concerns and final status per unit.", ""]
           if report else []),
         "| Unit | Title | Slides (content + welcome/title/closing) | Minutes | QA | Warnings | Deck |",
         "|---|---|---|---:|---|---:|---|", *rows, "",
         "Each deck has an instructor timing guide (`*_instructor_timing_guide.md`), a QA/rendering report "
         "(`*_quality_report.md`) and a contact sheet of every rendered slide.", "",
         *([(out / "human_verification.md").read_text(encoding="utf-8").strip(), ""]
           if (out / "human_verification.md").exists() else []),
         "## Open automated QA flags", ""] + (human or ["None open (inspected flags are listed below)."])
    if accepted:
        L += ["", "## Automated flags inspected during final validation (by Claude, not yet by a person)", ""] + accepted
    (out / "README.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print(out / "README.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
