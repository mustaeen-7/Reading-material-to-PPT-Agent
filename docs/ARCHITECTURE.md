# Architecture

Reading material (DOCX / Markdown / PDF) → reviewed slide plan → editable, QA-verified PPTX.

```
input ──► input_parser ──► document_analyzer ──► slide_planner ──► pedagogical_validator
          (blocks+ids)     (LLM: objectives,     (LLM: structured    (deterministic checks)
                            concepts, gaps)       slide plan)               │
                                                                  HUMAN REVIEW / APPROVAL GATE
                                                                   (plan hash; edits re-gate)
                                                                            │
   presentation_exporter ◄── report ◄── quality_checker ◄── slide_renderer ◄── ppt_renderer ◄── render_spec ◄── content_generator
   (PASS-gated export)       (md/json)  (overflow, overlap,  (PowerPoint COM:   (Node/PptxGenJS   (verbatim code,  (LLM, per slide,
                                         fonts, numbering,     PNG + real text    layouts +         images, notes)   layout schema)
                                         duplicates, vision)   bounds)            components)            ▲
                                              │                                                           │
                                              └──────── auto-fix loop: condense failing slides ──────────┘
                                                                     visual_generator (Images API) + technical_validator (grounding)
```

## Design principles
1. **Grounding by construction.** The parser assigns every block a stable id (`B0042`). Analysis,
   plan and content must cite ids; unknown ids are stripped and reported. Code on slides is copied
   **verbatim from source blocks by id** (the model chooses a block and line range; it never retypes
   code). Numbers-with-units, GPIO numbers, inline identifiers and terminal lines are checked against
   the material. Additions are declared in `supplementary` and surfaced in notes and the report.
2. **Content is decided before rendering.** Python produces `render_spec.json`; the Node renderer only
   lays it out. Layout logic never calls a model.
3. **PowerPoint is the ground truth for QA.** Slides are exported through PowerPoint COM and every
   text frame's laid-out bounds are measured, so overflow detection is exact rather than estimated.
4. **Everything editable.** All text, code, tables, diagrams and callouts are native PowerPoint
   objects. Only illustrations are images, and they are generated without text.
5. **Stages are persisted** in `runs/<id>/` so the plan can be reviewed/edited, single slides can be
   regenerated, and reruns are reproducible (LLM responses are cached by prompt hash).

## Modules (`ppt_agent/`)
| Module | Responsibility |
|---|---|
| `input_parser/` | DOCX (structured, markdown-in-DOCX, pasted web content), Markdown, PDF → `Document` blocks; fetches/extracts images |
| `document.py` | Block/Document model, prompt serialisation with ids |
| `document_analyzer.py` | Deterministic inventory + LLM analysis (objectives, prerequisites, sections, concepts with dependencies, examples, activities, visual references, repeats, conflicts, gaps) |
| `slide_planner.py` | LLM slide plan (layout, stage, objectives, key points, explanation, visual, code ids, notes, sources, supplementary, transition), plan revision with reviewer feedback, Markdown rendering for review |
| `pedagogical_validator.py` | Objective/concept coverage, prerequisite order, layout variety, recap/knowledge checks, grounding, duplicate titles, image budget |
| `content_generator.py` | Per-slide content with a layout-specific schema (parallel; regenerable per slide) |
| `technical_validator.py` | Code refs, syntax (Python AST; C/C++ structural), value/identifier/terminal grounding, practical-verification list |
| `visual_generator.py` | Budgeted, cached, text-free illustrations (Images API); source images from the material |
| `render_spec.py` | Bookends + content slides, verbatim code, images, speaker notes (sources, answers, verification status) |
| `ppt_renderer.py` → `renderer/` | Node + PptxGenJS: theme, text metrics/fitting, components, 21 layouts |
| `slide_renderer.py` | PowerPoint COM: PNG export + shape/text measurements |
| `quality_checker.py` | Deterministic QA + optional vision review; PASS requires zero errors and a verified render |
| `contact_sheet.py`, `report.py` | Contact sheet, quality report (Markdown + JSON) |
| `pipeline.py`, `__main__.py` | Run directory, stages, approval gate, fix loop, export, CLI |

## Renderer (`renderer/`)
- `src/text.js` — real font advance widths (`fonts/metrics.json`, built from the TTFs by
  `tools/build_assets.py`), word-wrap simulation calibrated against PowerPoint (line height 1.2×,
  0.97 width safety), rich runs (`**bold**`, `` `code` ``), fit-to-box font sizing.
- `src/components.js` — frame (label, title, accent bar, logo, strip, slide number), fitted text,
  panels, pills, icon circles, badges, arrows, callouts, images (contain-fit), syntax-highlighted
  code blocks with line numbers, terminal / Serial Monitor windows, tables.
- `src/layouts/` — `bookends.js` (welcome, module title, section, closing), `teaching.js`
  (objectives, scenario, concept, explanation, predict, recap, knowledge check), `diagrams.js`
  (process, architecture, comparison, table), `technical.js` (code, terminal, activity,
  verification, troubleshooting).
- Every shape is named `role:group:id`; QA uses roles/groups to distinguish intended containment
  from accidental overlap.

## Configuration
- `.env` — `OPENAI_API_KEY`, `OPENAI_MODEL`, `OPENAI_IMAGE_MODEL` (+ optional vision model, reasoning effort).
- `config/settings.toml` — generation limits, image budget/size/quality, QA thresholds.
- `config/profiles/*.toml` — course profiles (audience, environment, technical rules, image style, style guide).
- `config/themes/<id>/theme.json` — colours, tones, fonts, sizes, geometry, assets. Changing the theme restyles every slide.
- `prompts/*.md` — all prompts, editable without code changes.

## Platform notes
Render verification uses PowerPoint via COM (Windows + Office). Without it the deck is still
generated, but the report marks it as not render-verified and the deck cannot PASS.
