# Reading Material → PowerPoint Generation Agent

Turns educational reading material (DOCX, Markdown, PDF) into a beginner-friendly, editable,
QA-verified PowerPoint in the house style of the Applied IoT / ROS2 Essentials courses.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the design, [docs/VISUAL_STYLE.md](docs/VISUAL_STYLE.md) for the illustration style and
[reference_materials/analysis/applied_iot_style_guide.md](reference_materials/analysis/applied_iot_style_guide.md)
for what was learned from the reference decks.

## Setup (Windows)
```powershell
python -m venv .venv; .venv\Scripts\python -m pip install -r requirements.txt
cd renderer; npm install; cd ..
copy .env.example .env   # then fill in OPENAI_API_KEY, OPENAI_MODEL, OPENAI_IMAGE_MODEL
.venv\Scripts\python tools\build_assets.py   # font metrics + icons (needs Montserrat cached by Office)
```
Requirements: Python 3.11+, Node 18+, Microsoft PowerPoint (for slide rendering/QA).

## Workflow
```powershell
# 1-5: parse, analyse, plan
.venv\Scripts\python -m ppt_agent new benchmarks\applied_iot\input_reading_material.docx --profile applied_iot
# 6: review (read runs\<id>\03_plan\slide_plan.md), then approve - or revise with feedback
.venv\Scripts\python -m ppt_agent review <run_id>
.venv\Scripts\python -m ppt_agent revise <run_id> --feedback "Merge slides 6 and 7; add a knowledge check after section 2"
.venv\Scripts\python -m ppt_agent approve <run_id> --by "Your Name"
# 7-10: content, visuals, render, QA + auto-fix, report, contact sheet, export
.venv\Scripts\python -m ppt_agent generate <run_id> --export-to benchmarks\applied_iot\generated_presentation.pptx
# trial: only the first N plan slides (+ bookends), no export
.venv\Scripts\python -m ppt_agent generate <run_id> --limit 10
# regenerate one slide (plan numbering) without redoing the deck
.venv\Scripts\python -m ppt_agent regenerate-slide <run_id> 7 --feedback "Use a comparison instead"
# one-shot (benchmarks)
.venv\Scripts\python -m ppt_agent run <input> --profile applied_iot --auto-approve
```
Profiles: `applied_iot`, `ros2_essentials`, `custom`. Theme: `nxtwave`.

## Images
An **image director** (one LLM call) decides which slides genuinely benefit from an illustration and
writes a brief (category: character / hardware / robotics / concept; subject, scene, technical details,
must-be-visible items, framing). Diagrams are always drawn natively. Prompts are assembled from
`config/image_styles.toml` (deck style, category template, safe margins, accuracy rules, negatives) and
the profile's recurring-character bible. Every image passes **image QA** before insertion:
deterministic checks (size, aspect, subject touching edges, sharpness, background) + a vision check
(subject match, cropping, embedded text, misleading technical details, style consistency). Failures are
regenerated with a concrete correction, at most `max_regenerations` times, then flagged for human review.
`generate <run> --regenerate-images` re-runs this stage only.

## Cost tracking
Every API request (success, failure, cache hit) is recorded in `runs/costs.sqlite`
(tables: model_pricing, generation_runs, stage_timings, api_requests, text_usage, image_requests,
image_regenerations view, presentation_summaries). Prices live only in `config/pricing.toml`
(by model and effective date, each marked `verified` or `placeholder` with its source URL). Reports split cost into data-quality classes: A = API-reported usage x verified price ("calculated", never "exact" - the OpenAI dashboard is the invoice), B = placeholder price, C = reconstructed history, D = estimated usage, E = unpriced.
```powershell
.venv\Scripts\python -m ppt_agent cost <run_id>             # report/cost_report.md + cost_requests.csv + cost_summary.csv
.venv\Scripts\python -m ppt_agent costs --csv runs\cost_comparison.csv   # compare presentations
```

## Outputs (per run, `runs/<run_id>/`)
`03_plan/slide_plan.md` (review document) · `06_render/deck.pptx` · `07_qa/contact_sheet.png` ·
`07_qa/png/slide_NN.png` · `report/quality_report.md` · `output/<name>.pptx`
(`_NEEDS_REVIEW` suffix if QA failed).

## Tests
```powershell
.venv\Scripts\python -m pytest tests -q
```
Includes parser tests on both benchmark DOCX files, QA unit tests, renderer + PowerPoint
integration tests (deliberate overflow must be caught), and a full pipeline run with a fake LLM.
`python tools\render_fixture.py` renders every layout for visual inspection.

## Troubleshooting
- **Rendering/QA suddenly very slow:** a leftover background `POWERPNT.EXE` (from an interrupted run) can stall
  automation. Close PowerPoint (Task Manager → PowerPoint) and rerun.
