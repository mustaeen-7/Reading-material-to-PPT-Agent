"""Quality report (Markdown + JSON)."""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path


def accepted_section(out_dir: Path, issues: list[dict]) -> list[str]:
    """Warnings a person (or the orchestrator on the person's instruction) reviewed and accepted, with the reason.
    Kept in 07_qa/accepted_warnings.json so the decision survives re-rendering."""
    acc_f = out_dir.parent / "07_qa" / "accepted_warnings.json"
    accepted = json.loads(acc_f.read_text(encoding="utf-8")) if acc_f.exists() else []
    if not accepted:
        return []
    L = ["", "## Accepted warnings (reviewed, with rationale)", "",
         "| Deck slide | Code | Rationale | Decided by | At |", "|---|---|---|---|---|"]
    for a in accepted:
        still = any(i["slide"] == a.get("slide") and i["code"] == a.get("code") for i in issues)
        L.append(f"| {a.get('slide')} | {a.get('code')}{'' if still else ' (no longer raised)'} | "
                 f"{a.get('rationale', '').replace('|', '/')} | {a.get('by', '').replace('|', '/')} | {a.get('at', '')} |")
    return L


def write_report(out_dir: Path, *, run_info: dict, qa: dict, spec: dict, plan, analysis, doc, tech: dict,
                 iterations: list[dict], usage: dict, contact_sheet: str | None, pptx_path: str,
                 plan_findings: list[dict]) -> tuple[str, str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    status = "PASS" if qa["passed"] else "FAIL"
    issues = qa["issues"]
    by_code = Counter((i["severity"], i["code"]) for i in issues)
    layouts = Counter(s["layout"] for s in spec["slides"])
    content_slides = [s for s in spec["slides"] if s.get("plan_slide")]
    n_illus = sum(1 for s in spec["slides"] if s.get("visual") and "illustration" in Path(s["visual"]["path"]).name)
    n_src_img = sum(1 for s in spec["slides"] if s.get("visual") and s["visual"].get("source"))

    L = [f"# Presentation quality report: {plan.deck_title}", "",
         f"**Overall status: {status}**  ", f"Deck: `{pptx_path}`  ",
         f"Slides: {len(spec['slides'])} ({len(content_slides)} content + bookends)  ",
         f"Render verified in PowerPoint: {'yes' if qa['render_verified'] else 'NO'}  ",
         f"Errors: {qa['errors']} · Warnings: {qa['warnings']} · Info: {qa['infos']}  ",
         f"QA/fix iterations: {len(iterations)}", ""]
    if contact_sheet:
        L += [f"Contact sheet: `{contact_sheet}`", ""]
    L += ["## Input", f"- Source: `{doc.source_path}` ({doc.source_format}); {doc.stats()['words']} words, "
          f"{doc.stats().get('heading', 0)} headings, {doc.stats().get('code', 0)} code blocks, "
          f"{doc.stats().get('table', 0)} tables, {doc.stats().get('image', 0)} images",
          f"- Profile: {run_info['profile']} · Theme: {run_info['theme']}",
          f"- Models: {run_info.get('models')}"]
    for w in doc.warnings:
        L.append(f"- Parser note: {w}")
    L += ["", "## Learning objectives coverage"]
    covered = {lo for s in plan.slides for lo in s.learning_objectives}
    for lo in analysis.learning_objectives:
        slides = [str(s.number + 2) for s in plan.slides if lo.id in s.learning_objectives]
        L.append(f"- {'✅' if lo.id in covered else '❌'} **{lo.id}** {lo.text} — deck slides {', '.join(slides) or 'none'}")
    L += ["", "## Composition", "- Layouts: " + ", ".join(f"{k} ×{v}" for k, v in sorted(layouts.items())),
          f"- Illustrations generated: {n_illus} · Source images reused: {n_src_img}"]
    stages = Counter(s.stage for s in plan.slides)
    L.append("- Teaching stages: " + ", ".join(f"{k} ×{v}" for k, v in stages.items()))

    L += ["", "## Slide-by-slide", "", "| # | Layout | Title | Status | Issues |", "|---|---|---|---|---|"]
    per = {}
    for i in issues:
        per.setdefault(i["slide"], []).append(i)
    for s in spec["slides"]:
        st = qa["slide_status"].get(s["number"]) or qa["slide_status"].get(str(s["number"]), "pass")
        its = [i for i in per.get(s["number"], []) if i["severity"] != "info"]
        txt = "; ".join(f"{i['severity'][0].upper()}:{i['code']}" for i in its) or "-"
        icon = {"pass": "✅", "warn": "⚠️", "fail": "❌"}[st]
        L.append(f"| {s['number']} | {s['layout']} | {s['title'] or '-'} | {icon} {st} | {txt} |")

    L += accepted_section(out_dir, issues)

    L += ["", "## Issues"]
    if not issues:
        L.append("None.")
    for sev in ("error", "warning", "info"):
        group = [i for i in issues if i["severity"] == sev]
        if group:
            L += ["", f"### {sev.title()}s ({len(group)})"]
            for i in group:
                L.append(f"- slide {i['slide'] or '-'} · `{i['code']}` ({i['source']}): {i['message']}")

    L += ["", "## Grounding and technical validation",
          "- Code on slides is taken verbatim from the reading material by block id unless listed below as supplementary.",
          "- Values with units, GPIO numbers, inline identifiers and terminal lines were checked against the material."]
    sup = [s for s in plan.slides if s.supplementary]
    if sup:
        L += ["", "**Supplementary explanations (not in the reading material):**"]
        L += [f"- deck slide {s.number + 2} ({s.title}): {s.supplementary}" for s in sup]
    if tech.get("source_code"):
        L += ["", "**Syntax notes on code in the reading material itself:**"]
        L += [f"- {c['block']} ({c['language']}): {'; '.join(c['issues'])} — {c['note']}" for c in tech["source_code"]]
    if analysis.gaps:
        L += ["", "**Gaps flagged in the reading material:**"] + [f"- {g.description}" for g in analysis.gaps]
    if analysis.conflicts:
        L += ["", "**Conflicts / inconsistencies in the material:**"] + [f"- {c.description}" for c in analysis.conflicts]
    L += ["", "## Requires practical verification",
          "Nothing in this deck was executed on hardware or in a simulator by the generator."]
    for p in tech.get("practical", []):
        L.append(f"- deck slide {p['slide'] + 2}: {p['title']} ({p['layout']}) — {p['status']}")
    if plan_findings:
        L += ["", "## Plan validation findings (at approval time)"]
        L += [f"- [{f['severity']}] {('slide ' + str(f['slide']) + ': ') if f.get('slide') else ''}{f['message']}" for f in plan_findings]
    if iterations:
        L += ["", "## QA iterations"]
        for k, it in enumerate(iterations, 1):
            L.append(f"- Iteration {k}: {it['errors']} errors, {it['warnings']} warnings; fixed slides: {it.get('fixed') or '-'}")
    L += ["", "## Usage", "- " + ", ".join(f"{k}: {v}" for k, v in usage.items())]
    md = "\n".join(L) + "\n"
    md_path = out_dir / "quality_report.md"
    md_path.write_text(md, encoding="utf-8")
    js_path = out_dir / "quality_report.json"
    js_path.write_text(json.dumps({"status": status, "run": run_info, "qa": qa, "iterations": iterations,
                                   "usage": usage, "technical": tech, "issue_counts": {f"{a}:{b}": c for (a, b), c in by_code.items()},
                                   "pptx": pptx_path, "contact_sheet": contact_sheet}, indent=1, default=str), encoding="utf-8")
    return str(md_path), str(js_path)
