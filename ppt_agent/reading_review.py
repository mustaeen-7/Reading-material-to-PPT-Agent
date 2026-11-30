"""Reading review and update: bring source readings in line with their final, corrected decks.

  review-readings          collect inputs; agent model compares each original reading with its final deck (Stage A)
                           and proposes findings with exact edits (Stage B) -> proposal.md (Stage C checkpoint)
  revise-reading-review    reviewer feedback on one unit's findings -> agent model revises them
  approve-reading-changes  a PERSON approves / rejects findings by id (refused for the orchestrator)
  apply-reading-changes    deterministic: apply exactly the approved edits to COPIES of the readings (Stage D)
  validate-reading-update  deterministic checks + agent model re-compares updated reading and deck (Stage E)
  export-reading-review    package: updated readings, change log, alignment report, unresolved issues, provenance

The original readings are never written: they are copied into the review directory and every write goes to
`updated/`. Their hashes are rechecked at apply, validate and export time.

runs/_reading_reviews/<review_id>/
  review.json, provenance.jsonl
  inputs/unitN/original/<reading>  deck_text.md  corrections.md  analysis.md ;  inputs/shared/{syllabus,references}/
  findings/unitN_vK.json (model output)      proposal/findings.json (ids + automated checks)  proposal/proposal.md
  approval.json                              updated/<reading>  changes/unitN.json
  validation/unitN_alignment.json  validation/checks.json  report/*.md
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import re
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from string import Template

from ppt_agent.config import CONFIG_DIR, ROOT, RUNS_DIR, Settings, load_profile, load_prompt, load_settings
from ppt_agent.module_planner import file_text
from ppt_agent.provenance import Provenance, instructed, invoking_actor, rel, require_human, sha256
from ppt_agent.reading_review_schemas import UnitAlignment, UnitReadingReview, UnitReadingRevision

log = logging.getLogger("ppt_agent")
DECK_OFFSET = 2


class ReadingReviewError(RuntimeError):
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


def reviews_dir() -> Path:
    return RUNS_DIR / "_reading_reviews"


def _norm(s: str) -> str:
    return " ".join(s.split())


# ----------------------------------------------------------------------------- deterministic extraction
def deck_text(pptx: Path) -> tuple[str, int]:
    """On-slide text (incl. groups and tables) and speaker notes of every slide, numbered as in the deck."""
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE

    def shape_lines(shapes):
        for sh in shapes:
            if sh.shape_type == MSO_SHAPE_TYPE.GROUP:
                yield from shape_lines(sh.shapes)
            elif getattr(sh, "has_table", False) and sh.has_table:
                for row in sh.table.rows:
                    yield " | ".join(" ".join(c.text.split()) for c in row.cells)
            elif sh.has_text_frame and sh.text_frame.text.strip():
                yield sh.text_frame.text.strip()

    prs = Presentation(str(pptx))
    out = []
    for i, slide in enumerate(prs.slides, 1):
        lines = list(shape_lines(slide.shapes))
        notes = slide.notes_slide.notes_text_frame.text.strip() if slide.has_notes_slide else ""
        out.append(f"### Deck slide {i}\n" + "\n".join(lines) + (f"\n\n**Speaker notes (deck slide {i}):**\n{notes}" if notes else ""))
    return "\n\n".join(out), len(prs.slides)


def correction_records(run_dir: Path) -> tuple[str, list[Path]]:
    """What was changed in the deck after generation, with deck slide numbers (plan number + 2)."""
    L, used = [], []
    f = run_dir / "04_content" / "content_edits.json"
    if f.exists():
        used.append(f)
        L.append("### Exact content edits made during validation")
        for e in json.loads(f.read_text(encoding="utf-8")):
            ops = "; ".join(f"{o['path']} -> {o.get('set', o.get('append', o.get('replace')))}" for o in e["edits"])
            L.append(f"- deck slide {e['slide'] + DECK_OFFSET}: {ops} ({e.get('note', '')}, {e.get('at', '')})")
    for name, title in (("reviewer_feedback.json", "Reviewer feedback applied to slides (content regenerated with it)"),
                        ("notes_addenda.json", "Instructor validation notes added to speaker notes")):
        f = run_dir / "04_content" / name
        if f.exists():
            used.append(f)
            L.append(f"### {title}")
            for k, v in json.loads(f.read_text(encoding="utf-8")).items():
                L.append(f"- deck slide {int(k) + DECK_OFFSET}: {v}")
    f = run_dir / "03_plan" / "timing_review.md"
    if f.exists():
        used.append(f)
        L += ["### Timing review", f.read_text(encoding="utf-8").strip()]
    return ("\n".join(L) if L else "(no correction records for this deck)"), used


def analysis_notes(run_dir: Path) -> str:
    f = run_dir / "02_analysis.json"
    if not f.exists():
        return "(none)"
    a = json.loads(f.read_text(encoding="utf-8"))
    L = [f"- conflict: {c['description']}" for c in a.get("conflicts", [])]
    L += [f"- gap: {g['description']}" for g in a.get("gaps", [])]
    return "\n".join(L) or "(none)"


def headings(text: str) -> list[str]:
    return [re.sub(r"^#+\s*", "", ln).strip() for ln in text.splitlines() if re.match(r"^#{1,6}\s", ln)]


def ros2_commands(text: str) -> list[str]:
    cmds = []
    for m in re.finditer(r"`(ros2 [^`]+)`", text):
        cmds.append(_norm(m.group(1)))
    for block in re.findall(r"```[^\n]*\n(.*?)```", text, re.S):
        joined = re.sub(r"\\\n\s*", " ", block)
        for ln in joined.splitlines():
            s = re.sub(r"^\s*\$\s*", "", ln).split(" #")[0].strip()
            if s.startswith("ros2 "):
                cmds.append(_norm(s))
    return list(dict.fromkeys(cmds))


# ----------------------------------------------------------------------------- automated checks (deterministic)
def check_findings(findings: list[dict], reading: str, deck: str, n_slides: int) -> None:
    """Annotate every finding with `checks`: errors block approval; warnings are shown to the reviewer."""
    heads = {_norm(h).lower() for h in headings(reading)}
    ndeck, nread = _norm(deck), _norm(reading)
    for f in findings:
        err, warn = [], []
        if f.get("disposition") == "unresolved":
            if f["operation"] != "none" or f["reading_anchor"] or f["proposed_text"]:
                err.append("an unresolved finding must have operation 'none' and no edit")
        elif f["change_type"] == "no_change" or f["operation"] == "none":
            if f["operation"] != "none" or f["change_type"] != "no_change":
                err.append("no_change findings must have operation 'none' (and vice versa)")
        else:
            n = reading.count(f["reading_anchor"]) if f["reading_anchor"] else 0
            if not f["reading_anchor"]:
                err.append("no reading_anchor")
            elif n == 0:
                err.append("reading_anchor not found verbatim in the reading" +
                           (" (only after whitespace normalisation)" if _norm(f["reading_anchor"]) in nread else ""))
            elif n > 1:
                err.append(f"reading_anchor occurs {n} times; it must be unique")
            if not f["proposed_text"].strip():
                err.append("no proposed_text")
        sec = _norm(f["reading_section"]).lower().lstrip("#").strip()
        if sec and not any(sec in h or h in sec for h in heads):
            warn.append("reading_section does not match a heading of the reading")
        bad = [s for s in f["ppt_slides"] if not 1 <= s <= n_slides]
        if bad:
            err.append(f"deck slides {bad} do not exist (deck has {n_slides})")
        for e in f["evidence"]:
            q = _norm(e["quote"])
            if not q:
                continue
            if e["source"] in ("ppt_slide", "ppt_notes") and q not in ndeck:
                warn.append(f"evidence quote not found verbatim in the deck: '{q[:60]}'")
            if e["source"] == "reading" and q not in nread:
                warn.append(f"evidence quote not found verbatim in the reading: '{q[:60]}'")
        f["checks"] = {"errors": err, "warnings": warn}
    anchors = [(f["id"], f["reading_anchor"]) for f in findings if f["operation"] != "none" and f["reading_anchor"]]
    for i, (a, x) in enumerate(anchors):
        for b, y in anchors[i + 1:]:
            if x in y or y in x:
                for f in findings:
                    if f["id"] in (a, b):
                        f["checks"]["warnings"].append(f"anchor overlaps with {b if f['id'] == a else a}: approve one or "
                                                       "check that both still apply")


# ----------------------------------------------------------------------------- the workflow
class ReadingReview:
    def __init__(self, review_id: str, settings: Settings | None = None) -> None:
        self.id = review_id
        self.dir = reviews_dir() / review_id
        if not (self.dir / "review.json").exists():
            raise ReadingReviewError(f"No reading review '{review_id}' in {reviews_dir()}")
        self.state = json.loads((self.dir / "review.json").read_text(encoding="utf-8"))
        self.settings = settings or load_settings()
        self.profile = load_profile(self.state["profile"])
        self.prov = Provenance(self.dir)
        self._llm = None

    # ---------------------------------------------------------------- setup
    @classmethod
    def create(cls, review_id: str, profile: str, units: list[dict], syllabus=(), references=(),
               settings: Settings | None = None) -> "ReadingReview":
        """units: [{"reading": path, "deck": final pptx, "run": optional run id (correction records, analysis),
        "label": optional}] in unit order."""
        d = reviews_dir() / review_id
        if (d / "review.json").exists():
            raise ReadingReviewError(f"reading review '{review_id}' already exists")
        load_profile(profile)
        prov = Provenance(d)
        st_units = []
        for n, u in enumerate(units, 1):
            reading, deck = Path(u["reading"]).resolve(), Path(u["deck"]).resolve()
            for p in (reading, deck):
                if not p.is_file():
                    raise ReadingReviewError(f"unit {n}: input not found: {p}")
            ud = d / "inputs" / f"unit{n}"
            orig = ud / "original" / reading.name
            orig.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(reading, orig)
            prov.record(orig, producer="agent-deterministic", operation="review-readings: copy original reading",
                        inputs=[reading])
            text, n_slides = deck_text(deck)
            _write(ud / "deck_text.md", text)
            prov.record(ud / "deck_text.md", producer="agent-deterministic",
                        operation="review-readings: extract deck text and notes", inputs=[deck])
            run_dir = RUNS_DIR / u["run"] if u.get("run") else None
            if run_dir is not None and not (run_dir / "run.json").exists():
                raise ReadingReviewError(f"unit {n}: run not found: {u['run']}")
            corr, used = correction_records(run_dir) if run_dir else ("(no run given: no correction records)", [])
            _write(ud / "corrections.md", corr)
            prov.record(ud / "corrections.md", producer="agent-deterministic",
                        operation="review-readings: compile correction records", inputs=used,
                        note="correction records were authored during deck validation (human feedback and "
                             "orchestrator edits applied through agent commands)")
            _write(ud / "analysis.md", analysis_notes(run_dir) if run_dir else "(none)")
            prov.record(ud / "analysis.md", producer="agent-deterministic",
                        operation="review-readings: earlier agent analysis",
                        inputs=[run_dir / "02_analysis.json"] if run_dir and (run_dir / "02_analysis.json").exists() else [])
            st_units.append({"n": n, "label": u.get("label") or f"Unit {n}", "reading_name": reading.name,
                             "original_source": str(reading), "original_sha256": sha256(reading),
                             "deck_source": str(deck), "deck_name": deck.name, "deck_sha256": sha256(deck),
                             "n_slides": n_slides, "run": u.get("run"), "version": 0})
        shared = {"syllabus": [], "references": []}
        for kind, files in (("syllabus", syllabus), ("references", references)):
            for f in files:
                src = Path(f).resolve()
                if not src.is_file():
                    raise ReadingReviewError(f"input not found: {src}")
                dst = d / "inputs" / "shared" / kind / src.name
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
                prov.record(dst, producer="agent-deterministic", operation=f"review-readings: copy {kind}", inputs=[src])
                shared[kind].append(rel(dst, d))
        state = {"review_id": review_id, "profile": profile, "created": _now(), "units": st_units, "shared": shared,
                 "status": "inputs_collected", "history": []}
        _write(d / "review.json", state)
        prov.record(d / "review.json", producer="agent-deterministic", operation="review-readings: create review")
        return cls(review_id, settings)

    def save(self) -> None:
        _write(self.dir / "review.json", self.state)

    def set_llm(self, llm) -> None:
        self._llm = llm

    @property
    def llm(self):
        if self._llm is None:
            from ppt_agent.cost_db import CostDB, CostRecorder
            from ppt_agent.llm import LLM
            db = CostDB(RUNS_DIR / "costs.sqlite")
            rid = f"reading_review:{self.id}"
            self._llm = LLM(self.settings, recorder=CostRecorder(rid, db))
            db.upsert_run(rid, profile=self.state["profile"], text_model=self.settings.model,
                          image_model=self.settings.image_model)
        return self._llm

    def unit(self, n: int) -> dict:
        for u in self.state["units"]:
            if u["n"] == n:
                return u
        raise ReadingReviewError(f"no unit {n}")

    def _ud(self, n: int) -> Path:
        return self.dir / "inputs" / f"unit{n}"

    def original_text(self, n: int) -> str:
        return (self._ud(n) / "original" / self.unit(n)["reading_name"]).read_text(encoding="utf-8")

    def _shared(self, kind: str, empty: str) -> str:
        parts = [f"### File: {Path(r).name}\n\n{file_text(self.dir / r)}" for r in self.state["shared"][kind]]
        return "\n\n".join(parts) or empty

    def _calls(self, task: str) -> list[dict]:
        return [{k: c.get(k) for k in ("task", "status", "request_db_id", "response_id", "model")}
                for c in getattr(self.llm, "call_log", []) if c.get("task") == task and c.get("status") in ("success", "cache_hit")]

    def _common(self, n: int) -> dict:
        u = self.unit(n)
        ud = self._ud(n)
        return dict(profile=self.profile.prompt_block(), unit_label=u["label"], reading_name=u["reading_name"],
                    deck_name=u["deck_name"], n_slides=str(u["n_slides"]),
                    deck=(ud / "deck_text.md").read_text(encoding="utf-8"),
                    corrections=(ud / "corrections.md").read_text(encoding="utf-8"),
                    references=self._shared("references", "(none supplied)"))

    def _model_inputs(self, n: int, prompt: str) -> list:
        ud = self._ud(n)
        return [ud / "original" / self.unit(n)["reading_name"], ud / "deck_text.md", ud / "corrections.md",
                ud / "analysis.md", *[self.dir / r for k in ("syllabus", "references") for r in self.state["shared"][k]],
                CONFIG_DIR / "profiles" / f"{self.state['profile']}.toml", "prompts/system.md", f"prompts/{prompt}.md",
                "prompts/teaching_standards.md"]

    # ---------------------------------------------------------------- Stage A + B: compare and propose
    def compare(self, units: list[int] | None = None, parallel: int = 6) -> dict:
        todo = units or [u["n"] for u in self.state["units"]]
        if self.approval():
            raise ReadingReviewError("the proposal is already approved; a new comparison would replace it")

        def one(n):
            prompt = Template(load_prompt("reading_compare")).safe_substitute(
                **self._common(n), course_context=self.profile.course_context or "(none)",
                syllabus=self._shared("syllabus", ""), standards=load_prompt("teaching_standards"),
                analysis=(self._ud(n) / "analysis.md").read_text(encoding="utf-8"), reading=self.original_text(n))
            task = f"reading_compare_u{n}"
            try:
                out = self.llm.structured(task=task, system=load_prompt("system"), user=prompt, schema=UnitReadingReview)
            except Exception as e:
                self.prov.failure(task, f"{type(e).__name__}: {e}", inputs=self._model_inputs(n, "reading_compare"))
                raise
            return n, out, task
        with ThreadPoolExecutor(max_workers=max(1, parallel)) as ex:
            results = list(ex.map(one, todo))
        for n, out, task in results:
            self._store_unit(n, out, task, self._calls(task), self._model_inputs(n, "reading_compare"))
        self._assemble()
        return self.summary()

    def revise(self, n: int, feedback: str) -> dict:
        return self.revise_units({n: feedback})

    def revise_units(self, feedback_by_unit: dict[int, str], parallel: int = 6) -> dict:
        """Revise several units: model calls run in parallel, results are stored and assembled in unit order."""
        if self.approval():
            raise ReadingReviewError("the proposal is already approved; revising would invalidate it - ask the person "
                                     "who approved it")
        for n in feedback_by_unit:
            self.unit(n)
        with ThreadPoolExecutor(max_workers=max(1, parallel)) as ex:
            res = list(ex.map(lambda kv: self._revise_call(*kv), sorted(feedback_by_unit.items())))
        for n, out, task, inputs, fb in res:
            self._store_unit(n, out, task, self._calls(task), inputs, feedback=fb)
        self._assemble()
        return self.summary()

    def _revise_call(self, n: int, feedback: str):
        cur = self._unit_findings(n)
        task = f"reading_revise_u{n}_v{self.unit(n)['version'] + 1}"
        prompt = Template(load_prompt("reading_revise")).safe_substitute(
            **self._common(n), feedback=feedback, reading=self.original_text(n),
            checks="\n".join(f"- {f['id']}: errors {f['checks']['errors']}; warnings {f['checks']['warnings']}"
                             for f in cur["findings"]) or "(none)",
            current=json.dumps({"summary": cur["summary"], "unresolved_questions": cur["unresolved_questions"],
                                "findings": [{k: v for k, v in f.items()
                                              if k not in ("unit", "checks", "original_ids", "disposition",
                                                           "disposition_reason", "approvable")}
                                             for f in cur["findings"]]}, indent=1, ensure_ascii=False))
        try:
            out = self.llm.structured(task=task, system=load_prompt("system"), user=prompt, schema=UnitReadingRevision)
        except Exception as e:
            self.prov.failure(task, f"{type(e).__name__}: {e}")
            raise
        return n, out, task, [f"findings/unit{n}_v{self.unit(n)['version']}.json",
                              *self._model_inputs(n, "reading_revise")], feedback

    def _store_unit(self, n: int, out, task: str, calls, inputs, feedback: str = "") -> None:
        u = self.unit(n)
        if u.get("current"):          # ids of the version being revised, to carry them forward
            prev = self._unit_findings(n)
            u["previous_ids"] = [f["id"] for f in prev["findings"]]
            u["previous_source"] = u["current"]
        u["version"] += 1
        for r in getattr(out, "removed", []):
            u.setdefault("removed_all", []).append({"id": r.id, "reason": r.reason, "version": u["version"]})
        f = self.dir / "findings" / f"unit{n}_v{u['version']}.json"
        _write(f, out)
        self.prov.record(f, producer="agent-model", operation=task, request_ids=calls, inputs=inputs,
                         note=feedback[:300])
        u["current"] = rel(f, self.dir)
        self.state["history"].append({"unit": n, "version": u["version"], "task": task, "at": _now(),
                                      "feedback": feedback[:500]})
        self.save()

    def _unit_findings(self, n: int) -> dict:
        allf = json.loads((self.dir / "proposal" / "findings.json").read_text(encoding="utf-8"))
        return allf["units"][str(n)]

    def _assemble(self) -> None:
        """Deterministic: carry finding ids forward, record dispositions, account for every earlier id, run the
        automated checks, write findings.json and proposal.md."""
        units = {}
        for u in self.state["units"]:
            if not u.get("current"):
                continue
            n = u["n"]
            raw = json.loads((self.dir / u["current"]).read_text(encoding="utf-8"))
            problems, unaccounted = [], []
            if "removed" in raw:                                   # a revision of an earlier version
                prev = u.get("previous_ids", [])
                known = prev + [r["id"] for r in u.get("removed_all", [])]
                top = max([int(i.split("-F")[1]) for i in known if "-F" in i] or [0])
                used, fs = set(), []
                for f in raw["findings"]:
                    bad = [i for i in f["original_ids"] if i not in prev]
                    if bad:
                        problems.append(f"finding refers to ids that are not in the previous version: {bad}")
                    keep = [i for i in f["original_ids"] if i in prev and i not in used]
                    if f["disposition"] != "new" and keep:
                        fid = keep[0]
                    else:
                        top += 1
                        fid = f"U{n}-F{top:02d}"
                    used.update(i for i in f["original_ids"] if i in prev)
                    used.add(fid)
                    fs.append({"id": fid, "unit": n, **f})
                accounted = {i for f in raw["findings"] for i in f["original_ids"]} | {r["id"] for r in raw["removed"]}
                unaccounted = [i for i in prev if i not in accounted]
                both = sorted({r["id"] for r in raw["removed"]} & {i for f in raw["findings"] for i in f["original_ids"]})
                if both:
                    problems.append(f"ids both removed and kept: {both}")
            else:
                fs = [{"id": f"U{n}-F{k:02d}", "unit": n, **f, "original_ids": [], "disposition": "initial",
                       "disposition_reason": ""} for k, f in enumerate(raw["findings"], 1)]
            check_findings(fs, self.original_text(n), (self._ud(n) / "deck_text.md").read_text(encoding="utf-8"),
                           u["n_slides"])
            for f in fs:
                f["approvable"] = (f["change_type"] != "no_change" and f["operation"] != "none"
                                   and f["disposition"] != "unresolved" and not f["checks"]["errors"])
            units[str(n)] = {"summary": raw["summary"], "unresolved_questions": raw["unresolved_questions"],
                             "source": u["current"], "version": u["version"], "findings": fs,
                             "removed": u.get("removed_all", []), "unaccounted_previous_ids": unaccounted,
                             "id_problems": problems}
        pf = self.dir / "proposal" / "findings.json"
        _write(pf, {"review_id": self.id, "assembled_at": _now(), "units": units})
        self.prov.record(pf, producer="agent-deterministic", operation="assemble proposal: ids, dispositions, checks",
                         inputs=[self.dir / u["current"] for u in self.state["units"] if u.get("current")]
                         + ["ppt_agent/reading_review.py"])
        self.state["status"] = "awaiting_approval"
        self.state["proposal_sha256"] = sha256(pf)
        self.save()
        self._render_proposal()

    def findings(self) -> list[dict]:
        pf = self.dir / "proposal" / "findings.json"
        if not pf.exists():
            return []
        return [f for u in json.loads(pf.read_text(encoding="utf-8"))["units"].values() for f in u["findings"]]

    def summary(self) -> dict:
        fs = self.findings()
        changes = [f for f in fs if f["change_type"] != "no_change" and f.get("disposition") != "unresolved"]
        out = {"findings": len(fs), "proposed_changes": len(changes),
               "approvable_without_sme": sum(f["approvable"] and not f["requires_sme_review"] for f in changes),
               "sme_review": [f["id"] for f in changes if f["requires_sme_review"]],
               "unresolved": [f["id"] for f in fs if f.get("disposition") == "unresolved"],
               "no_change": sum(f["change_type"] == "no_change" and f.get("disposition") != "unresolved" for f in fs),
               "blocked_by_checks": [f["id"] for f in fs if f["checks"]["errors"]]}
        for t in ("technical_correction", "missing_explanation", "terminology_alignment", "optional_enhancement"):
            out[t] = sum(f["change_type"] == t for f in changes)
        return out

    def integrity(self) -> list[dict]:
        """Originals and final decks compared with the hashes recorded when the review started."""
        rows = []
        for u in self.state["units"]:
            for kind, path, h in (("reading", u["original_source"], u["original_sha256"]),
                                  ("deck", u["deck_source"], u["deck_sha256"])):
                p = Path(path)
                try:
                    now = sha256(p) if p.exists() else None
                    rows.append({"unit": u["n"], "kind": kind, "path": rel(path), "unchanged": now == h,
                                 "how": "sha256" if now else "missing"})
                except PermissionError:          # e.g. the deck is open in PowerPoint (exclusive lock)
                    st = p.stat()
                    rows.append({"unit": u["n"], "kind": kind, "path": rel(path), "unchanged": None,
                                 "how": f"locked by another program; hash not readable (size {st.st_size}, "
                                        f"modified {dt.datetime.fromtimestamp(st.st_mtime).isoformat(timespec='seconds')})"})
        return rows

    def _finding_md(self, f: dict, full: bool = True) -> list[str]:
        L = [f"### {f['id']} · {f['change_type'].replace('_', ' ')} · {f['category'].replace('_', ' ')} · "
             f"confidence {f['confidence']}{' · **SME review**' if f['requires_sme_review'] else ''}", ""]
        if f.get("disposition") not in (None, "initial"):
            src = f" (from {', '.join(f['original_ids'])})" if f["original_ids"] else ""
            L.append(f"- **Disposition:** {f['disposition']}{src}: {f['disposition_reason']}")
        L += [f"- **Reading section:** {f['reading_section']}",
              f"- **Deck slides:** {', '.join(map(str, f['ppt_slides'])) or '—'}",
              f"- **Current reading:** {f['current_reading_content']}",
              f"- **Change needed:** {f['change_needed']}", f"- **Why:** {f['rationale']}"]
        if full and f["operation"] != "none":
            L += [f"- **Edit:** `{f['operation']}` at this exact reading text:", "", _fence(f["reading_anchor"]),
                  "", "  **Proposed text:**", "", _fence(f["proposed_text"])]
        L += ["- **Evidence:**"] + [f"  - {e['source']} ({e['reference']}): \"{e['quote']}\"" for e in f["evidence"]]
        if f["uncertainty"]:
            L.append(f"- **Uncertainty:** {f['uncertainty']}")
        if f["checks"]["errors"] or f["checks"]["warnings"]:
            L.append("- **Automated checks:** " + "; ".join([f"ERROR {x}" for x in f["checks"]["errors"]]
                                                            + [f"warning: {x}" for x in f["checks"]["warnings"]]))
        return L + [""]

    def _render_proposal(self) -> Path:
        pf = json.loads((self.dir / "proposal" / "findings.json").read_text(encoding="utf-8"))
        s = self.summary()
        fs = self.findings()
        disp = {}
        for f in fs:
            disp[f.get("disposition", "initial")] = disp.get(f.get("disposition", "initial"), 0) + 1
        removed = [(u["n"], r) for u in self.state["units"] for r in u.get("removed_all", [])]
        integ = self.integrity()
        L = [f"# Reading update proposal: {self.id}", "",
             "**Status: AWAITING YOUR APPROVAL BY FINDING ID. Nothing is applied before approval; the original "
             "readings and the final decks are not modified by this workflow.**", "",
             "## Integrity check (at the time this proposal was written)", "",
             f"- Original readings unchanged: **{_tri([r['unchanged'] for r in integ if r['kind'] == 'reading'])}** · "
             f"final decks unchanged: **{_tri([r['unchanged'] for r in integ if r['kind'] == 'deck'])}** "
             "(SHA-256 compared with the values recorded when the review started)"]
        L += [f"  - unit {r['unit']} {r['kind']} `{r['path']}`: {r['how']}" for r in integ if r["how"] != "sha256"]
        L += ["",
             "## Counts", "",
             f"- **Proposed reading changes: {s['proposed_changes']}** ({s['technical_correction']} technical corrections, "
             f"{s['missing_explanation']} missing explanations, {s['terminology_alignment']} terminology alignments, "
             f"{s['optional_enhancement']} optional enhancements)",
             f"  - approvable without subject-matter review: {s['approvable_without_sme']}",
             f"  - need subject-matter review first: {len(s['sme_review'])}",
             f"- Unresolved (no edit can be supported yet): {len(s['unresolved'])}",
             f"- Differences that need no reading change: {s['no_change']}",
             f"- Removed in revision: {len(removed)}",
             f"- Dispositions of the current findings: " + ", ".join(f"{k} {v}" for k, v in sorted(disp.items())),
             f"- Blocked by automated checks: {', '.join(s['blocked_by_checks']) or 'none'}", "",
             "Every finding was produced by the agent's model stages (`reading_compare`, then `reading_revise` where a "
             "unit was revised); ids, dispositions, counts and checks are deterministic. Provenance: `provenance.jsonl`.", "",
             "| Unit | Reading | Version | Proposed changes | SME | Unresolved | No change | Removed |",
             "|---|---|---:|---:|---:|---:|---:|---:|"]
        for u in self.state["units"]:
            uu = pf["units"].get(str(u["n"]), {"findings": []})
            ufs = uu["findings"]
            ch = [f for f in ufs if f["change_type"] != "no_change" and f.get("disposition") != "unresolved"]
            L.append(f"| {u['n']} | `{u['reading_name']}` | {u['version']} | {len(ch)} | "
                     f"{sum(f['requires_sme_review'] for f in ch)} | {sum(f.get('disposition') == 'unresolved' for f in ufs)} | "
                     f"{sum(f['change_type'] == 'no_change' and f.get('disposition') != 'unresolved' for f in ufs)} | "
                     f"{len(u.get('removed_all', []))} |")
        problems = [(u, x) for u, uu in pf["units"].items() for x in uu.get("id_problems", [])]
        problems += [(u, f"earlier ids not accounted for by the revision: {uu['unaccounted_previous_ids']}")
                     for u, uu in pf["units"].items() if uu.get("unaccounted_previous_ids")]
        if problems:
            L += ["", "**Revision accounting problems:**"] + [f"- Unit {u}: {x}" for u, x in problems]
        L += ["", "# Part 1: proposed reading changes (approvable by id)", ""]
        for u in self.state["units"]:
            uu = pf["units"].get(str(u["n"]))
            if not uu:
                continue
            ch = [f for f in uu["findings"] if f["change_type"] != "no_change" and f.get("disposition") != "unresolved"
                  and not f["requires_sme_review"]]
            L += [f"## {u['label']}: `{u['reading_name']}`", "", uu["summary"], ""]
            for f in ch:
                L += self._finding_md(f)
        L += ["# Part 2: changes that need subject-matter review first", "",
              "Kept separate: approve one only after its uncertainty is resolved, with `--sme-resolved <id>`.", ""]
        for f in fs:
            if f["requires_sme_review"] and f["change_type"] != "no_change" and f.get("disposition") != "unresolved":
                L += self._finding_md(f)
        L += ["# Part 3: unresolved findings (no edit proposed)", ""]
        for f in fs:
            if f.get("disposition") == "unresolved":
                L += self._finding_md(f, full=False)
        L += ["# Part 4: differences that need no reading change", ""]
        for f in fs:
            if f["change_type"] == "no_change" and f.get("disposition") != "unresolved":
                L += [f"- **{f['id']}** ({f['reading_section']}; deck {', '.join(map(str, f['ppt_slides'])) or '—'}): "
                      f"{f['change_needed']}" + (" **[SME review]**" if f["requires_sme_review"] else "")]
        L += ["", "# Part 5: removed in revision", ""]
        L += [f"- **{r['id']}** (unit {n}, removed in version {r.get('version', '?')}): {r['reason']}" for n, r in removed] \
            or ["None."]
        consolidated = [f for f in fs if f.get("disposition") == "consolidated"]
        L += ["", "# Part 6: consolidated findings", ""]
        L += [f"- **{f['id']}** merges {', '.join(f['original_ids'])}: {f['disposition_reason']}" for f in consolidated] \
            or ["None."]
        uq = [(u, q) for u, uu in pf["units"].items() for q in uu["unresolved_questions"]]
        if uq:
            L += ["", "# Part 7: open questions from the agent", ""] + [f"- Unit {u}: {q}" for u, q in uq]
        L += ["", "## How to decide", "",
              "Approve by id (a person, in your own terminal); subject-matter findings need `--sme-resolved`:",
              f"`python -m ppt_agent approve-reading-changes {self.id} --by \"Your Name\" --findings U1-F07 U2-F02 ...`",
              f"`... --findings U2-F11 --sme-resolved U2-F11` (only after the uncertainty is resolved)",
              f"Ask for changes to one unit: `python -m ppt_agent revise-reading-review {self.id} --unit 2 --feedback \"...\"`"]
        out = self.dir / "proposal" / "proposal.md"
        _write(out, "\n".join(L) + "\n")
        self.prov.record(out, producer="agent-deterministic", operation="render proposal",
                         inputs=["proposal/findings.json"])
        return out

    # ---------------------------------------------------------------- Stage C: human approval
    def approval(self) -> dict | None:
        f = self.dir / "approval.json"
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None

    def approve(self, by: str, approve_ids: list[str] | None = None, approve_all: bool = False,
                reject_ids: list[str] = (), sme_resolved: list[str] = (), instruction: str | None = None) -> dict:
        """approve_all approves every approvable change EXCEPT subject-matter-review findings, which must be named
        and confirmed with sme_resolved. On a quoted instruction the orchestrator can never confirm sme_resolved:
        resolving a technical uncertainty is the person's (or SME's) judgement."""
        try:
            decision = require_human("approve-reading-changes", self.id, instruction)
        except PermissionError as e:
            raise ReadingReviewError(str(e)) from e
        if instructed(decision) and sme_resolved:
            raise ReadingReviewError("subject-matter findings cannot be marked resolved on an instruction executed by "
                                     "the orchestrator; the person must approve them")
        pf = self.dir / "proposal" / "findings.json"
        if not pf.exists():
            raise ReadingReviewError("no proposal to approve")
        if sha256(pf) != self.prov.last_hash("proposal/findings.json"):
            raise ReadingReviewError("proposal/findings.json changed outside the agent; it cannot be approved")
        fs = {f["id"]: f for f in self.findings()}
        changes = [i for i, f in fs.items() if f["change_type"] != "no_change" and f.get("disposition") != "unresolved"]
        unknown = [i for i in list(approve_ids or []) + list(reject_ids) + list(sme_resolved) if i not in fs]
        if unknown:
            raise ReadingReviewError(f"unknown finding ids: {unknown}")
        rej = set(reject_ids)
        chosen = [i for i in ([c for c in changes if not fs[c]["requires_sme_review"]] if approve_all else [])
                  + list(approve_ids or []) if i not in rej]
        chosen = list(dict.fromkeys(chosen))
        not_change = [i for i in chosen if i not in changes]
        if not_change:
            raise ReadingReviewError(f"these findings propose no change (no_change or unresolved) and cannot be "
                                     f"approved: {not_change}")
        sme = [i for i in chosen if fs[i]["requires_sme_review"] and i not in set(sme_resolved)]
        if sme:
            raise ReadingReviewError(f"subject-matter review required first: {sme}. Approve them only after the "
                                     "uncertainty is resolved, naming them in --sme-resolved.")
        blocked = [i for i in chosen if fs[i]["checks"]["errors"]]
        if blocked:
            raise ReadingReviewError(f"blocked by automated checks (revise the unit first, or reject them): {blocked}")
        if not chosen:
            raise ReadingReviewError("no finding approved")
        appr = {"review_id": self.id, "proposal_sha256": sha256(pf), "approved_by": by, "approved_at": _now(),
                "approved": chosen, "sme_resolved": [i for i in chosen if i in set(sme_resolved)],
                "rejected": [i for i in changes if i in rej],
                "undecided": [i for i in changes if i not in chosen and i not in rej], **decision}
        _write(self.dir / "approval.json", appr)
        self.prov.record("approval.json", producer="human", operation="approve-reading-changes", actor=by,
                         inputs=["proposal/findings.json"], note=decision["decided_by"])
        self.state["status"] = "approved"
        self.save()
        return appr

    # ---------------------------------------------------------------- Stage D: apply (deterministic)
    def _check_originals(self) -> None:
        for u in self.state["units"]:
            src = Path(u["original_source"])
            if src.exists() and sha256(src) != u["original_sha256"]:
                raise ReadingReviewError(f"the original reading {src} changed since the review started")
            if sha256(self._ud(u["n"]) / "original" / u["reading_name"]) != u["original_sha256"]:
                raise ReadingReviewError(f"the review's copy of {u['reading_name']} was modified")

    def apply(self) -> dict:
        appr = self.approval()
        pf = self.dir / "proposal" / "findings.json"
        if not appr:
            raise ReadingReviewError("no approval: nothing is applied before a person approves findings")
        if appr["proposal_sha256"] != sha256(pf):
            raise ReadingReviewError("the proposal changed after approval; approve it again")
        self._check_originals()
        fs = {f["id"]: f for f in self.findings()}
        result = {}
        for u in self.state["units"]:
            n = u["n"]
            text = self.original_text(n)
            log_ = []
            for fid in [i for i in appr["approved"] if fs[i]["unit"] == n]:
                f = fs[fid]
                a, new = f["reading_anchor"], f["proposed_text"]
                cnt = text.count(a)
                if cnt != 1:
                    log_.append({"id": fid, "status": "not_applied", "reason": f"anchor found {cnt} times after earlier "
                                 "edits", "section": f["reading_section"], "before": a, "after": None})
                    continue
                after = new if f["operation"] == "replace" else (
                    a + "\n\n" + new if f["operation"] == "insert_after" else new + "\n\n" + a)
                text = text.replace(a, after, 1)
                log_.append({"id": fid, "status": "applied", "operation": f["operation"], "section": f["reading_section"],
                             "change_type": f["change_type"], "before": a, "after": after,
                             "why": f["rationale"], "ppt_slides": f["ppt_slides"]})
            out = self.dir / "updated" / u["reading_name"]
            _write(out, text)
            self.prov.record(out, producer="agent-deterministic", operation="apply approved reading changes",
                             inputs=[self._ud(n) / "original" / u["reading_name"], "approval.json", "proposal/findings.json"],
                             note=f"applied {sum(x['status'] == 'applied' for x in log_)} of {len(log_)} approved findings")
            cf = self.dir / "changes" / f"unit{n}.json"
            _write(cf, log_)
            self.prov.record(cf, producer="agent-deterministic", operation="change log", inputs=[out])
            result[n] = {"applied": [x["id"] for x in log_ if x["status"] == "applied"],
                         "not_applied": [x["id"] for x in log_ if x["status"] != "applied"]}
        self.state["status"] = "applied"
        self.save()
        return result

    # ---------------------------------------------------------------- Stage E: validate
    def validate(self, parallel: int = 6) -> dict:
        if self.state.get("status") not in ("applied", "validated"):
            raise ReadingReviewError("apply the approved changes first")
        self._check_originals()
        from ppt_agent.plan_verifier import check_humble
        appr = self.approval()
        fs = {f["id"]: f for f in self.findings()}
        checks = {}
        for u in self.state["units"]:
            n = u["n"]
            new = (self.dir / "updated" / u["reading_name"]).read_text(encoding="utf-8")
            old = self.original_text(n)
            changes = json.loads((self.dir / "changes" / f"unit{n}.json").read_text(encoding="utf-8"))
            per = []
            for c in changes:
                if c["status"] != "applied":
                    per.append({"id": c["id"], "text_present": False, "note": c["reason"]})
                    continue
                f = fs[c["id"]]
                present = f["proposed_text"] in new
                gone = f["operation"] != "replace" or new.count(f["reading_anchor"]) < old.count(f["reading_anchor"]) \
                    or f["reading_anchor"] in f["proposed_text"]
                per.append({"id": c["id"], "text_present": present, "anchor_replaced": gone})
            old_cmds, new_cmds = set(ros2_commands(old)), ros2_commands(new)
            cmd = [{"command": c, "new": c not in old_cmds, "humble_syntax": check_humble(c) or "ok"} for c in new_cmds]
            unexpected = len(new) - len(old) - sum(len(c["after"]) - len(c["before"]) for c in changes if c["status"] == "applied")
            checks[str(n)] = {"findings": per, "commands": cmd, "unaccounted_length_change": unexpected,
                              "original_unchanged": sha256(Path(u["original_source"])) == u["original_sha256"]}
        cf = self.dir / "validation" / "checks.json"
        _write(cf, checks)
        self.prov.record(cf, producer="agent-deterministic", operation="validate: deterministic checks",
                         inputs=[self.dir / "updated" / u["reading_name"] for u in self.state["units"]]
                         + ["ppt_agent/reading_review.py", "ppt_agent/plan_verifier.py"])

        def one(u):
            n = u["n"]
            changes = json.loads((self.dir / "changes" / f"unit{n}.json").read_text(encoding="utf-8"))
            applied = [c for c in changes if c["status"] == "applied"]
            not_applied = [f for f in fs.values() if f["unit"] == n and f["change_type"] != "no_change"
                           and f["id"] not in {c["id"] for c in applied}]
            task = f"reading_alignment_u{n}"
            prompt = Template(load_prompt("reading_alignment")).safe_substitute(
                **self._common(n), reading=(self.dir / "updated" / u["reading_name"]).read_text(encoding="utf-8"),
                applied="\n".join(f"- {c['id']} ({c['section']}): {fs[c['id']]['change_needed']}" for c in applied) or "(none)",
                not_applied="\n".join(f"- {f['id']} ({f['reading_section']}): {f['change_needed']}" for f in not_applied) or "(none)")
            try:
                out = self.llm.structured(task=task, system=load_prompt("system"), user=prompt, schema=UnitAlignment)
            except Exception as e:
                self.prov.failure(task, f"{type(e).__name__}: {e}")
                raise
            return n, out, task
        with ThreadPoolExecutor(max_workers=max(1, parallel)) as ex:
            res = list(ex.map(one, self.state["units"]))
        for n, out, task in res:
            f = self.dir / "validation" / f"unit{n}_alignment.json"
            _write(f, out)
            u = self.unit(n)
            self.prov.record(f, producer="agent-model", operation=task, request_ids=self._calls(task),
                             inputs=[self.dir / "updated" / u["reading_name"], self._ud(n) / "deck_text.md",
                                     "prompts/reading_alignment.md"])
        self.state["status"] = "validated"
        self.save()
        return checks

    # ---------------------------------------------------------------- package
    def export(self, to: str | Path) -> list[Path]:
        """The updated readings go to `to` (the module's readings folder in deliverables), named after their final
        decks; the review reports (change log, alignment, unresolved items, provenance) stay with the review in
        <review>/export/, so deliverables hold only the readings."""
        if self.state.get("status") != "validated":
            raise ReadingReviewError("validate the update before exporting")
        self._check_originals()
        to = Path(to).resolve()
        rep = self.dir / "export"
        originals = {Path(u["original_source"]).resolve() for u in self.state["units"]}
        appr, fs = self.approval(), {f["id"]: f for f in self.findings()}
        written = []
        for u in self.state["units"]:
            dst = to / export_name(u)
            if dst.resolve() in originals:
                raise ReadingReviewError(f"refusing to overwrite an original reading: {dst}")
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(self.dir / "updated" / u["reading_name"], dst)
            written.append(dst)
        checks = json.loads((self.dir / "validation" / "checks.json").read_text(encoding="utf-8"))
        al = {u["n"]: json.loads((self.dir / "validation" / f"unit{u['n']}_alignment.json").read_text(encoding="utf-8"))
              for u in self.state["units"]}
        # change log
        L = [f"# Change log: {self.id}", "", f"Approved by {appr['approved_by']} at {appr['approved_at']} "
             f"({len(appr['approved'])} findings approved, {len(appr['rejected'])} rejected, {len(appr['undecided'])} "
             "not decided). Original readings are unchanged; the updated readings were exported to " + f"`{rel(to)}`.", ""]
        for u in self.state["units"]:
            ch = json.loads((self.dir / "changes" / f"unit{u['n']}.json").read_text(encoding="utf-8"))
            L += [f"## {u['label']}: `{u['reading_name']}`", ""]
            if not ch:
                L += ["No approved changes.", ""]
            for c in ch:
                L += [f"### {c['id']} ({c['status']}) · {c['section']}", ""]
                if c["status"] != "applied":
                    L += [f"Not applied: {c['reason']}", ""]
                    continue
                L += [f"- **Type:** {c['change_type']} · **operation:** {c['operation']} · **deck slides:** "
                      f"{', '.join(map(str, c['ppt_slides'])) or '—'}", f"- **Why:** {c['why']}", "", "**Original:**", "",
                      _fence(c["before"]), "", "**Updated:**", "", _fence(c["after"]), ""]
        written.append(_emit(rep / "CHANGELOG.md", L))
        # alignment report
        L = [f"# Reading-to-PPT alignment report: {self.id}", "",
             "Produced by the agent's `reading_alignment` model stage comparing each UPDATED reading with its final deck, "
             "plus deterministic checks. This is a text comparison: commands were checked only for ROS 2 Humble CLI "
             "syntax (static), not executed.", ""]
        for u in self.state["units"]:
            a, c = al[u["n"]], checks[str(u["n"])]
            L += [f"## {u['label']}: `{u['reading_name']}` vs `{u['deck_name']}`", "", a["summary"], "",
                  "| Finding | Resolved (agent) | Text present (check) | Note |", "|---|---|---|---|"]
            present = {x["id"]: x for x in c["findings"]}
            L += [f"| {fc['finding_id']} | {'yes' if fc['resolved'] else '**no**'} | "
                  f"{'yes' if present.get(fc['finding_id'], {}).get('text_present') else '**no**'} | {_c(fc['note'])} |"
                  for fc in a["finding_checks"]]
            L += ["", "| Topic | Deck slides | Reading section | Status | Note |", "|---|---|---|---|---|"]
            L += [f"| {_c(i['topic'])} | {', '.join(map(str, i['ppt_slides'])) or '—'} | {_c(i['reading_section'])} | "
                  f"{'**' + i['status'] + '**' if i['status'] == 'still_different' else i['status']} | {_c(i['note'])} |"
                  for i in a["items"]]
            bad = [x for x in c["commands"] if x["humble_syntax"] != "ok"]
            L += ["", f"Commands in the updated reading: {len(c['commands'])} ({sum(x['new'] for x in c['commands'])} new or "
                  f"changed); static Humble-syntax issues: {len(bad)}" + (":" if bad else ".")]
            L += [f"- `{x['command']}`: {x['humble_syntax']}" for x in bad]
            if c["unaccounted_length_change"]:
                L.append(f"- **Text length differs from the approved edits by {c['unaccounted_length_change']} characters.**")
            L.append("")
        written.append(_emit(rep / "ALIGNMENT_REPORT.md", L))
        # unresolved
        L = [f"# Unresolved issues and subject-matter review: {self.id}", ""]
        for u in self.state["units"]:
            a = al[u["n"]]
            items = [f"- Still different: {i['topic']} (deck {', '.join(map(str, i['ppt_slides']))}; {i['reading_section']}): {i['note']}"
                     for i in a["items"] if i["status"] == "still_different"]
            items += [f"- {x}" for x in a["unresolved"]]
            items += [f"- {fc['finding_id']} not resolved: {fc['note']}" for fc in a["finding_checks"] if not fc["resolved"]]
            uf = [f for f in fs.values() if f["unit"] == u["n"]]
            items += [f"- {f['id']} is unresolved (no edit proposed): {f['change_needed']} {f['uncertainty']}".rstrip()
                      for f in uf if f.get("disposition") == "unresolved"]
            items += [f"- {f['id']} needs subject-matter review ({'approved' if f['id'] in appr['approved'] else 'not approved'}): "
                      f"{f['uncertainty'] or f['change_needed']}" for f in uf if f["requires_sme_review"]]
            items += [f"- {i} was rejected: {fs[i]['change_needed']}" for i in appr["rejected"] if fs[i]["unit"] == u["n"]]
            items += [f"- {i} was not decided: {fs[i]['change_needed']}" for i in appr["undecided"] if fs[i]["unit"] == u["n"]]
            L += [f"## {u['label']}", ""] + (items or ["None."]) + [""]
        written.append(_emit(rep / "UNRESOLVED.md", L))
        # provenance
        by = {}
        for e in self.prov.entries():
            by.setdefault(e["producer"] or "failed", []).append(e)
        L = [f"# Provenance report: {self.id}", "",
             "| Producer | What it did |", "|---|---|",
             f"| agent-model | {len(by.get('agent-model', []))} artifacts from model stages: comparisons/proposals "
             "(`reading_compare`, `reading_revise`) and post-update alignment (`reading_alignment`) |",
             f"| agent-deterministic | {len(by.get('agent-deterministic', []))} artifacts: input copies, deck-text extraction, "
             "correction-record compilation, finding numbering and checks, applying approved edits, validation checks |",
             f"| human | {len(by.get('human', []))}: approval of findings ({appr['approved_by']}, {appr.get('decided_by')}) |",
             f"| orchestrator (Claude Code) | invoked the agent commands (`invoked_by` below); wrote no reading text |", "",
             "Inputs that changed after use: " + (", ".join(f"{s['input']} (for {s['artifact']})" for s in self.prov.stale_inputs())
                                                  or "none"), "", self.prov.summary_md("Full manifest")]
        written.append(_emit(rep / "PROVENANCE.md", L))
        L = [f"# Updated readings: {self.id}", "", "Updated copies of the readings, aligned with the final decks after "
             "approved changes. The originals are unchanged. **Pending review and acceptance.**", "",
             "| File | Contents |", "|---|---|", f"| `{rel(to)}` | updated readings (named after the final decks) |",
             "| `CHANGELOG.md` | every applied change with original and updated text |",
             "| `ALIGNMENT_REPORT.md` | updated reading vs final deck, per unit |",
             "| `UNRESOLVED.md` | remaining differences and items for subject-matter review |",
             "| `PROVENANCE.md` | who produced what: agent model, agent code, orchestrator, human |"]
        written.append(_emit(rep / "README.md", L))
        self.prov.record(rep / "README.md", producer="agent-deterministic", operation="export package",
                         inputs=[self.dir / "updated" / u["reading_name"] for u in self.state["units"]])
        return written


def _tri(vals: list) -> str:
    if all(v is True for v in vals):
        return "yes"
    if any(v is False for v in vals):
        return "NO"
    return "yes for every file that could be read (see below)"



def export_name(unit: dict) -> str:
    """Deck-matching reading name: Module4_Unit1_Understanding_SLAM.pptx -> Unit_1_Understanding_SLAM.md."""
    m = re.match(r"Module\d+_Unit(\d+)_(.+)\.pptx$", Path(unit.get("deck_name") or "").name)
    return f"Unit_{m.group(1)}_{m.group(2)}.md" if m else unit["reading_name"]

def _emit(path: Path, lines: list[str]) -> Path:
    _write(path, "\n".join(lines) + "\n")
    return path


def _fence(s: str) -> str:
    tick = "````" if "```" in s else "```"
    return f"{tick}text\n{s}\n{tick}"


def _c(s) -> str:
    return " ".join(str(s).split()).replace("|", "\\|")
