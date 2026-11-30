"""Module-level planning: the agent proposes the unit structure, durations and segments of a whole module.

  propose-session  inputs (readings, syllabus, context, previous module) -> model -> proposal (+ validation)
  revise-proposal  reviewer feedback -> model -> next proposal version (approval invalidated)
  approve-proposal a person approves one proposal version (hash recorded)
  make-sessions    approved proposal -> one session TOML per unit, with a [provenance] table

runs/_modules/<module_id>/
  module.json                 state
  inputs/                     copies of every input (readings/, syllabus/, context/, previous/)
  proposal/proposal_vN.json   each model output; proposal.json = current; proposal.md; validation.json
  approval.json               human approval of one proposal version
  sessions/unitN_session.toml generated session specs (+ unitN_reading.md when a unit spans several readings)
  provenance.jsonl            manifest of every artifact (see provenance.py)
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import re
import shutil
from pathlib import Path
from string import Template

from ppt_agent.config import CONFIG_DIR, ROOT, RUNS_DIR, Settings, load_profile, load_prompt, load_settings
from ppt_agent.module_schemas import PRACTICAL_KINDS, ModuleProposal, ProposalRevision
from ppt_agent.provenance import Provenance, rel, require_human, sha256

log = logging.getLogger("ppt_agent")
TOL = 0.25


class ModulePlanError(RuntimeError):
    pass


def _now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if hasattr(data, "model_dump_json"):
        path.write_text(data.model_dump_json(indent=1), encoding="utf-8")
    elif isinstance(data, str):
        path.write_text(data, encoding="utf-8")
    else:
        path.write_text(json.dumps(data, indent=1, ensure_ascii=False, default=str), encoding="utf-8")


def modules_dir() -> Path:
    return RUNS_DIR / "_modules"


# ----------------------------------------------------------------------------- input text (deterministic)
def file_text(path: Path) -> str:
    """Readable text of an input file: markdown/text as is, spreadsheets as markdown tables, others via the parser."""
    suf = path.suffix.lower()
    if suf in (".docx", ".pdf"):
        from ppt_agent.input_parser import parse_document
        return parse_document(str(path)).to_prompt_text()
    if suf in (".xlsx", ".xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        out = []
        for ws in wb.worksheets:
            rows = [[("" if c is None else " ".join(str(c).split())) for c in r] for r in ws.iter_rows(values_only=True)]
            rows = [r for r in rows if any(r)]
            if not rows:
                continue
            w = max(len(r) for r in rows)
            out.append(f"### Sheet: {ws.title}\n")
            for i, r in enumerate(rows):
                r = r + [""] * (w - len(r))
                out.append("| " + " | ".join(x.replace("|", "/") for x in r) + " |")
                if i == 0:
                    out.append("|" + "---|" * w)
            out.append("")
        return "\n".join(out)
    return path.read_text(encoding="utf-8", errors="replace")   # markdown, text, scripts, logs, YAML, CSV ...


def outline(text: str) -> list[str]:
    return [ln.strip() for ln in text.splitlines() if re.match(r"^#{1,4}\s", ln)]


def previous_runs_summary(run_ids: list[str]) -> str:
    """Deterministic summary of earlier-module runs: what each unit taught and required (from agent artifacts)."""
    L = []
    for rid in run_ids:
        d = RUNS_DIR / rid
        if not (d / "run.json").exists():
            raise ModulePlanError(f"previous run not found: {rid}")
        st = json.loads((d / "run.json").read_text(encoding="utf-8"))
        s = st.get("session") or {}
        L.append(f"### {s.get('module', '')} / {s.get('unit', rid)}: {s.get('title', '')} ({s.get('target_minutes', '?')} min)")
        an = d / "02_analysis.json"
        if an.exists():
            a = json.loads(an.read_text(encoding="utf-8"))
            L += [f"- Objective: {o['text']}" for o in a.get("learning_objectives", [])]
            L += [f"- Activity: {x['title']} ({x['kind']})" for x in a.get("activities", [])]
        pr = (s.get("practical") or {}).get("prerequisites", [])
        L += [f"- Practical prerequisite: {p}" for p in pr]
        L.append("")
    return "\n".join(L)


# ----------------------------------------------------------------------------- validation (deterministic)
def validate_proposal(p: ModuleProposal, reading_names: list[str]) -> list[dict]:
    out = []
    f = lambda sev, code, msg, unit=None: out.append({"severity": sev, "code": code, "message": msg, "unit": unit})  # noqa: E731
    nums = [u.number for u in p.units]
    if nums != list(range(1, len(p.units) + 1)):
        f("error", "unit_numbering", f"units must be numbered 1..{len(p.units)}; got {nums}")
    used = set()
    for u in p.units:
        seg = sum(s.minutes for s in u.segments)
        if abs(seg - u.recommended_minutes) > TOL:
            f("error", "segment_total", f"segments add up to {seg:g} min, recommended_minutes is {u.recommended_minutes:g}", u.number)
        if abs(u.theory_minutes + u.practical_minutes - u.recommended_minutes) > TOL:
            f("error", "balance_total", f"theory {u.theory_minutes:g} + practical {u.practical_minutes:g} != "
                                        f"{u.recommended_minutes:g} min", u.number)
        prac = sum(s.minutes for s in u.segments if s.kind in PRACTICAL_KINDS)
        if abs(prac - u.practical_minutes) > TOL:
            f("warning", "practical_mismatch", f"practical_minutes {u.practical_minutes:g} but guided_practical/lab "
                                               f"segments total {prac:g}", u.number)
        if any(s.minutes <= 0 for s in u.segments):
            f("error", "segment_minutes", "a segment has no time", u.number)
        if not u.segments:
            f("error", "no_segments", "unit has no segments", u.number)
        if not u.learning_objectives:
            f("warning", "no_objectives", "unit has no learning objectives", u.number)
        if not u.readings:
            f("error", "no_reading", "unit names no reading", u.number)
        for r in u.readings:
            if r.file not in reading_names:
                f("error", "unknown_reading", f"'{r.file}' is not a supplied reading", u.number)
            used.add(r.file)
        if any(d >= u.number for d in u.depends_on_units):
            f("error", "dependency_order", f"depends on a later unit: {u.depends_on_units}", u.number)
    for name in reading_names:
        if name not in used:
            f("error", "reading_unassigned", f"supplied reading '{name}' is not used by any unit")
    unit_set = set(nums)
    for c in p.coverage_matrix:
        bad = [x for x in c.covered_by_units if x not in unit_set]
        if bad:
            f("error", "coverage_unit", f"coverage row '{c.syllabus_item}' names unknown units {bad}")
    if not p.coverage_matrix:
        f("error", "no_coverage", "the coverage matrix is empty")
    mins = {u.recommended_minutes for u in p.units}
    if len(p.units) > 2 and len(mins) == 1:
        f("info", "uniform_durations", f"every unit is {mins.pop():g} min: confirm this follows from the content")
    return out


# ----------------------------------------------------------------------------- markdown (deterministic)
def _c(s) -> str:
    return " ".join(str(s).split()).replace("|", "\\|")


def proposal_md(p: ModuleProposal, findings: list[dict], state: dict, prov: Provenance) -> str:
    total = sum(u.recommended_minutes for u in p.units)
    ap = state.get("approval")
    status = (f"**APPROVED** by {ap['approved_by']} at {ap['approved_at']}" if ap and ap.get("proposal_sha256") ==
              state.get("current_sha256") else "**AWAITING YOUR APPROVAL**: no session specification is generated before approval")
    L = [f"# Module proposal: {p.module_title}", "",
         f"- **Module id:** `{state['module_id']}` · **version:** {state['version']} · **status:** {status}",
         f"- **Produced by:** the agent's `{state.get('last_task', 'propose_session')}` model call "
         f"(request {state.get('last_request', '?')}); this document is rendered from it without changes.",
         f"- **Units:** {len(p.units)} · **total recommended time:** {total:g} min "
         f"({sum(u.theory_minutes for u in p.units):g} theory / {sum(u.practical_minutes for u in p.units):g} hands-on)", "",
         "## Summary", p.summary, "", "## Why this structure", p.structure_rationale, "",
         "## Units and timing", "",
         "| Unit | Title | Readings | Syllabus units | Recommended | Theory / hands-on | Delivery |", "|---|---|---|---|---:|---|---|"]
    for u in p.units:
        rd = "; ".join(r.file + (f" (§ {', '.join(r.sections)})" if r.sections else "") for r in u.readings)
        L.append(f"| {u.number} | {_c(u.title)} | {_c(rd)} | {_c('; '.join(u.syllabus_units))} | {u.recommended_minutes:g} min | "
                 f"{u.theory_minutes:g} / {u.practical_minutes:g} | {_c(u.delivery_format)} |")
    if p.delivery_notes.strip():
        L += ["", f"**Delivery notes:** {p.delivery_notes}"]
    for u in p.units:
        L += ["", f"## Unit {u.number}: {u.title} ({u.recommended_minutes:g} min)", "",
              "**Learning objectives**", ""] + [f"- {o}" for o in u.learning_objectives]
        L += ["", f"**Why {u.recommended_minutes:g} minutes:** {u.duration_reasoning}", "",
              "| # | Segment | Kind | Minutes | Reading sections |", "|---:|---|---|---:|---|"]
        L += [f"| {i} | {_c(s.name)} | {s.kind} | {s.minutes:g} | {_c('; '.join(s.source_sections))} |"
              for i, s in enumerate(u.segments, 1)]
        for label, items in (("Builds on", u.builds_on), ("Depends on units", [str(x) for x in u.depends_on_units]),
                             ("Practical prerequisites", u.practical_prerequisites), ("Before class", u.before_class),
                             ("Fallback", u.fallback), ("Out of scope", u.scope_exclusions),
                             ("Unit rules for the slide planner", u.unit_rules), ("Risks", u.risks)):
            if items:
                L += ["", f"**{label}**", ""] + [f"- {x}" for x in items]
    L += ["", "## Rules for every unit (slide planner)", ""] + [f"- {r}" for r in p.module_rules]
    L += ["", "## Syllabus coverage matrix", "", "| Syllabus item | Source | Units | Coverage | Evidence |", "|---|---|---|---|---|"]
    L += [f"| {_c(c.syllabus_item)} | {_c(c.source)} | {', '.join(map(str, c.covered_by_units)) or '—'} | "
          f"{'**' + c.coverage + '**' if c.coverage != 'full' else c.coverage} | {_c(c.evidence)} |" for c in p.coverage_matrix]
    L += ["", "## Prerequisites and dependencies", "", "| Item | Needed by | Comes from | Status | Risk | Note |", "|---|---|---|---|---|---|"]
    L += [f"| {_c(d.item)} | {', '.join(map(str, d.needed_by_units))} | {_c(d.comes_from)} | {d.status} | "
          f"{'**' + d.risk + '**' if d.risk == 'high' else d.risk} | {_c(d.note)} |" for d in p.dependencies]
    L += ["", "## Missing resources, ambiguities, scope gaps and source errors", ""]
    for kind in ("missing_resource", "scope_gap", "source_error", "ambiguity", "assumption"):
        g = [x for x in p.gaps if x.kind == kind]
        if g:
            L += [f"### {kind.replace('_', ' ').capitalize()}", ""]
            L += [f"- {'**[decision needed]** ' if x.decision_needed else ''}{x.description} "
                  f"(units {', '.join(map(str, x.affects_units)) or '—'}; evidence: {x.evidence})" for x in g]
            L.append("")
    if p.open_questions:
        L += ["## Open questions", ""] + [f"- {q}" for q in p.open_questions] + [""]
    L += ["## Automated validation", ""]
    L += [f"- {x['severity'].upper()} {('unit ' + str(x['unit']) + ': ') if x.get('unit') else ''}{x['message']}"
          for x in findings] or ["- No findings."]
    L += ["", "## Provenance", ""]
    last = prov.latest("proposal/proposal.json")
    if last:
        rq = ", ".join(f"{c.get('task')}#{c.get('request_db_id') or c.get('response_id')}" for c in last["request_ids"]
                       if isinstance(c, dict)) or "none"
        L.append(f"- `proposal/proposal.json`: **{last['producer']}**, `{last['operation']}`, {last['action']} at "
                 f"{last['at']}, invoked by {last['invoked_by']}; model requests: {rq}.")
        L += ["- Inputs:"] + [f"  - `{i['path']}` sha256 `{(i['sha256'] or 'missing')[:12]}`" for i in last["inputs"]]
    L.append("- Full manifest: `provenance.jsonl`.")
    return "\n".join(L) + "\n"


# ----------------------------------------------------------------------------- TOML writer (deterministic)
def _q(s) -> str:
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ") + '"'


def _arr(items) -> str:
    return "[\n" + "".join(f"  {_q(i)},\n" for i in items) + "]"


# ----------------------------------------------------------------------------- the stage
class ModulePlan:
    def __init__(self, module_id: str, settings: Settings | None = None) -> None:
        self.id = module_id
        self.dir = modules_dir() / module_id
        if not (self.dir / "module.json").exists():
            raise ModulePlanError(f"No module plan '{module_id}' in {modules_dir()}")
        self.state = json.loads((self.dir / "module.json").read_text(encoding="utf-8"))
        self.settings = settings or load_settings()
        self.profile = load_profile(self.state["profile"])
        self.prov = Provenance(self.dir)
        self._llm = None

    # ---------------------------------------------------------------- setup
    @classmethod
    def create(cls, module_id: str, profile: str, readings: list[str], syllabus: list[str] = (), context: list[str] = (),
               previous_runs: list[str] = (), previous_context: list[str] = (), slot_minutes: float | None = None,
               settings: Settings | None = None) -> "ModulePlan":
        d = modules_dir() / module_id
        if (d / "module.json").exists():
            raise ModulePlanError(f"module plan '{module_id}' already exists (use revise-proposal)")
        if not readings:
            raise ModulePlanError("at least one reading is required")
        load_profile(profile)
        prov = Provenance(d)
        inputs: dict[str, list[str]] = {"readings": [], "syllabus": [], "context": [], "previous": []}
        for kind, files in (("readings", readings), ("syllabus", syllabus), ("context", context),
                            ("previous", previous_context)):
            for f in files:
                src = Path(f).resolve()
                if not src.is_file():
                    raise ModulePlanError(f"input not found: {src}")
                dst = d / "inputs" / kind / src.name
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
                prov.record(dst, producer="agent-deterministic", operation=f"propose-session: copy {kind} input",
                            inputs=[src])
                inputs[kind].append(rel(dst, d))
        if previous_runs:
            dst = d / "inputs" / "previous" / "previous_runs_summary.md"
            _write(dst, previous_runs_summary(list(previous_runs)))
            srcs = []
            for rid in previous_runs:
                srcs += [RUNS_DIR / rid / "run.json"] + ([RUNS_DIR / rid / "02_analysis.json"]
                                                        if (RUNS_DIR / rid / "02_analysis.json").exists() else [])
            prov.record(dst, producer="agent-deterministic", operation="propose-session: summarise previous runs",
                        inputs=srcs, note=", ".join(previous_runs))
            inputs["previous"].append(rel(dst, d))
        state = {"module_id": module_id, "profile": profile, "created": _now(), "inputs": inputs,
                 "previous_runs": list(previous_runs), "slot_minutes": slot_minutes, "version": 0,
                 "status": "inputs_collected", "history": []}
        _write(d / "module.json", state)
        prov.record(d / "module.json", producer="agent-deterministic", operation="propose-session: create module plan")
        return cls(module_id, settings)

    def set_llm(self, llm) -> None:
        self._llm = llm

    @property
    def llm(self):
        if self._llm is None:
            from ppt_agent.cost_db import CostDB, CostRecorder
            from ppt_agent.llm import LLM
            db = CostDB(RUNS_DIR / "costs.sqlite")
            rid = f"module:{self.id}"
            self._llm = LLM(self.settings, recorder=CostRecorder(rid, db))
            db.upsert_run(rid, profile=self.state["profile"], text_model=self.settings.model,
                          image_model=self.settings.image_model)
        return self._llm

    def save(self) -> None:
        _write(self.dir / "module.json", self.state)

    def reading_paths(self) -> list[Path]:
        return [self.dir / r for r in self.state["inputs"]["readings"]]

    def _input_paths(self) -> list[Path]:
        return [self.dir / r for k in ("readings", "syllabus", "context", "previous") for r in self.state["inputs"][k]]

    def _profile_files(self) -> list[Path]:
        import tomllib
        pf = CONFIG_DIR / "profiles" / f"{self.state['profile']}.toml"
        with open(pf, "rb") as fh:
            syl = tomllib.load(fh).get("syllabus")
        return [pf] + ([ROOT / syl] if syl and (ROOT / syl).exists() else [])

    def _blocks(self) -> dict:
        def join(kind, empty):
            parts = [f"### File: {Path(r).name}\n\n{file_text(self.dir / r)}" for r in self.state["inputs"][kind]]
            return "\n\n".join(parts) or empty
        readings = []
        for p in self.reading_paths():
            text = file_text(p)
            ol = "\n".join(f"  {h}" for h in outline(text)) or "  (no headings found)"
            readings.append(f"### Reading file: {p.name}\nSection outline:\n{ol}\n\nFull text:\n\n{text}")
        slot = self.state.get("slot_minutes")
        return dict(
            profile=self.profile.prompt_block(),
            course_context=self.profile.course_context or "(no course context in the profile)",
            syllabus=join("syllabus", "(none supplied beyond the course context)"),
            previous=join("previous", "(none supplied)"),
            context=join("context", "(none supplied: classroom set-up, verified environment facts and lab resources "
                                    "are unknown; list what you need under gaps)"),
            slot=(f"The usual teaching slot is {slot:g} minutes. Treat it as a delivery constraint to plan around, "
                  "not as a target duration." if slot else "None given: recommend durations from the content alone."),
            standards=load_prompt("teaching_standards"),
            n_readings=str(len(readings)),
            readings="\n\n---\n\n".join(readings),
        )

    def _mark(self) -> int:
        return len(getattr(self.llm, "call_log", []))

    def _calls(self, mark: int) -> list[dict]:
        return [{k: c.get(k) for k in ("task", "status", "request_db_id", "response_id", "model")}
                for c in getattr(self.llm, "call_log", [])[mark:] if c.get("status") in ("success", "cache_hit")]

    def _model_inputs(self, *prompts: str) -> list:
        return [*self._input_paths(), *self._profile_files(), "prompts/system.md",
                *[f"prompts/{p}.md" for p in prompts], "prompts/teaching_standards.md"]

    # ---------------------------------------------------------------- model stages
    def propose(self, salt: str = "", auto_fix: bool = True) -> ModuleProposal:
        if (self.dir / "proposal" / "proposal.json").exists():
            raise ModulePlanError("a proposal already exists: use revise-proposal")
        mark = self._mark()
        try:
            prompt = Template(load_prompt("propose_session")).safe_substitute(**self._blocks())
            proposal = self.llm.structured(task="propose_session", system=load_prompt("system"), user=prompt,
                                           schema=ModuleProposal, salt=salt)
        except Exception as e:
            self.prov.failure("propose_session", f"{type(e).__name__}: {e}", inputs=self._input_paths())
            self.state["status"] = "proposal_failed"
            self.save()
            raise
        self._store(proposal, "propose_session", self._calls(mark), self._model_inputs("propose_session"))
        if auto_fix:
            errors = [f for f in self.findings() if f["severity"] == "error"]
            if errors:   # one agent self-correction of structural errors, then hand to the human
                log.info("proposal validation errors %s; requesting one automatic revision", [e["message"] for e in errors])
                return self.revise("Fix the automated validation errors listed below; change nothing else.",
                                   salt="auto-fix")
        return proposal

    def revise(self, feedback: str, salt: str = "") -> ModuleProposal:
        cur = self.proposal()
        findings = self.findings()
        prompt = Template(load_prompt("revise_proposal")).safe_substitute(
            **self._blocks(), feedback=feedback or "(none - only fix the validation findings)",
            findings="\n".join(f"- [{f['severity']}] {('unit ' + str(f['unit']) + ': ') if f.get('unit') else ''}"
                               f"{f['message']}" for f in findings) or "(none)",
            proposal=cur.model_dump_json(indent=1))
        mark = self._mark()
        try:
            rev = self.llm.structured(task="revise_proposal", system=load_prompt("system"), user=prompt,
                                      schema=ProposalRevision, salt=salt)
        except Exception as e:
            self.prov.failure("revise_proposal", f"{type(e).__name__}: {e}", inputs=["proposal/proposal.json"])
            raise
        calls = self._calls(mark)
        _write(self.dir / "proposal" / f"revision_v{self.state['version'] + 1}.json", rev.model_dump(exclude={"proposal"}))
        self.prov.record(f"proposal/revision_v{self.state['version'] + 1}.json", producer="agent-model",
                         operation="revise_proposal", request_ids=calls, inputs=["proposal/proposal.json"],
                         note=feedback[:300])
        self._store(rev.proposal, "revise_proposal", calls,
                    ["proposal/proposal.json", *self._model_inputs("revise_proposal")], feedback=feedback)
        return rev.proposal

    def _store(self, proposal: ModuleProposal, task: str, calls: list[dict], inputs: list, feedback: str = "") -> None:
        v = self.state["version"] + 1
        pd = self.dir / "proposal"
        _write(pd / f"proposal_v{v}.json", proposal)
        self.prov.record(f"proposal/proposal_v{v}.json", producer="agent-model", operation=task, request_ids=calls,
                         inputs=inputs)
        _write(pd / "proposal.json", proposal)
        self.prov.record("proposal/proposal.json", producer="agent-model", operation=f"{task} (version {v})",
                         request_ids=calls, inputs=inputs)
        findings = validate_proposal(proposal, [p.name for p in self.reading_paths()])
        _write(pd / "validation.json", findings)
        self.prov.record("proposal/validation.json", producer="agent-deterministic", operation="validate proposal",
                         inputs=["proposal/proposal.json", "ppt_agent/module_planner.py"])
        self.state.update(version=v, status="awaiting_approval", current_sha256=sha256(pd / "proposal.json"),
                          last_task=task, last_request=", ".join(
                              f"{c.get('task')}#{c.get('request_db_id') or c.get('response_id')}" for c in calls) or "?")
        self.state["history"].append({"version": v, "task": task, "at": _now(), "feedback": feedback[:500],
                                      "errors": sum(f["severity"] == "error" for f in findings)})
        if (self.dir / "approval.json").exists():
            (self.dir / "approval.json").unlink()      # a new version needs a new approval
            self.state.pop("approval", None)
        self.save()
        self._render()

    def _render(self) -> Path:
        out = self.dir / "proposal" / "proposal.md"
        _write(out, proposal_md(self.proposal(), self.findings(), {**self.state, "module_id": self.id}, self.prov))
        self.prov.record("proposal/proposal.md", producer="agent-deterministic", operation="render proposal",
                         inputs=["proposal/proposal.json", "proposal/validation.json"])
        return out

    # ---------------------------------------------------------------- accessors
    def proposal(self) -> ModuleProposal:
        f = self.dir / "proposal" / "proposal.json"
        if not f.exists():
            raise ModulePlanError("no proposal yet: run propose-session")
        return ModuleProposal.model_validate_json(f.read_text(encoding="utf-8"))

    def findings(self) -> list[dict]:
        f = self.dir / "proposal" / "validation.json"
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else []

    def approval(self) -> dict | None:
        f = self.dir / "approval.json"
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None

    # ---------------------------------------------------------------- human decision
    def approve(self, by: str, instruction: str | None = None) -> dict:
        try:
            decision = require_human("approve-proposal", self.id, instruction)
        except PermissionError as e:
            raise ModulePlanError(str(e)) from e
        if (self.proposal_sha() != sha256(self.dir / "proposal" / "proposal.json")):
            raise ModulePlanError("proposal.json changed outside the agent; it cannot be approved")
        errors = [f for f in self.findings() if f["severity"] == "error"]
        if errors:
            raise ModulePlanError(f"the proposal has {len(errors)} validation error(s); revise it before approval")
        appr = {"module_id": self.id, "proposal_version": self.state["version"],
                "proposal_sha256": sha256(self.dir / "proposal" / "proposal.json"), "approved_by": by,
                "approved_at": _now(), **decision}
        _write(self.dir / "approval.json", appr)
        self.prov.record("approval.json", producer="human", operation="approve-proposal", actor=by,
                         inputs=["proposal/proposal.json"], note=decision["decided_by"])
        self.state.update(status="approved", approval=appr)
        self.save()
        self._render()
        return appr

    def proposal_sha(self) -> str | None:
        return self.prov.last_hash("proposal/proposal.json")

    # ---------------------------------------------------------------- approved proposal -> session specs
    def make_sessions(self) -> list[Path]:
        appr = self.approval()
        cur = sha256(self.dir / "proposal" / "proposal.json")
        if not appr:
            raise ModulePlanError("the module proposal is not approved: no session specification is generated")
        if appr["proposal_sha256"] != cur or self.proposal_sha() != cur:
            raise ModulePlanError("the proposal changed after approval (or outside the agent); approve it again")
        p = self.proposal()
        sdir = self.dir / "sessions"
        out = []
        for u in p.units:
            readings = [self.dir / "inputs" / "readings" / r.file for r in u.readings]
            if len(readings) == 1:
                reading = readings[0]
            else:
                reading = sdir / f"unit{u.number}_reading.md"
                _write(reading, "\n\n".join(f"<!-- from {r.name} -->\n" + r.read_text(encoding="utf-8") for r in readings))
                self.prov.record(reading, producer="agent-deterministic", operation="make-sessions: combine readings",
                                 inputs=readings)
            rules = list(p.module_rules) + list(u.unit_rules)
            for r in u.readings:
                if r.sections:
                    rules.append(f"This unit teaches only these sections of {r.file}: {'; '.join(r.sections)}.")
            L = [f"# Session specification generated by `ppt_agent make-sessions` from the APPROVED module proposal",
                 f"# '{self.id}' (version {appr['proposal_version']}, approved by {appr['approved_by']}). Do not edit by "
                 f"hand: revise the proposal and approve it again.",
                 f"title = {_q(u.title)}", f"course = {_q(self.profile.name)}", f"module = {_q(p.module_title)}",
                 f"unit = {_q(f'Unit {u.number} - {u.title}')}", f"target_minutes = {u.recommended_minutes:g}",
                 f"audience_note = {_q(p.audience_note)}", f"environment = {_q(p.environment)}",
                 f"reading = {_q(reading.as_posix())}", "",
                 f"learning_objectives = {_arr(u.learning_objectives)}", "", f"depends_on = {_arr(u.builds_on)}", "",
                 f"scope_exclusions = {_arr(u.scope_exclusions)}", "", f"teaching_rules = {_arr(rules)}", "",
                 "[practical]", f"prerequisites = {_arr(u.practical_prerequisites)}",
                 f"before_class = {_arr(u.before_class)}", f"fallback = {_arr(u.fallback)}", "",
                 "[provenance]", f"module_id = {_q(self.id)}", f"proposal_version = {appr['proposal_version']}",
                 f"proposal_sha256 = {_q(appr['proposal_sha256'])}", f"approved_by = {_q(appr['approved_by'])}",
                 f"approved_at = {_q(appr['approved_at'])}", f"generated_at = {_q(_now())}",
                 'generator = "ppt_agent make-sessions"', ""]
            for s in u.segments:
                L += ["[[segments]]", f"name = {_q(s.name)}", f"minutes = {s.minutes:g}", f"kind = {_q(s.kind)}", ""]
            f = sdir / f"unit{u.number}_session.toml"
            _write(f, "\n".join(L))
            from ppt_agent.session import load_session
            load_session(f)                                      # must parse
            self.prov.record(f, producer="agent-deterministic", operation="make-sessions",
                             inputs=["proposal/proposal.json", "approval.json"],
                             note=f"unit {u.number} from approved proposal v{appr['proposal_version']}")
            out.append(f)
        self.state["status"] = "sessions_generated"
        self.state["sessions"] = [rel(f, self.dir) for f in out]
        self.save()
        return out
