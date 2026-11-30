"""Document analysis: deterministic inventory + LLM analysis (objectives, concepts, ...)."""
from __future__ import annotations

import json
from string import Template

from ppt_agent.beginner_checks import analysis_findings
from ppt_agent.config import Profile, load_prompt
from ppt_agent.document import Document
from ppt_agent.schemas import DocumentAnalysis


def inventory(doc: Document) -> dict:
    """Facts the parser can establish without an LLM."""
    outline = [f"{'  ' * ((b.level or 1) - 1)}{b.id} {b.text}" for b in doc.headings()]
    code = [{"id": b.id, "language": b.language, "lines": b.text.count("\n") + 1,
             "first_line": b.text.splitlines()[0][:70] if b.text else "",
             "section": b.section_path[-1] if b.section_path else ""} for b in doc.by_type("code")]
    tables = [{"id": b.id, "header": b.rows[0] if b.rows else [], "rows": len(b.rows) - 1} for b in doc.by_type("table")]
    images = [{"id": b.id, "alt": b.alt, "available": bool(b.local_path)} for b in doc.by_type("image")]
    callouts: dict[str, list[str]] = {}
    for b in doc.by_type("callout"):
        callouts.setdefault(b.callout_kind or "other", []).append(b.id)
    return {"title": doc.title, "stats": doc.stats(), "outline": outline, "code_blocks": code,
            "tables": tables, "images": images, "callouts": callouts, "parser_warnings": doc.warnings}


def sanitize_refs(refs: list[str], doc: Document, bad: list[str]) -> list[str]:
    valid = {b.id for b in doc.blocks}
    out = []
    for r in refs:
        r = r.strip().strip("[]")
        if r in valid:
            if r not in out:
                out.append(r)
        else:
            bad.append(r)
    return out


def analyze(doc: Document, profile: Profile, llm, settings=None) -> tuple[DocumentAnalysis, list[str]]:
    inv = inventory(doc)
    prompt = Template(load_prompt("analyze")).safe_substitute(
        profile=profile.prompt_block(),
        inventory=json.dumps({k: inv[k] for k in ("outline", "code_blocks", "tables", "images", "callouts")}, indent=1),
        document=doc.to_prompt_text(),
    )
    analysis: DocumentAnalysis = llm.structured(task="analyze", system=load_prompt("system"), user=prompt,
                                                schema=DocumentAnalysis)
    # spec 3.1: too many core topics, or a topic with no objective, sends the analysis back once with a clear message
    problems = [f["message"] for f in analysis_findings(analysis, settings)]
    if problems:
        again = prompt + ("\n\nYour previous analysis was SENT BACK. Fix these problems and return the whole analysis "
                          "again:\n" + "\n".join(f"- {m}" for m in problems[:8]))
        analysis = llm.structured(task="analyze", system=load_prompt("system"), user=again, schema=DocumentAnalysis,
                                  salt="sent-back")
        problems = [f["message"] for f in analysis_findings(analysis, settings)]
    bad: list[str] = []
    for coll in (analysis.learning_objectives, analysis.objectives, analysis.prerequisites, analysis.concepts, analysis.examples,
                 analysis.activities, analysis.visual_references, analysis.repeated_content, analysis.conflicts,
                 analysis.gaps, analysis.sections, analysis.learner_story.steps, analysis.hands_on_gaps):
        for item in coll:
            item.source_refs = sanitize_refs(item.source_refs, doc, bad)
    valid = {b.id for b in doc.blocks}
    kept = []
    for t in analysis.non_learner_blocks:   # a tag on a block that does not exist is dropped
        bid = t.block_id.strip().strip("[]")
        if bid in valid:
            t.block_id = bid
            kept.append(t)
        else:
            bad.append(t.block_id)
    analysis.non_learner_blocks = kept
    known = {c.id for c in analysis.concepts}
    analysis.learner_story.shortening_candidates = [   # only supporting concepts may be shortened
        c for c in analysis.learner_story.shortening_candidates
        if c.concept_id in known and next(x for x in analysis.concepts if x.id == c.concept_id).tier != "core"]
    for ex in analysis.examples:
        ex.code_block_ids = [c for c in sanitize_refs(ex.code_block_ids, doc, bad)
                             if doc.block(c) and doc.block(c).type == "code"]
    warnings = [f"Analysis problem (still present after one retry): {m}" for m in problems]
    warnings += [f"Analysis cited {len(bad)} unknown block id(s): {sorted(set(bad))[:10]}"] if bad else []
    return analysis, warnings
