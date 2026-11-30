"""Per-slide content generation: approved plan entry -> layout-specific structured content."""
from __future__ import annotations

import json
import logging
from concurrent.futures import ThreadPoolExecutor
from string import Template

from pydantic import BaseModel

from ppt_agent.config import Profile, load_prompt
from ppt_agent.document import Document
from ppt_agent.schemas import CONTENT_MODELS, LAYOUT_GUIDE, PlannedSlide, SlidePlan

log = logging.getLogger("ppt_agent.content")

LAYOUT_EXTRA = {
    "code": "Pick ONE code block. If it is longer than ~16 lines, show only the relevant line range. "
            "Annotation line numbers are relative to the SHOWN range (first shown line = 1).",
    "predict": "Reference a code block (and line range) when the prediction is about code; otherwise use `context`.",
    "terminal": "Copy commands/output lines exactly as they appear in the material. Use window_title "
                "'Serial Monitor' for microcontroller serial output and 'Terminal' for shell commands. For learner "
                "practicals: put ONLY the commands to execute in `lines`; put the reading's documented expected results "
                "in `expectations` (phrased as expectations to verify locally); use `illustrative_output` ONLY for an "
                "output sample the reading itself labels illustrative (copied verbatim, cite its block id); never invent "
                "output.",
    "table": "Prefer the source table's rows; you may shorten cells but must not change values.",
    "architecture": "Use 3-7 nodes and at most 7 edges. tier = column (0 = left). Edges follow the real data/signal "
                    "flow and connect nodes in the same or neighbouring columns only (an edge that skips a column is "
                    "drawn straight through the boxes in between). Node labels of one or two short words, no "
                    "sublabel unless it is one short word; edge labels of one or two words, and only where the arrow's "
                    "meaning is not obvious. If the idea needs more boxes or arrows, show the core flow here and "
                    "move the rest to the speaker notes or the next slide.",
    "process": "Use 3-6 steps. Choose tones that carry meaning (e.g. green = HIGH/success, red = LOW/error).",
    "comparison": "Columns must be parallel (same kind of points in the same order).",
    "quiz": "Write ONLY the quiz slide: title 'Quiz Time!', quiz_name 'Classroom Quiz A' or 'Classroom Quiz B' (A if "
            "the plan slide's part is 1, B if 2) and `covers` = exactly the plan slide's quiz_covers. No questions.",
    "knowledge_check": "Exactly one correct option; distractors must be plausible beginner misconceptions.",
    "activity": "Steps come from the material's practical; keep the material's pin numbers and part names.",
    "diagram": "Fill ONLY the specification matching diagram_kind (others null); every kind except loop_closure "
               "REQUIRES its specification. For a conceptual revisit/correction with no numbers in the reading use "
               "diagram_kind loop_closure (all specifications null). Use the reading's exact values for "
               "beam_geometry (distance, angle, robot pose, heading, sensor offset) and drift (distance, heading error); "
               "the result is computed for you - do not state computed numbers in notes unless they are in the reading. "
               "frame_chain: use the reading's frame names and providers. occupancy_grid: a small, clear teaching grid "
               "(robot left of centre facing +x, one wall a few cells ahead, 3-7 beams). Notes: <= 3, short.",
}


def _numbered(code: str) -> str:
    return "\n".join(f"{i + 1:>3}| {ln}" for i, ln in enumerate(code.splitlines()))


def source_context(doc: Document, s: PlannedSlide) -> str:
    ids = list(dict.fromkeys(s.source_refs + s.code_block_ids + ([s.visual.source_image_block] if s.visual.source_image_block else [])))
    parts = []
    for bid in ids:
        b = doc.block(bid)
        if b is None:
            continue
        if b.type == "code":
            parts.append(f"[{b.id}] CODE ({b.language or 'text'}), line numbers shown for reference only:\n{_numbered(b.text)}")
        elif b.type == "image":
            parts.append(f"[{b.id}] IMAGE available: {b.alt or ''}")
        else:
            parts.append(f"[{b.id}] {b.plain()}")
    return "\n\n".join(parts) or "(no source blocks cited)"


def _neighbours(plan: SlidePlan, idx: int) -> str:
    taught = [f"{t.term} ({t.meaning})" for n in plan.slides[:idx] for t in n.new_terms]
    out = ["Terms already taught on earlier slides (you may use these): " + ("; ".join(taught) or "(none yet)")]
    here = [t.term for t in plan.slides[idx].new_terms]
    out.append("Terms this slide defines for the first time: " + (", ".join(here) or "(none)"))
    for j in (idx - 1, idx + 1):
        if 0 <= j < len(plan.slides):
            n = plan.slides[j]
            out.append(f"{'Previous' if j < idx else 'Next'}: {n.number}. {n.title} ({n.layout}) - "
                       + "; ".join(n.key_points[:3]))
    return "\n".join(out) or "(none)"


def generate_one(plan: SlidePlan, idx: int, doc: Document, profile: Profile, llm, feedback: str | None = None,
                 salt: str = "", objective_labels: dict[str, str] | None = None) -> BaseModel:
    s = plan.slides[idx]
    model = CONTENT_MODELS[s.layout]
    if s.layout == "section":
        return model(title=s.title, subtitle=None, speaker_notes=s.speaker_notes)
    if s.layout == "quiz":
        # the quiz slide is fully determined by the approved plan: no model call, no quiz questions
        earlier = sum(1 for x in plan.slides[:idx] if x.layout == "quiz")
        letter = "A" if (s.part == 1 or (s.part is None and earlier == 0)) else "B"
        labels = {k.upper(): v for k, v in (objective_labels or {}).items()}
        # quiz_covers holds objective ids; the visible text is the objective's label (so ids and labels cannot disagree)
        covers = [labels.get(c.strip().upper(), c.strip()) for c in s.quiz_covers if c.strip()]
        remember = f"Think back to what you learned in Part {1 if letter == 'A' else 2}."
        return model(title="Quiz Time!", quiz_name=f"Classroom Quiz {letter}", covers=covers, remember=remember,
                     speaker_notes=s.speaker_notes or "Quiz covers: " + ", ".join(covers))
    extra = LAYOUT_EXTRA.get(s.layout, "")
    if feedback:
        extra += f"\n\n## Revision request\n{feedback}"
    prompt = Template(load_prompt("slide_content")).safe_substitute(
        profile=profile.prompt_block(),
        layout=s.layout,
        layout_guide=LAYOUT_GUIDE[s.layout],
        extra=extra,
        slide_plan=s.model_dump_json(indent=1),
        neighbours=_neighbours(plan, idx),
        sources=source_context(doc, s),
        golden_example=load_prompt("golden_example"),
    )
    out = llm.structured(task=f"content_s{s.number:02d}_{s.layout}", system=load_prompt("system"), user=prompt,
                         schema=model, salt=salt)
    if s.layout == "diagram":
        from ppt_agent.diagram_engine import compute
        if compute(out) is None:
            log.info("slide %s: diagram spec missing for kind %s; retrying once", s.number, out.diagram_kind)
            prompt += (f"\n\n## Correction\nYour previous answer chose diagram_kind '{out.diagram_kind}' but left its "
                       "specification null. Provide the matching specification, or use loop_closure for a purely "
                       "conceptual revisit/correction.")
            out = llm.structured(task=f"content_s{s.number:02d}_{s.layout}", system=load_prompt("system"),
                                 user=prompt, schema=model, salt=salt + "spec-retry")
    return out


def generate_all(plan: SlidePlan, doc: Document, profile: Profile, llm, max_workers: int = 6,
                 only: list[int] | None = None, objective_labels: dict[str, str] | None = None) -> dict[int, BaseModel]:
    idxs = [i for i, s in enumerate(plan.slides) if only is None or s.number in only]
    results: dict[int, BaseModel] = {}

    def work(i):
        return plan.slides[i].number, generate_one(plan, i, doc, profile, llm, objective_labels=objective_labels)

    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        for number, content in ex.map(work, idxs):
            results[number] = content
    return results


def load_content(layout: str, path) -> BaseModel:
    return CONTENT_MODELS[layout].model_validate(json.loads(open(path, encoding="utf-8").read()))
