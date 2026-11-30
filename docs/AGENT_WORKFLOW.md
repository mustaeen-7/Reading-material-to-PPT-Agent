# Agent-owned planning workflow

The presentation agent makes the planning decisions. Claude Code, or any other orchestrator, runs the agent's
commands and presents the checkpoints. A person makes the approvals.

Every artifact records who produced it, in the run's or module's `provenance.jsonl`.

## Who does what

| Step | Done by | Command | Output |
|---|---|---|---|
| 1. Module and unit planning: units, boundaries, objectives, durations with reasons, segments, theory/hands-on split, prerequisites, dependencies, syllabus coverage, gaps | **agent model** (`propose_session`) | `propose-session <module> --profile P --readings … --syllabus … --context … --previous-runs …` | `runs/_modules/<module>/proposal/proposal.md` |
| 2. Fix structural errors in the proposal (one automatic pass) | agent model (`revise_proposal`) | automatic | proposal version 2 |
| 3. Reviewer feedback on the proposal | person, then the agent model | `revise-proposal <module> --feedback "…"` | next version; the earlier approval is cleared |
| 4. **Approve the proposal** | **person** | `approve-proposal <module> --by NAME` | `approval.json` (proposal hash) |
| 5. Session specifications | agent, deterministic | `make-sessions <module>` | `sessions/unitN_session.toml` with a `[provenance]` table; refused without step 4 |
| 6. Analysis, slide plan | agent model | `new --session …/unitN_session.toml --profile P --run-id ID` | `03_plan/slide_plan.json` |
| 7. Review, then revision answering **every finding**, then **second review of the revised plan** | agent model | `review-cycle <run>` (or `new … --review-cycle`) | `03_plan/reviews/`, `review_checkpoint.md` |
| 8. **Approve the plan** | **person** | `approve <run> --by NAME` | refused if only an earlier plan version was reviewed (unless `--accept-unreviewed`) |
| 9. Content, visuals, render, QA | agent | `generate <run>` | deck, reports |
| Corrections | person or orchestrator, through agent commands | `edit-content`, `add-note`, `set-timing-review`, `revise-slides`, `reload-plan --actor … --reason …` | recorded with the editor's role |

## Reading review and update (bringing readings in line with final decks)

| Stage | Done by | Command | Output (`runs/_reading_reviews/<id>/`) |
|---|---|---|---|
| Inputs | agent, deterministic | `review-readings <id> --profile P --runs R1.. --decks D1.. [--readings ..] --syllabus .. --references ..` | Copies of the original readings; deck text and speaker notes extracted from the final PPTX files; correction records from the runs, numbered as in the deck; the earlier agent analysis |
| A + B. Compare and propose | **agent model** (`reading_compare`, one call per unit) | same command | `proposal/proposal.md`: findings with IDs (`U<n>-F<k>`), section, deck slides, current text, change, reason, exact edit, evidence, confidence, uncertainty and subject-matter-review flag. Differences that are only simplifications are recorded as `no_change` |
| Automated checks | agent, deterministic | automatic | The anchor must occur exactly once in the reading, the slide numbers must exist, and evidence quotes are checked against the deck. Findings that fail are **blocked** from approval |
| Revise one unit | agent model (`reading_revise`) | `revise-reading-review <id> --unit N --feedback "…"` | Next version of that unit's findings |
| C. **Approve** | **person** | `approve-reading-changes <id> --by NAME (--all | --findings IDs) [--reject IDs]` | `approval.json` |
| D. Apply | agent, deterministic | `apply-reading-changes <id>` | `updated/` copies with exactly the approved edits; `changes/`. Refused if the proposal or an original changed after approval |
| E. Validate | agent, deterministic + agent model (`reading_alignment`) | `validate-reading-update <id>` | Each approved edit present; static ROS 2 Humble syntax check of commands (**not executed**); originals unchanged; updated reading re-compared with the deck |
| Package | agent, deterministic | `export-reading-review <id> --to deliverables/moduleN/readings` | Updated readings only, named after their final decks, in the module's readings folder. `CHANGELOG.md`, `ALIGNMENT_REPORT.md`, `UNRESOLVED.md`, `PROVENANCE.md` stay in `runs/_reading_reviews/<id>/export/`. Never written over an original |

## Provenance

Each line of `provenance.jsonl` records:

- `artifact` and its `sha256`, plus `previous_sha256`;
- `action`: one of created, modified, revalidated or failed;
- `producer`: one of `agent-model`, `agent-deterministic`, `human` or `orchestrator`;
- `operation`;
- `invoked_by`;
- `request_ids`: the model requests, with cost-database id and API response id;
- `inputs`: every input file with its hash, including prompts and validator code.

**Re-checking an unchanged plan.** `reload-plan` on an unchanged plan is recorded as `revalidated`. No new version is created and an existing approval is kept.

**Editing a plan.** A plan that differs from the last agent-recorded version needs `--actor human|orchestrator` and `--reason`. The change is recorded under that producer and the approval is cleared.

**Reviewing provenance.** `provenance <run|module>` prints the manifest. It also lists *inputs that changed after use*, for example a prompt edited after a plan was made.

## Findings and the review checkpoint

**Finding IDs.** Every review finding gets a deterministic ID:

- `R<round>-S<n>` for a sequence finding;
- `R<round>-P<slide>-<k>` for a slide finding;
- `R<round>-T<slide>` for a transition finding;
- `R<round>-A<slide>` for an activity finding;
- `R<round>-N<slide>` for a title finding.

**Revision responses.** The revision must return a response for each finding: addressed, partially addressed or not addressed, with the changed slides or the reason. Code then builds the ledger. A finding with no response is reported as `no_response`, and responses to IDs that were never raised are listed separately.

**The checkpoint.** `review_checkpoint.md` shows:

- each review round's findings;
- the responses;
- the second review of the revised plan;
- the issues that remain for the person approving.

A plan whose earlier version was reviewed is shown as **not reviewed**.

## Human decisions and authorisations

**Who counts as the orchestrator.** Claude Code's project settings set `PPT_AGENT_ACTOR=orchestrator` for every command it runs. With that set, `approve`, `approve-proposal` and `approve-reading-changes` are refused unless the user's instruction is quoted (below) or a person granted an authorisation.

**How a person approves.**
- **Run the command yourself.** Use a terminal outside Claude Code, where the variable is unset.
- **Or grant a time-limited authorisation.** Add it to `.claude/ppt_agent_authorisations.json`, which only a person edits:

```json
{"authorisations": [
  {"operation": "approve-proposal", "target": "ros2_m5", "granted_by": "Your Name",
   "reason": "approved after review on 2026-11-21", "expires": "2026-11-22T00:00"},
  {"operation": "edit", "target": "runs/ros2_m5_u2/04_content/slide_07.json", "granted_by": "Your Name",
   "reason": "typo fix requested in review", "expires": "2026-11-22T00:00"}
]}
```

### Approvals executed on the user's instruction

The user can tell Claude Code to run the approval commands (decided 2026-11-20). Claude Code then passes the user's
words verbatim with `--instruction "..."` (or `--instruction-file F`). The approval record stores the quote with
`decided_by: "user instruction (executed by orchestrator)"`, and the guard logs an `instructed_approval` event. The
quote is supplied by the orchestrator; check it against the conversation if in doubt.

Instruction-based approvals have stricter gates than a person's approval:

| Decision | Allowed on an instruction only when |
|---|---|
| `approve <run>` (slide plan) | the **current** plan version was reviewed, no high-priority review finding is open on it, and there are no validation errors. `--accept-unreviewed` is refused. |
| `approve-proposal <module>` | the proposal has no validation errors (as for a person) |
| `approve-reading-changes <review>` | as for a person, but `--sme-resolved` is refused: subject-matter findings stay with the person |

### Unattended-run policy

When the user leaves a run unattended, small problems must not stop the work, and the guardrails still hold.

**Keep going, recording the issue for the final report:**
- transient API errors (retried);
- medium- or low-priority review findings left open after the review cycle;
- render or QA warnings.

**Repair through the agent, with bounded attempts:**
- A high-priority finding still open after the review cycle gets up to two more agent revise-and-review rounds. If it is still open, that unit's plan is not approved. The other units continue, and the unit is reported.
- A QA or render error on slides is sent to the agent for targeted regeneration, at most twice. If it still fails, the deck is not marked final and is reported.

**Stop and report:**
- quota or spend-limit errors;
- a missing essential input;
- anything that would need content written by Claude Code;
- subject-matter decisions.

**Never:**
- hand-write or patch agent content;
- bypass QA gates;
- use `--accept-unreviewed`;
- resolve subject-matter findings;
- modify the final Module 4 decks or the original readings;
- start a module the user has not asked for.

## Slide coherence check (render QA)

Inside the render-and-QA fix loop, a vision model reviews each rendered content slide together with the text it was
built from and its speaker notes (`prompts/vision_review.md`), in addition to the layout checks:

| Kind | Meaning | Severity |
|---|---|---|
| `vision_missing_referent` | the slide asks students to use something it does not show (a diagram, arrows, worksheet rows, letter labels, a plot, an "evidence sheet") | error: the slide is regenerated with the finding as feedback |
| `vision_legend_mismatch` | a legend, key or label contradicts the drawing or the slide text | error: regenerated |
| `vision_notes_mismatch` | the speaker notes describe a visual that is not drawn | warning (reported; passed to any regeneration) |

After the first pass only regenerated slides are reviewed again. The fix loop is bounded (`qa.max_fix_iterations`).
Technical correctness of diagrams is still checked by the deck review and the human, not by this check.

## Deliverables layout

`deliverables/moduleN/` holds only the module's decks (`ModuleN_UnitK_<Title>.pptx`) and `readings/`
(`Unit_K_<Title>.md`, named after the decks). Files are updated in place; no version folders. Supporting files
(timing guides, QA reports, contact sheets, validation, change logs) stay in `runs/` (per run, per review, or
`runs/_module_reports/moduleN/` via `tools/collect_deliverables.py`).

## Claude Code guard hook

`.claude/settings.json` runs `tools/claude_guard.py` before and after every Write, Edit, Bash and PowerShell call.

**Before the call (`pre`)** it blocks direct writes to:
- `runs/*/03_plan`, `runs/*/04_content`, `runs/*/input`;
- `run.json` and `provenance.jsonl`;
- `runs/_modules/**`, `runs/_reading_reviews/**` and `runs/_changelog/**`;
- the original readings (`benchmarks/*/Unit_*.md`) and the final decks (`deliverables/*/*.pptx`);
- the authorisation file.

It also blocks orchestrator approval commands.

**What it lets through:**
- the agent's own commands (`python -m ppt_agent …`);
- reads, and copies out of those folders;
- edits a person has authorised.

**After the call (`post`)** it logs any change to prompts, profiles, settings, or the planning and validation code in `runs/_changelog/orchestrator_changes.jsonl`. Each entry has a timestamp, the file's new hash, and the runs and modules whose provenance lists that file as an input.

### Limits

**Shell detection is heuristic.** It recognises redirections, delete/copy/move and in-place edit verbs, and in-line Python writes. This is a guardrail against accidental bypass, not a security boundary. If the hook itself fails, it lets the call through and shows a warning.

**The actor variable is a declaration, not authentication.** It separates commands Claude Code runs from a person's own terminal. It does not prove identity.

**The agent's code and prompts were written by Claude Code.** Ownership here means that planning decisions come from the agent's model calls under recorded inputs. It does not mean the agent was built independently.

**Some edits predate the hook.** The hook was installed on 2026-11-20 at about 15:05. Earlier edits in that session to `prompts/revise_plan.md` and the new `prompts/propose_session.md` and `prompts/revise_proposal.md` are not in the changelog. They are part of this change set, and no run used the earlier versions with provenance.

## Tests

`tests/test_agent_ownership.py` covers:

- provenance of model and deterministic artifacts;
- revalidation versus edit;
- missing and unresolved findings;
- the second review and the approval gate;
- orchestrator approval refusal and human authorisation;
- the proposal stage, including one automatic correction and unknown or unassigned readings;
- approval before session specifications, and session origin verification, including tampering;
- the hook's deny, allow and authorisation behaviour, and the changelog with affected runs;
- failures with no fallback content;
- the absence of any Claude code path.
