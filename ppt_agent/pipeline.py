"""Pipeline orchestration. Every stage persists its artifact in the run directory:

runs/<run_id>/
  run.json                 state, settings (masked), timestamps
  01_document.json         parsed reading material (blocks with ids)
  02_analysis.json         objectives, concepts, activities, gaps ...
  03_plan/                 slide_plan.json, slide_plan.md, validation.json, approval.json
  04_content/              slide_NN.json (+ title_overrides.json)
  05_visuals/              illustrations + source images
  06_render/               deck.pptx, deck.spec.json, deck.manifest.json
  07_qa/                   png/, measure.json, qa.json, contact_sheet.png
  report/                  quality_report.md / .json
  output/                  final exported deck
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import shutil
from pathlib import Path

from ppt_agent import content_generator as CG
from ppt_agent.config import RUNS_DIR, Settings, load_profile, load_settings, load_theme
from ppt_agent.contact_sheet import build_contact_sheet
from ppt_agent.document import Document
from ppt_agent.document_analyzer import analyze
from ppt_agent.input_parser import fetch_remote_images, parse_document
from ppt_agent.beginner_checks import (content_ledger_findings, plan_findings as beginner_plan_findings,
                                       slide_findings as beginner_slide_findings)
from ppt_agent.pedagogical_validator import validate_plan
from ppt_agent.ppt_renderer import render_pptx
from ppt_agent.quality_checker import check_deck, summarise, vision_review
from ppt_agent.render_spec import build_spec
from ppt_agent.report import write_report
from ppt_agent.schemas import CONTENT_MODELS, DocumentAnalysis, SlidePlan
from ppt_agent.slide_planner import build_plan, normalise_plan, plan_hash, plan_to_markdown, revise_plan
from ppt_agent.slide_renderer import SlideRenderUnavailable, powerpoint_available, render_and_measure
from ppt_agent.technical_validator import practical_items, source_code_report, validate_slide
from ppt_agent.visual_generator import generate_illustrations
from ppt_agent.cost_db import CostDB, CostRecorder, Pricing, write_cost_report
from ppt_agent.provenance import ACTORS, PLAN_VALIDATION_CODE, Provenance, instructed, require_human, sha256
import contextlib
import time

log = logging.getLogger("ppt_agent")


class PipelineError(RuntimeError):
    pass


def _copy_unlocked(src: Path, dst: Path) -> str:
    """Copy src to dst; if dst is open (locked) in PowerPoint, write a versioned copy next to it instead."""
    dst = Path(dst)
    try:
        shutil.copy2(src, dst)
        return str(dst)
    except PermissionError:
        alt = dst.with_name(f"{dst.stem}_{dt.datetime.now():%Y%m%d-%H%M%S}{dst.suffix}")
        shutil.copy2(src, alt)
        log.warning("%s is open in another program; exported to %s instead", dst.name, alt.name)
        return str(alt)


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


def _timed_stage(name: str):
    def deco(fn):
        def wrapper(self, *a, **kw):
            with self.timed(name):
                return fn(self, *a, **kw)
        wrapper.__name__ = fn.__name__
        wrapper.__doc__ = fn.__doc__
        return wrapper
    return deco


class Run:
    def __init__(self, run_dir: Path, settings: Settings | None = None) -> None:
        self.dir = Path(run_dir)
        self.settings = settings or load_settings()
        self._llm = None
        if not (self.dir / "run.json").exists():
            raise PipelineError(f"Not a run directory: {self.dir}")
        self.state = json.loads((self.dir / "run.json").read_text(encoding="utf-8"))
        self.profile = load_profile(self.state["profile"])
        self.theme = load_theme(self.state["theme"])
        self.prov = Provenance(self.dir)
        fh = logging.FileHandler(self.dir / "run.log", encoding="utf-8")
        fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        logging.getLogger("ppt_agent").addHandler(fh)

    # ------------------------------------------------------------ helpers
    @classmethod
    def create(cls, input_path: str, profile: str, theme: str | None = None, run_id: str | None = None,
               session_path: str | None = None) -> "Run":
        src = Path(input_path).resolve()
        if not src.exists():
            raise PipelineError(f"Input not found: {src}")
        prof = load_profile(profile)
        run_id = run_id or f"{dt.datetime.now():%Y%m%d-%H%M%S}_{prof.id}"
        d = RUNS_DIR / run_id
        if (d / "run.json").exists():
            raise PipelineError(f"Run {run_id} already exists")
        (d / "input").mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, d / "input" / src.name)
        state = {"run_id": run_id, "input": str(d / "input" / src.name), "original_input": str(src),
                 "profile": prof.id, "theme": theme or prof.theme, "created": _now(), "stages": {}}
        prov = Provenance(d)
        if session_path:
            from ppt_agent.session import load_session, session_origin
            state["session"] = load_session(session_path)
            state["session_origin"] = session_origin(session_path, state["session"])
            shutil.copy2(session_path, d / "input" / "session.toml")
        _write(d / "run.json", state)
        prov.record(d / "input" / src.name, producer="agent-deterministic", operation="create-run: copy reading",
                    inputs=[src])
        if session_path:
            o = state["session_origin"]
            prov.record(d / "input" / "session.toml", producer="agent-deterministic",
                        operation="create-run: copy session spec", inputs=[Path(session_path).resolve()],
                        note=f"session origin: {o['kind']}; verified={o['verified']}; {o['note']}")
        return cls(d)

    # ------------------------------------------------------------ provenance helpers
    def _calls_since(self, mark: int) -> list[dict]:
        log_ = getattr(self.llm, "call_log", [])
        return [{k: c.get(k) for k in ("task", "status", "request_db_id", "response_id", "model")}
                for c in log_[mark:] if c.get("status") in ("success", "cache_hit")]

    def _mark(self) -> int:
        return len(getattr(self.llm, "call_log", []))

    def _profile_inputs(self) -> list[Path]:
        from ppt_agent.config import CONFIG_DIR, ROOT
        import tomllib
        pf = CONFIG_DIR / "profiles" / f"{self.state['profile']}.toml"
        out = [pf]
        with open(pf, "rb") as fh:
            syl = tomllib.load(fh).get("syllabus")
        if syl and (ROOT / syl).exists():
            out.append(ROOT / syl)
        if self.p("input", "session.toml").exists():
            out.append(self.p("input", "session.toml"))
        return out

    @staticmethod
    def _prompts(*names: str) -> list[str]:
        return [f"prompts/{n}.md" for n in ("system", *names)]

    def save_state(self, stage: str | None = None, **info) -> None:
        if stage:
            self.state["stages"][stage] = {"at": _now(), **info}
        _write(self.dir / "run.json", self.state)

    @property
    def llm(self):
        if self._llm is None:
            from ppt_agent.llm import LLM
            self._llm = LLM(self.settings, recorder=CostRecorder(self.state["run_id"], self.cost_db))
            self.cost_db.upsert_run(self.state["run_id"], profile=self.state["profile"],
                                    text_model=self.settings.model, image_model=self.settings.image_model)
        return self._llm

    @property
    def cost_db(self) -> CostDB:
        if getattr(self, "_cost_db", None) is None:
            self._cost_db = CostDB(self.dir.parent / "costs.sqlite")  # one DB per runs/ folder
        return self._cost_db

    @contextlib.contextmanager
    def timed(self, stage: str):
        """Record wall-clock time of a pipeline stage (excludes time waiting for human approval)."""
        started, t0 = _now(), time.time()
        try:
            yield
        finally:
            d = time.time() - t0
            self.cost_db.add_stage(self.state["run_id"], stage, started, d)
            self.state.setdefault("timings", []).append({"stage": stage, "at": started, "seconds": round(d, 1)})
            self.save_state()

    def set_llm(self, llm) -> None:  # tests inject FakeLLM
        self._llm = llm

    def p(self, *parts) -> Path:
        return self.dir.joinpath(*parts)

    def document(self) -> Document:
        return Document.model_validate_json(self.p("01_document.json").read_text(encoding="utf-8"))

    def analysis(self) -> DocumentAnalysis:
        return DocumentAnalysis.model_validate_json(self.p("02_analysis.json").read_text(encoding="utf-8"))

    def plan(self) -> SlidePlan:
        return SlidePlan.model_validate_json(self.p("03_plan", "slide_plan.json").read_text(encoding="utf-8"))

    # ------------------------------------------------------------ stages
    @_timed_stage("parse")
    def parse(self) -> Document:
        doc = parse_document(self.state["input"], asset_dir=str(self.p("05_visuals", "source_images")))
        if self.settings.img("fetch_source_images", True):
            doc.warnings += fetch_remote_images(doc, str(self.p("05_visuals", "source_images")))
        _write(self.p("01_document.json"), doc)
        self.prov.record("01_document.json", producer="agent-deterministic", operation="parse",
                         inputs=[Path(self.state["input"]), "ppt_agent/input_parser/__init__.py"])
        self.save_state("parse", stats=doc.stats(), warnings=doc.warnings)
        log.info("parsed %s: %s", doc.title, doc.stats())
        return doc

    @_timed_stage("analysis")
    def analyze(self) -> DocumentAnalysis:
        doc = self.document()
        mark = self._mark()
        try:
            analysis, warnings = analyze(doc, self.profile, self.llm, self.settings)
        except Exception as e:
            self.prov.failure("analyze", f"{type(e).__name__}: {e}", inputs=["01_document.json"])
            raise
        _write(self.p("02_analysis.json"), analysis)
        self.prov.record("02_analysis.json", producer="agent-model", operation="analyze",
                         request_ids=self._calls_since(mark),
                         inputs=["01_document.json", *self._prompts("analyze"), *self._profile_inputs()])
        self.save_state("analyze", objectives=len(analysis.learning_objectives), concepts=len(analysis.concepts),
                        activities=len(analysis.activities), gaps=len(analysis.gaps), warnings=warnings)
        return analysis

    @_timed_stage("planning")
    def make_plan(self, salt: str = "") -> SlidePlan:
        doc, analysis = self.document(), self.analysis()
        session = self.state.get("session")
        mark = self._mark()
        try:
            plan, warnings = build_plan(doc, analysis, self.profile, self.settings, self.llm, salt=salt, session=session)
        except Exception as e:
            self.prov.failure("plan", f"{type(e).__name__}: {e}", inputs=["01_document.json", "02_analysis.json"])
            raise
        self._store_plan(plan, warnings, note="generated", producer="agent-model", operation="plan",
                         request_ids=self._calls_since(mark),
                         inputs=["01_document.json", "02_analysis.json",
                                 *self._prompts("plan", "teaching_standards"), *self._profile_inputs()])
        from ppt_agent.session import timing_findings
        timing = [f for f in timing_findings(plan, session) if f["severity"] == "error"]
        if timing:  # one automatic correction of timing/coverage errors, then hand to the reviewer
            log.info("plan timing errors %s; requesting one automatic revision", [f["message"] for f in timing])
            plan, _ = self.revise("Fix the session-timing problems listed in the validation findings without "
                                  "changing the teaching content more than necessary.", salt="auto-timing")
        return plan

    # ------------------------------------------------------------ review rounds
    def review_rounds(self) -> list[dict]:
        """One entry per whole-deck review: {round, plan_sha256, findings: [...]} (03_plan/reviews/round<N>_findings.json)."""
        d = self.p("03_plan", "reviews")
        out = []
        n = 1
        while (d / f"round{n}_findings.json").exists():
            out.append(json.loads((d / f"round{n}_findings.json").read_text(encoding="utf-8")))
            n += 1
        return out

    def cold_read_status(self) -> dict | None:
        """The stored plan-stage cold read, if it was made for the CURRENT plan: {blocking: [...], reviewed: n}."""
        f = self.p("03_plan", "cold_read.json")
        if not f.exists():
            return None
        d = json.loads(f.read_text(encoding="utf-8"))
        if d.get("plan_sha256") != plan_hash(self.plan()):
            return {"stale": True, "blocking": [], "reviewed": 0}
        return {"stale": False, "blocking": d.get("blocking", []), "reviewed": len(d.get("reviews", {}))}

    @_timed_stage("cold_read")
    def cold_read(self, salt: str = "") -> dict:
        """A beginner reads every slide cold (earlier slides + this one, never notes or later slides). Only a critical
        finding on a slide that gives no context blocks an instruction-based approval; the rest is advisory.
        One model call per slide."""
        from ppt_agent import learner_reviewer as lr
        plan = self.plan()
        mark = self._mark()
        reviews = lr.review_deck(plan, self.current_contents(), self.profile, self.llm, salt=salt)
        calls = self._calls_since(mark)
        blocking = lr.blocking_slides(reviews)
        _write(self.p("03_plan", "cold_read.json"), {"plan_sha256": plan_hash(plan), "reviewed_at": _now(),
                                                    "blocking": blocking,
                                                    "reviews": {str(n): r.model_dump() for n, r in sorted(reviews.items())}})
        (self.p("03_plan") / "cold_read.md").write_text(lr.report_md(plan, reviews), encoding="utf-8")
        self.prov.record("03_plan/cold_read.json", producer="agent-model", operation="cold read", request_ids=calls,
                         inputs=["03_plan/slide_plan.json", *self._prompts("learner_review"), *self._profile_inputs()])
        self.prov.record("03_plan/cold_read.md", producer="agent-deterministic", operation="cold read: report",
                         inputs=["03_plan/cold_read.json"])
        self.save_state("cold_read", slides=len(reviews), blocking=len(blocking))
        return {"reviewed": len(reviews), "blocking": blocking}

    def review_status(self) -> dict:
        """Is the CURRENT plan reviewed? A review of an earlier version does not count."""
        rounds = self.review_rounds()
        cur = plan_hash(self.plan())
        current = [r for r in rounds if r["plan_sha256"] == cur]
        if not rounds:
            state = "not_reviewed"
        elif current:
            state = "current_plan_reviewed"
        else:
            state = "earlier_version_reviewed_only"
        last_ledger = None
        for r in rounds:
            lf = self.p("03_plan", "reviews", f"round{r['round']}_ledger.json")
            if lf.exists():
                last_ledger = json.loads(lf.read_text(encoding="utf-8"))
        open_now = current[-1]["findings"] if current else []
        return {"state": state, "rounds": len(rounds), "plan_sha256": cur,
                "current_review_round": current[-1]["round"] if current else None,
                "open_findings_on_current_plan": len(open_now),
                "open_high": sum(f["priority"] == "high" for f in open_now),
                "unresolved_from_last_revision": (last_ledger or {}).get("unresolved", [])}

    @_timed_stage("deck_review")
    def review(self, salt: str = "", force: bool = False) -> "DeckReview":
        """Whole-deck pedagogical/technical review of the CURRENT plan (+ current slide content, if any).
        Each call is a new round; findings get deterministic ids R<round>-..."""
        from ppt_agent.deck_reviewer import review_deck, review_findings, review_report_md
        plan = self.plan()
        ph = plan_hash(plan)
        rounds = self.review_rounds()
        if rounds and rounds[-1]["plan_sha256"] == ph and not force:
            raise PipelineError(f"This plan version was already reviewed (round {rounds[-1]['round']}); "
                                "pass force to review it again.")
        rno = len(rounds) + 1
        mark = self._mark()
        try:
            review = review_deck(plan, self.current_contents(), self.document(), self.profile, self.state.get("session"),
                                 self.llm, salt=salt)
        except Exception as e:
            self.prov.failure(f"review round {rno}", f"{type(e).__name__}: {e}", inputs=["03_plan/slide_plan.json"])
            raise
        calls = self._calls_since(mark)
        findings = review_findings(review, rno)
        rd = self.p("03_plan", "reviews")
        title = (self.state.get("session") or {}).get("title") or plan.deck_title
        inputs = ["03_plan/slide_plan.json", "01_document.json", *self._prompts("deck_review", "teaching_standards"),
                  *self._profile_inputs()]
        _write(rd / f"round{rno}.json", review)
        self.prov.record(f"03_plan/reviews/round{rno}.json", producer="agent-model", operation=f"review round {rno}",
                         request_ids=calls, inputs=inputs)
        _write(rd / f"round{rno}_findings.json", {"round": rno, "plan_sha256": ph, "reviewed_at": _now(),
                                                  "findings": findings})
        self.prov.record(f"03_plan/reviews/round{rno}_findings.json", producer="agent-deterministic",
                         operation=f"review round {rno}: number findings",
                         inputs=[f"03_plan/reviews/round{rno}.json", "ppt_agent/deck_reviewer.py"])
        report = review_report_md(review, plan, title, round_no=rno)
        _write(rd / f"round{rno}_report.md", report)
        # latest review also at the historical locations (compatibility)
        _write(self.p("03_plan", "review.json"), review)
        _write(self.p("03_plan", "review_report.md"), report)
        for f in ("03_plan/review.json", "03_plan/review_report.md", f"03_plan/reviews/round{rno}_report.md"):
            self.prov.record(f, producer="agent-deterministic", operation=f"review round {rno}: report",
                             inputs=[f"03_plan/reviews/round{rno}.json"])
        self.save_state("review", round=rno, slides=len(review.slides), plan_sha256=ph,
                        issues=sum(len(s.issues) for s in review.slides) + len(review.sequence_issues),
                        findings=len(findings))
        self.write_review_checkpoint()
        return review

    @_timed_stage("plan_revision")
    def revise(self, feedback: str, salt: str = "", with_review: bool = False) -> tuple[SlidePlan, str]:
        """Revise the plan. with_review: answer EVERY finding of the review of the current plan (ledger recorded)."""
        from ppt_agent.deck_reviewer import finding_ledger, review_to_feedback, revision_summary_md
        from ppt_agent.review_schemas import DeckReview
        doc = self.document()
        old = self.plan()
        findings = json.loads(self.p("03_plan", "validation.json").read_text(encoding="utf-8"))
        review, rnd = None, None
        if with_review:
            rounds = self.review_rounds()
            if not rounds or rounds[-1]["plan_sha256"] != plan_hash(old):
                raise PipelineError("--with-review needs a review of the CURRENT plan; run `review-deck` first.")
            rnd = rounds[-1]
            review = DeckReview.model_validate_json(
                self.p("03_plan", "reviews", f"round{rnd['round']}.json").read_text(encoding="utf-8"))
            feedback = (feedback + "\n\n" if feedback else "") + review_to_feedback(review, round_no=rnd["round"])
        mark = self._mark()
        try:
            plan, rev, warnings = revise_plan(old, feedback, findings, doc, self.profile, self.llm,
                                              session=self.state.get("session"), salt=salt)
        except Exception as e:
            self.prov.failure("revise_plan", f"{type(e).__name__}: {e}", inputs=["03_plan/slide_plan.json"])
            raise
        calls = self._calls_since(mark)
        inputs = ["03_plan/slide_plan.json", "03_plan/validation.json", "01_document.json",
                  *self._prompts("revise_plan", "teaching_standards"), *self._profile_inputs()]
        if rnd:
            inputs.append(f"03_plan/reviews/round{rnd['round']}.json")
        ledger = finding_ledger(rnd["findings"], rev) if rnd else None
        self._store_plan(plan, warnings, note=f"revised: {feedback[:200]}", producer="agent-model",
                         operation="revise_plan" + (f" (answering review round {rnd['round']})" if rnd else ""),
                         request_ids=calls, inputs=inputs)
        _write(self.p("03_plan", "revision.json"), rev.model_dump(exclude={"plan"}))
        self.prov.record("03_plan/revision.json", producer="agent-model", operation="revise_plan", request_ids=calls,
                         inputs=inputs)
        if ledger is not None:
            _write(self.p("03_plan", "reviews", f"round{rnd['round']}_ledger.json"), ledger)
            self.prov.record(f"03_plan/reviews/round{rnd['round']}_ledger.json", producer="agent-deterministic",
                             operation="finding ledger", inputs=["03_plan/revision.json",
                                                                 f"03_plan/reviews/round{rnd['round']}_findings.json"])
        _write(self.p("03_plan", "revision_summary.md"), revision_summary_md(old, plan, rev, review, ledger))
        self.prov.record("03_plan/revision_summary.md", producer="agent-deterministic", operation="revision summary",
                         inputs=["03_plan/revision.json", "03_plan/slide_plan.json"])
        self.write_review_checkpoint()
        return plan, rev.change_summary

    def review_cycle(self, feedback: str = "") -> dict:
        """The complete agent review workflow: review the current plan (unless already reviewed), revise answering
        every finding, then review the REVISED plan. Result: review_checkpoint.md for the human approval."""
        st = self.review_status()
        if st["state"] != "current_plan_reviewed":
            self.review()
        self.revise(feedback, with_review=True)
        self.review()
        return self.review_status()

    def reload_edited_plan(self, actor: str | None = None, reason: str = "") -> SlidePlan:
        """Re-validate slide_plan.json. Unchanged content -> recorded as 'revalidated' (no new version, approval kept).
        Content that differs from the last agent-recorded version is an EDIT: the editor (human|orchestrator) and a
        reason are required and recorded."""
        f = self.p("03_plan", "slide_plan.json")
        last = self.prov.last_hash("03_plan/slide_plan.json")
        unchanged = last is not None and sha256(f) == last
        if not unchanged and (actor not in ACTORS or not reason.strip()):
            base = "differs from the last agent-recorded version" if last else "has no recorded provenance baseline"
            raise PipelineError(f"03_plan/slide_plan.json {base}. Re-validating it records an edit: give the editor "
                                f"(--actor {'|'.join(ACTORS)}) and --reason.")
        plan, warnings = normalise_plan(self.plan(), self.document(), self.state.get("session"))
        if unchanged:
            self._store_plan(plan, warnings, note="revalidated (content unchanged)", producer="agent-deterministic",
                             operation="reload-plan: revalidate", inputs=["03_plan/slide_plan.json"], new_version=False)
        else:
            self._store_plan(plan, warnings, note=f"edited by {actor}: {reason.strip()}", producer=actor,
                             operation="reload-plan: external edit", actor=actor, inputs=["03_plan/slide_plan.json"],
                             previous_sha256=last, edit_note=reason.strip())
        return plan

    def _store_plan(self, plan: SlidePlan, warnings: list[str], note: str, *, producer: str = "agent-model",
                    operation: str = "plan", request_ids=(), inputs=(), actor: str | None = None,
                    new_version: bool = True, previous_sha256=..., edit_note: str = "") -> None:
        doc, analysis = self.document(), self.analysis()
        session = self.state.get("session")
        from ppt_agent.session import timing_findings, timing_guide_md
        findings = validate_plan(plan, analysis, doc, self.settings) + timing_findings(plan, session)
        findings += beginner_plan_findings(plan, analysis, doc, self.profile, self.settings)
        findings += [{"severity": "warning", "code": "plan_normalised", "message": w, "slide": None} for w in warnings]
        d = self.p("03_plan")
        hist = d / "history"
        if (d / "slide_plan.json").exists() and new_version:
            hist.mkdir(parents=True, exist_ok=True)
            shutil.copy2(d / "slide_plan.json", hist / f"slide_plan_{dt.datetime.now():%H%M%S%f}.json")
        _write(d / "slide_plan.json", plan)
        self.prov.record("03_plan/slide_plan.json", producer=producer, operation=operation, request_ids=request_ids,
                         inputs=inputs, actor=actor, note=edit_note, previous_sha256=previous_sha256)
        _write(d / "validation.json", findings)
        _write(d / "slide_plan.md", plan_to_markdown(plan, doc, findings, analysis, session))
        derived = ["03_plan/validation.json", "03_plan/slide_plan.md"]
        if session:
            _write(d / "instructor_timing_guide.md", timing_guide_md(plan, session, doc))
            derived.append("03_plan/instructor_timing_guide.md")
        from ppt_agent.plan_verifier import verify
        report, n_issues = verify(plan, doc)
        _write(d / "verification.md", report)
        derived.append("03_plan/verification.md")
        for f in derived:
            self.prov.record(f, producer="agent-deterministic", operation=f"{operation}: derive",
                             inputs=["03_plan/slide_plan.json", "01_document.json", "02_analysis.json",
                                     *PLAN_VALIDATION_CODE])
        ap = d / "approval.json"
        if ap.exists() and json.loads(ap.read_text(encoding="utf-8")).get("plan_sha256") != plan_hash(plan):
            ap.unlink()  # any content change requires a fresh approval (an unchanged revalidation keeps it)
        self.save_state("plan", slides=len(plan.slides), note=note, producer=producer,
                        errors=sum(f["severity"] == "error" for f in findings),
                        warnings=sum(f["severity"] == "warning" for f in findings))
        if self.review_rounds():
            self.write_review_checkpoint()

    def approve(self, by: str = "reviewer", accept_unreviewed: bool = False, instruction: str | None = None) -> dict:
        """Human decision. Refused when invoked by the orchestrator without the user's instruction or a human
        authorisation, and when only an earlier version of the plan was reviewed (unless accept_unreviewed is given
        explicitly). On a quoted instruction the orchestrator may approve only a plan whose CURRENT version was
        reviewed, with no open high-priority review finding and no validation error."""
        plan = self.plan()
        try:
            decision = require_human("approve", self.state["run_id"], instruction)
        except PermissionError as e:
            raise PipelineError(str(e)) from e
        status = self.review_status()
        findings = json.loads(self.p("03_plan", "validation.json").read_text(encoding="utf-8"))
        errors = [f for f in findings if f["severity"] == "error"]
        if instructed(decision):
            gate = []
            if accept_unreviewed:
                gate.append("--accept-unreviewed is reserved for the person")
            if status["state"] != "current_plan_reviewed":
                gate.append(f"the current plan is not reviewed ({status['state']})")
            if status["open_high"]:
                gate.append(f"{status['open_high']} high-priority finding(s) open on the current plan")
            if errors:
                gate.append(f"{len(errors)} validation error(s)")
            cr = self.cold_read_status()
            if cr and cr["blocking"]:
                gate.append(f"the cold read found slide(s) {cr['blocking']} with no context for a beginner")
            if gate:
                raise PipelineError("Instruction-based approval refused: " + "; ".join(gate) + ". Run another agent "
                                    "review cycle, or leave the decision to the person.")
        if status["state"] == "earlier_version_reviewed_only" and not accept_unreviewed:
            raise PipelineError("Only an earlier version of this plan was reviewed; the current plan has not been "
                                "reviewed. Run `review-deck` (or `review-cycle`), or approve with --accept-unreviewed.")
        approval = {"approved_by": by, "approved_at": _now(), "plan_sha256": plan_hash(plan),
                    "slides": len(plan.slides), "open_errors": len(errors), "review_status": status,
                    "accepted_unreviewed": bool(accept_unreviewed and status["state"] != "current_plan_reviewed"),
                    **decision}
        _write(self.p("03_plan", "approval.json"), approval)
        self.prov.record("03_plan/approval.json", producer="human", operation="approve", actor=by,
                         inputs=["03_plan/slide_plan.json"], note=decision["decided_by"])
        self.save_state("approve", by=by)
        return approval

    def _owner_decision_sections(self, plan: SlidePlan) -> list[str]:
        """What the owner must see before approving (improvement spec): learner story, core and supporting topics, the
        quiz split, shortened topics, proposed hands-on, and hands-on gaps. Empty parts say so explicitly."""
        L: list[str] = []
        try:
            an = self.analysis()
        except Exception:   # analysis not available (older runs)
            an = None
        if an is not None:
            story = an.learner_story
            L += ["## Learner story (analysis)", ""]
            if story.steps:
                L += ["| Step | Need | Question | Terms introduced |", "|---|---|---|---|"]
                L += [f"| {x.id} | {x.need} | {x.question} | {', '.join(x.terms) or '—'} |" for x in story.steps]
                L += ["", "Term order: " + " > ".join(story.term_order)]
            else:
                L.append("The analysis has no learner story (written before the improvement spec).")
            core = [c.name for c in an.concepts if c.tier == "core"]
            ena = [c.name for c in an.concepts if c.tier == "enabling"]
            sup = [c.name for c in an.concepts if c.tier == "supporting"]
            L += ["", "## Objectives and topic levels", "",
                  "| Objective | Label | Core | Enabling | Supporting |", "|---|---|---|---|---|"]
            for o in an.objectives:
                mine = [c for c in an.concepts if c.objective_id == o.id]
                cell = lambda tier: ", ".join(c.name for c in mine if c.tier == tier) or "—"  # noqa: E731
                L.append(f"| {o.id} | {o.label} | {cell('core')} | {cell('enabling')} | {cell('supporting')} |")
            L += ["", f"**Core topics ({len(core)} of {len(an.concepts)}):** {', '.join(core) or '—'}  ",
                  f"**Enabling topics ({len(ena)}):** {', '.join(ena) or '—'}  ",
                  f"**Supporting topics ({len(sup)}):** {', '.join(sup) or '—'}", ""]
            L += ["## Hands-on gaps (topics with no hands-on in the reading)", ""]
            L += [f"- {g.concept_id}: {g.description}" for g in an.hands_on_gaps] or ["- none"]
            L.append("")
        L += ["## Quiz split (by objective)", ""]
        quizzes = [s for s in plan.slides if s.layout == "quiz"]
        lab = {o.id.upper(): o.label for o in an.objectives} if an is not None else {}
        for q in quizzes:
            L.append(f"- Quiz {'A' if q.part == 1 else 'B' if q.part == 2 else '?'} (slide {q.number}, "
                     f"{q.duration_minutes if q.duration_minutes is not None else '?'} min) covers: "
                     + (", ".join(f"{c} ({lab.get(c.strip().upper(), '?')})" for c in q.quiz_covers) or "—"))
        if len(quizzes) != 2:
            L.append(f"- **Expected exactly two quiz slides; the plan has {len(quizzes)}.**")
        if plan.quiz_split_note:
            L += ["", plan.quiz_split_note]
        L += ["", "## Shortened or left-out supporting topics", ""]
        L += [f"- {d.topic}: {d.reason}" for d in plan.shortened_or_deferred] or ["- none"]
        L += ["", "## Proposed hands-on (not in the reading: needs IDE test)", ""]
        prop = [s for s in plan.slides if s.hands_on_origin == "proposed"]
        L += [f"- Slide {s.number}: {s.title}" for s in prop] or ["- none"]
        extra = sum(r.extra_minutes or 0 for r in plan.objective_coverage if r.mode == "proposed")
        if prop:
            L.append(f"- Extra minutes from proposed hands-on: {extra:g}")
        L += ["", "## Hands-on coverage by objective", ""]
        if plan.objective_coverage:
            L += ["| Objective | Hands-on | Slide | Reason / extra minutes |", "|---|---|---|---|"]
            for r in plan.objective_coverage:
                L.append(f"| {r.objective_id} | {r.mode.replace('_', ' ')} | {r.slide or '—'} | "
                         f"{(r.reason or '').strip() or (f'+{r.extra_minutes:g} min' if r.extra_minutes else '—')} |")
        else:
            L.append("The plan has no hands-on coverage table.")
        if plan.prerequisites:
            L += ["", "Before you start (prerequisites): " + "; ".join(plan.prerequisites)]
        L.append("")
        return L

    def write_review_checkpoint(self) -> Path:
        """03_plan/review_checkpoint.md: every review round's findings, the revision's response to each finding,
        the review of the revised plan, and what remains open for the human approval."""
        from ppt_agent.deck_reviewer import _cell, ledger_md
        plan = self.plan()
        st = self.review_status()
        title = (self.state.get("session") or {}).get("title") or plan.deck_title
        label = {"not_reviewed": "**NOT REVIEWED**",
                 "earlier_version_reviewed_only": "**ONLY AN EARLIER VERSION WAS REVIEWED: the current plan is not reviewed**",
                 "current_plan_reviewed": f"current plan reviewed (round {st['current_review_round']})"}[st["state"]]
        L = [f"# Review checkpoint: {title}", "",
             f"- **Review status:** {label}",
             f"- **Plan:** {len(plan.slides)} content slides, {sum(s.duration_minutes or 0 for s in plan.slides):g} min, "
             f"sha256 `{st['plan_sha256'][:12]}`",
             f"- **Review rounds:** {st['rounds']}", ""]
        L += self._owner_decision_sections(plan)
        for r in self.review_rounds():
            n = r["round"]
            which = "the current plan" if r["plan_sha256"] == st["plan_sha256"] else f"plan `{r['plan_sha256'][:12]}`"
            L += [f"## Review round {n} (of {which}): {len(r['findings'])} findings", ""]
            if r["findings"]:
                L += ["| Finding | Slide | Kind | Priority | Finding | Recommendation |", "|---|---|---|---|---|---|"]
                L += [f"| {f['id']} | {f['plan_slide'] or '—'} | {f['kind']} | {f['priority']} | {_cell(f['issue'])} | "
                      f"{_cell(f['recommendation'])} |" for f in r["findings"]]
            else:
                L.append("No findings.")
            lf = self.p("03_plan", "reviews", f"round{n}_ledger.json")
            if lf.exists():
                L += ["", f"### Revision responses to round {n}", ""] + ledger_md(json.loads(lf.read_text(encoding="utf-8")))
            L.append("")
        L += ["## Remaining issues for your decision", ""]
        cur = [r for r in self.review_rounds() if r["plan_sha256"] == st["plan_sha256"]]
        if st["state"] != "current_plan_reviewed":
            L.append("- The current plan has **not** been reviewed. Run `review-deck` before approving.")
        if st["unresolved_from_last_revision"]:
            L.append("- Not fully addressed by the last revision: " + ", ".join(st["unresolved_from_last_revision"]))
        if cur:
            f2 = cur[-1]["findings"]
            for p in ("high", "medium", "low"):
                ids = [f["id"] for f in f2 if f["priority"] == p]
                if ids:
                    L.append(f"- Open findings of the latest review ({p}): " + ", ".join(ids))
        if self.p("03_plan", "revision.json").exists():
            q = json.loads(self.p("03_plan", "revision.json").read_text(encoding="utf-8")).get("unresolved_questions", [])
            L += [f"- Unresolved source question: {x}" for x in q]
        stale = self.prov.stale_inputs()
        if stale:
            L += ["", "## Inputs changed after artifacts were produced", ""]
            L += [f"- `{s['artifact']}` was produced with an earlier `{s['input']}`" for s in stale]
        last = self.prov.latest("03_plan/slide_plan.json")
        if last:
            rq = ", ".join(f"{c.get('task')}#{c.get('request_db_id') or c.get('response_id')}" for c in last["request_ids"]
                           if isinstance(c, dict)) or "none"
            L += ["", "## Provenance of the current plan", "",
                  f"- Last written by **{last['producer']}** in `{last['operation']}` ({last['action']}, {last['at']}); "
                  f"invoked by {last['invoked_by']}; model requests: {rq}.", "- Full manifest: `provenance.jsonl`."]
        out = self.p("03_plan", "review_checkpoint.md")
        _write(out, "\n".join(L) + "\n")
        return out

    def require_approval(self) -> None:
        ap = self.p("03_plan", "approval.json")
        if not ap.exists():
            raise PipelineError("The slide plan has not been approved. Review 03_plan/slide_plan.md, then run `approve`.")
        approval = json.loads(ap.read_text(encoding="utf-8"))
        if approval["plan_sha256"] != plan_hash(self.plan()):
            raise PipelineError("The slide plan changed after approval. Review and approve it again.")

    def edit_content(self, edits: dict[int, list[dict]], note: str = "") -> list[int]:
        """Exact, schema-validated edits of existing slide content (no regeneration, nothing else changes).
        edits: {plan_no: [{"path": "insight.text", "set": v} | {"path": "steps", "append": [..]} |
                          {"path": "scenario", "replace": [old, new]}]}. Recorded in 04_content/content_edits.json."""
        self.require_approval()
        plan = self.plan()
        layouts = {s.number: s.layout for s in plan.slides}
        log_f = self.p("04_content", "content_edits.json")
        history = json.loads(log_f.read_text(encoding="utf-8")) if log_f.exists() else []
        done = []
        for n, ops in edits.items():
            f = self.p("04_content", f"slide_{n:02d}.json")
            data = json.loads(f.read_text(encoding="utf-8"))
            for op in ops:
                keys = [int(k) if k.isdigit() else k for k in op["path"].split(".")]
                parent = data
                for k in keys[:-1]:
                    parent = parent[k]
                last = keys[-1]
                if "set" in op:
                    parent[last] = op["set"]
                elif "append" in op:
                    parent[last].extend(op["append"])
                elif "replace" in op:
                    old, new = op["replace"]
                    if old not in parent[last]:
                        raise ValueError(f"slide {n}: '{old}' not found in {op['path']}")
                    parent[last] = parent[last].replace(old, new)
                else:
                    raise ValueError(f"slide {n}: unknown edit {op}")
            CONTENT_MODELS[layouts[n]].model_validate(data)        # must still be valid content for the layout
            _write(f, data)
            from ppt_agent.provenance import invoking_actor
            who = invoking_actor()
            self.prov.record(f"04_content/slide_{n:02d}.json", producer=who, operation="edit-content", actor=who,
                             inputs=[f"04_content/slide_{n:02d}.json"], note=note or json.dumps(ops)[:300])
            history.append({"slide": n, "edits": ops, "note": note, "at": _now(), "by": who})
            done.append(n)
        _write(log_f, history)
        self.prov.record("04_content/content_edits.json", producer="agent-deterministic", operation="edit-content: log")
        self.save_state("content_edit", slides=done)
        return done

    def add_note(self, slide: int, text: str, note: str = "") -> dict:
        """Instructor note appended to a slide's speaker notes ('VALIDATION NOTE:') and to the timing guide.
        Written by the person or orchestrator who supplies the text; recorded as such."""
        from ppt_agent.provenance import invoking_actor
        if slide not in {s.number for s in self.plan().slides}:
            raise PipelineError(f"plan slide {slide} does not exist")
        who = invoking_actor()
        data = {str(k): v for k, v in self.notes_addenda().items()}
        data[str(slide)] = text
        _write(self.p("04_content", "notes_addenda.json"), dict(sorted(data.items(), key=lambda kv: int(kv[0]))))
        e = self.prov.record("04_content/notes_addenda.json", producer=who, operation=f"add-note slide {slide}",
                             actor=who, note=note or text[:200])
        self.save_state("notes_addenda", slides=sorted(int(k) for k in data))
        return e

    def set_timing_review(self, text: str, note: str = "") -> dict:
        """A realism review of the time allocation, shown at the top of the instructor timing guide."""
        from ppt_agent.provenance import invoking_actor
        who = invoking_actor()
        _write(self.p("03_plan", "timing_review.md"), text)
        e = self.prov.record("03_plan/timing_review.md", producer=who, operation="set-timing-review", actor=who,
                             note=note)
        self.write_timing_guide()
        return e

    def reviewer_feedback(self) -> dict[int, str]:
        """Reviewer feedback applied to slides (revise-slides / --slide-feedback); the QA fix loop must preserve it."""
        f = self.p("04_content", "reviewer_feedback.json")
        return {int(k): v for k, v in json.loads(f.read_text(encoding="utf-8")).items()} if f.exists() else {}

    @_timed_stage("slide_content")
    def generate_content(self, only: list[int] | None = None, feedback: dict[int, str] | None = None, salt: str = "",
                         persist_feedback: bool = False) -> dict:
        self.require_approval()
        plan, doc = self.plan(), self.document()
        cdir = self.p("04_content")
        cdir.mkdir(parents=True, exist_ok=True)
        if feedback and persist_feedback:
            from ppt_agent.provenance import invoking_actor
            stored = self.reviewer_feedback()
            stored.update(feedback)
            _write(cdir / "reviewer_feedback.json", {str(k): v for k, v in sorted(stored.items())})
            self.prov.record("04_content/reviewer_feedback.json", producer=invoking_actor(), actor=invoking_actor(),
                             operation="slide feedback", note=f"slides {sorted(feedback)}")
        mark = self._mark()
        try:
            labels = {o.id: o.label for o in self.analysis().objectives}
        except Exception:   # analysis missing (older runs): the quiz slide then shows the ids as written
            labels = {}
        if feedback:
            from concurrent.futures import ThreadPoolExecutor

            def work(n):
                idx = next(i for i, s in enumerate(plan.slides) if s.number == n)
                return n, CG.generate_one(plan, idx, doc, self.profile, self.llm, feedback=feedback[n], salt=salt,
                                           objective_labels=labels)
            with ThreadPoolExecutor(max_workers=self.settings.gen("max_parallel_llm_calls", 6)) as ex:
                results = dict(ex.map(work, list(feedback)))
        else:
            results = CG.generate_all(plan, doc, self.profile, self.llm, self.settings.gen("max_parallel_llm_calls", 6), only=only,
                                      objective_labels=labels)
        calls = self._calls_since(mark)
        for n, c in results.items():
            _write(cdir / f"slide_{n:02d}.json", c)
            self.prov.record(f"04_content/slide_{n:02d}.json", producer="agent-model",
                             operation="slide content" + (" (with feedback)" if feedback else ""),
                             request_ids=[x for x in calls if str(x.get("task", "")).startswith(f"content_s{n:02d}")],
                             inputs=["03_plan/slide_plan.json", "01_document.json", *self._prompts("slide_content")])
        self.save_state("content", generated=sorted(results))
        return results

    def contents(self) -> dict:
        plan = self.plan()
        out = {}
        for s in plan.slides:
            f = self.p("04_content", f"slide_{s.number:02d}.json")
            if f.exists():
                try:
                    out[s.number] = CONTENT_MODELS[s.layout].model_validate_json(f.read_text(encoding="utf-8"))
                except ValueError:  # content written for an earlier plan (layout changed) - regenerated later
                    log.info("slide %d content does not match its planned layout; ignored", s.number)
        return out

    def current_contents(self) -> dict:
        """Slide content generated for the CURRENT plan version only. Content written before the plan was last stored
        belongs to an earlier plan (same slide number, different slide) and would mislead a review."""
        pf = self.p("03_plan", "slide_plan.json")
        plan_time = pf.stat().st_mtime if pf.exists() else 0
        return {n: c for n, c in self.contents().items()
                if self.p("04_content", f"slide_{n:02d}.json").stat().st_mtime >= plan_time}

    def notes_addenda(self) -> dict[int, str]:
        """Instructor notes added after generation (e.g. results of a pre-class command validation), appended verbatim
        to that plan slide's speaker notes and to the timing guide: 04_content/notes_addenda.json {plan_no: text}."""
        f = self.p("04_content", "notes_addenda.json")
        return {int(k): v for k, v in json.loads(f.read_text(encoding="utf-8")).items()} if f.exists() else {}

    def write_timing_guide(self, plan: SlidePlan | None = None) -> None:
        session = self.state.get("session")
        if session:
            from ppt_agent.session import timing_guide_md
            try:
                contents = self.current_contents()
            except Exception:   # content not generated yet (plan-stage guide)
                contents = {}
            md = timing_guide_md(plan or self.plan(), session, self.document(), self.notes_addenda(), contents)
            review = self.p("03_plan", "timing_review.md")   # a realism review of the allocation, shown before the table
            if review.exists():
                cut = md.find("\n## ")
                block = "\n" + review.read_text(encoding="utf-8").strip() + "\n"
                md = md[:cut] + "\n" + block + md[cut:] if cut >= 0 else md + "\n" + block
            _write(self.p("03_plan", "instructor_timing_guide.md"), md)

    def title_overrides(self) -> dict[int, str]:
        f = self.p("04_content", "title_overrides.json")
        return {int(k): v for k, v in json.loads(f.read_text(encoding="utf-8")).items()} if f.exists() else {}

    def visuals(self, regenerate: bool = False, plan: SlidePlan | None = None) -> dict[int, dict]:
        """Director-selected, QA-gated illustrations. Reuses the saved result unless regenerate=True."""
        f = self.p("05_visuals", "illustrations.json")
        if f.exists() and not regenerate:
            data = json.loads(f.read_text(encoding="utf-8"))
            return {int(k): v for k, v in data["images"].items()}
        with self.timed("visuals"):
            plan = plan or self.plan()
            illus, findings, briefs = generate_illustrations(plan, self.contents(), self.document(), self.profile,
                                                             self.settings, self.llm, self.p("05_visuals"))
            _write(self.p("05_visuals", "image_briefs.json"), briefs)
            _write(f, {"images": illus, "findings": findings, "generated_at": _now()})
            self.save_state("visuals", generated=sorted(illus), briefs=len(briefs))
        return illus

    def regenerate_image(self, slide: int, feedback: str, match_slide: int | None = None) -> dict:
        """Targeted fix of one slide's illustration from reviewer feedback; all other images are kept.
        match_slide: another slide whose accepted image shows the same robot/object (consistency reference)."""
        from ppt_agent.image_director import ImageBrief
        from ppt_agent.visual_generator import regenerate_illustration
        f = self.p("05_visuals", "illustrations.json")
        data = json.loads(f.read_text(encoding="utf-8"))
        briefs = json.loads(self.p("05_visuals", "image_briefs.json").read_text(encoding="utf-8"))
        raw = next((b for b in briefs if b["slide"] == slide and b["decision"] == "illustration"), None)
        if raw is None:
            raise ValueError(f"plan slide {slide} has no generated illustration")
        match = data["images"][str(match_slide)]["path"] if match_slide else None
        prev = data["images"].get(str(slide))
        with self.timed("visuals"):
            entry, findings = regenerate_illustration(ImageBrief.model_validate(raw), self.profile, self.settings,
                                                      self.llm, self.p("05_visuals"), feedback, match)
        if prev:
            entry["replaced"] = {"path": prev["path"], "qa_verdict": prev.get("qa_verdict")}
        data["images"][str(slide)] = entry
        data["findings"] = [x for x in data.get("findings", []) if x.get("slide") != slide] + findings
        _write(f, data)
        self.save_state("visuals", regenerated_slide=slide)
        return entry

    def technical(self, plan: SlidePlan | None = None) -> tuple[list[dict], dict]:
        plan = plan or self.plan()
        doc, contents = self.document(), self.contents()
        findings = []
        for s in plan.slides:
            if s.number in contents:
                findings += validate_slide(contents[s.number], s, doc)
                findings += beginner_slide_findings(contents[s.number], s, doc, self.profile, self.settings)
        findings += content_ledger_findings(plan, {n: c for n, c in contents.items()})
        tech = {"source_code": source_code_report(doc), "practical": practical_items(plan.slides)}
        vf = self.p("05_visuals", "illustrations.json")
        if vf.exists():
            findings += json.loads(vf.read_text(encoding="utf-8")).get("findings", [])
        return findings, tech

    def render_and_qa(self, max_fix: int | None = None, vision: bool | None = None, limit: int | None = None,
                      regenerate_images: bool = False) -> dict:
        """limit: only render the first N plan slides (trial runs)."""
        self.require_approval()
        plan = self.plan()
        if limit:
            plan = plan.model_copy(update={"slides": plan.slides[:limit]})
        self.visuals(regenerate=regenerate_images, plan=plan)
        with self.timed("render_qa"):
            res = self._render_and_qa(max_fix, vision, limit)
        if not limit:
            self.write_timing_guide(plan)
        res["cost"] = self.cost_report(n_slides=res.pop("_n_slides"), name=res.pop("_name"), limit=limit)
        return res

    def cost_report(self, n_slides: int | None = None, name: str | None = None, limit: int | None = None) -> dict:
        rid = self.state["run_id"]
        fields = {k: v for k, v in dict(n_slides=n_slides, presentation_name=name, slide_limit=limit,
                                         profile=self.state["profile"], text_model=self.settings.model,
                                         image_model=self.settings.image_model).items() if v is not None}
        self.cost_db.upsert_run(rid, **fields)
        rep = write_cost_report(self.cost_db, rid, self.p("report"), Pricing())
        return {"md": rep["md"], "csv": rep["csv"], "summary": rep["summary"]}

    def _render_and_qa(self, max_fix: int | None, vision: bool | None, limit: int | None) -> dict:
        max_fix = self.settings.qa("max_fix_iterations", 2) if max_fix is None else max_fix
        vision = self.settings.qa("vision_review", True) if vision is None else vision
        plan, doc, analysis = self.plan(), self.document(), self.analysis()
        if limit:
            plan = plan.model_copy(update={"slides": plan.slides[:limit]})
        illus = self.visuals()  # produced (or reused) by render_and_qa before timing this stage
        iterations = []
        deck = self.p("06_render", "deck.pptx")
        qa = None
        vis_cache: dict[int, list[dict]] = {}      # deck slide -> vision/coherence issues of its latest render
        just_fixed: set[int] = set()               # plan slides regenerated in the previous iteration
        cold_reviews: dict = {}                    # deck slide -> latest cold-read review
        attempted: dict[tuple[int, str], int] = {}   # (plan slide, code) -> fix rounds already spent on it (spec 17.11)
        root_causes: list[dict] = []
        for it in range(max_fix + 1):
            contents = self.contents()
            missing = [s.number for s in plan.slides if s.number not in contents]
            if missing:
                raise PipelineError(f"Missing content for plan slides {missing}; run generate first.")
            spec = build_spec(plan, contents, doc, analysis, self.profile, self.theme, illus, self.title_overrides(),
                              session=self.state.get("session"), notes_addenda=self.notes_addenda())
            manifest = render_pptx(spec, deck)
            if self.settings.gen("step_builds", True):
                from ppt_agent.builds import add_step_builds
                built = add_step_builds(deck, [x.get("layout") for x in spec["slides"]])
                if built:
                    log.info("click-by-click builds added to slides %s", built)
            measure = None
            if powerpoint_available():
                try:
                    measure = render_and_measure(deck, self.p("07_qa", "png"), width=self.settings.qa("render_width", 1600))
                    _write(self.p("07_qa", "measure.json"), measure)
                except SlideRenderUnavailable as e:
                    log.warning("slide rendering unavailable: %s", e)
            tech_findings, tech = self.technical(plan)
            qa = check_deck(spec, manifest, measure, contents, plan, self.theme, self.settings, tech_findings)
            if vision and measure is not None:
                # slide-notes-drawing coherence and visual review inside the loop, so coherence errors get fixed;
                # after the first pass only the regenerated slides are reviewed again
                redo = None if it == 0 else {x["number"] for x in spec["slides"] if x.get("plan_slide") in just_fixed}
                try:
                    vis = vision_review(spec, measure, self.llm, self.settings.vision_model, only=redo)
                    for x in spec["slides"]:
                        if redo is None or x["number"] in redo:
                            vis_cache[x["number"]] = [i for i in vis if i["slide"] == x["number"]]
                except Exception as e:  # noqa: BLE001
                    log.warning("vision review failed: %s", e)
                if self.settings.qa("cold_read", True):
                    try:
                        from ppt_agent.learner_reviewer import cold_read_vision
                        cold, rv = cold_read_vision(spec, measure, plan, self.llm, self.settings.vision_model, only=redo)
                        cold_reviews.update(rv)
                        for x in spec["slides"]:
                            if redo is None or x["number"] in redo:
                                vis_cache.setdefault(x["number"], []).extend(i for i in cold if i["slide"] == x["number"])
                    except Exception as e:  # noqa: BLE001
                        log.warning("cold read failed: %s", e)
                qa = summarise(qa["issues"] + [i for v in vis_cache.values() for i in v], len(spec["slides"]),
                               qa["render_verified"])
            fixable = self._fixable(qa, spec)
            iterations.append({"errors": qa["errors"], "warnings": qa["warnings"], "fixed": sorted(fixable)})
            log.info("QA iteration %d: %d errors, %d warnings", it + 1, qa["errors"], qa["warnings"])
            if it == max_fix or not fixable:      # fixable: errors, plus notes that describe undrawn visuals
                iterations[-1]["fixed"] = []
                break
            for pn, issues in fixable.items():   # spec 17.11: a repeated error gets its root cause found before a rewrite
                for i in issues:
                    key = (pn, i["code"])
                    if key in attempted:
                        cause, kind = self._root_cause(i, pn, spec, illus)
                        i["recurring"], i["root_cause"], i["root_cause_kind"] = True, cause, kind
                        root_causes.append({"plan_slide": pn, "code": i["code"], "iteration": it + 1, "root_cause": cause,
                                            "kind": kind})
                    attempted[key] = attempted.get(key, 0) + 1
            just_fixed = set(fixable)
            self._fix(fixable, salt=f"fix{it + 1}")
        _write(self.p("07_qa", "qa.json"), qa)
        if root_causes:
            _write(self.p("07_qa", "root_causes.json"), root_causes)
        if cold_reviews:
            from ppt_agent.learner_reviewer import deck_report_md
            (self.p("07_qa") / "cold_read.md").write_text(deck_report_md(spec, cold_reviews), encoding="utf-8")
            _write(self.p("07_qa", "cold_read.json"), {str(n): r.model_dump() for n, r in sorted(cold_reviews.items())})
        sheet = None
        if measure is not None:
            imgs = [s["image"] for s in measure["slides"]]
            labels = [f"{s['number']}. {s['title'] or s['layout']}"[:48] for s in spec["slides"]]
            stat = [qa["slide_status"][n] for n in range(1, len(imgs) + 1)]
            sheet = build_contact_sheet(imgs, self.p("07_qa", "contact_sheet.png"), cols=4, thumb_w=460,
                                        labels=labels, status=stat, title=f"{plan.deck_title} — QA {'PASS' if qa['passed'] else 'FAIL'}")
        tech_findings, tech = self.technical(plan)
        from ppt_agent.cost_db import summarise_run
        cs = summarise_run(self.cost_db, self.state["run_id"])["summary"]
        usage = {k: cs[k] for k in ("text_requests", "failed_requests", "cache_hits", "input_tokens", "output_tokens",
                                     "reasoning_tokens", "images_generated", "image_attempts", "total_cost_usd")}
        usage["cost_report"] = "report/cost_report.md (estimate)" if cs["is_estimate"] else "report/cost_report.md"
        plan_findings = json.loads(self.p("03_plan", "validation.json").read_text(encoding="utf-8"))
        md, js = write_report(self.p("report"), run_info={**{k: self.state[k] for k in ("run_id", "profile", "theme", "input")},
                                                          "models": {k: v for k, v in self.settings.describe().items() if k != "api_key"}},
                              qa=qa, spec=spec, plan=plan, analysis=analysis, doc=doc, tech=tech, iterations=iterations,
                              usage=usage, contact_sheet=sheet, pptx_path=str(deck), plan_findings=plan_findings)
        self.save_state("qa", limit=limit, passed=qa["passed"], errors=qa["errors"], warnings=qa["warnings"], report=md)
        return {"qa": qa, "report": md, "report_json": js, "contact_sheet": sheet, "deck": str(deck),
                "_n_slides": len(spec["slides"]), "_name": plan.deck_title}

    def _root_cause(self, issue: dict, pn: int, spec: dict, illus: dict) -> tuple[str, str]:
        """Why did the same error survive a rewrite? Deterministic diagnosis (spec 17.11)."""
        plan = self.plan()
        ps = next((x for x in plan.slides if x.number == pn), None)
        sl = next((x for x in spec["slides"] if x.get("plan_slide") == pn), {})
        code = issue["code"]
        if ps is not None and code in ("vision_missing_referent", "vision_legend_mismatch", "label_without_drawing"):
            drawn = bool(sl.get("visual")) or (ps.layout == "diagram" and bool(sl.get("diagram")))
            if not drawn:
                return (f"Slide {pn} ('{ps.layout}' layout, plan visual '{ps.visual.kind}') has no drawing at all "
                        f"(illustration entry: {'yes' if pn in illus else 'no'}). The text refers to something that is not "
                        "drawn, and a text rewrite cannot add a drawing.", "no_drawing")
            return ("A drawing exists but the slide text refers to something it does not show.", "text_vs_drawing")
        return ("The same error remained after a rewrite; the rewrite did not address its cause.", "unknown")

    def _fixable(self, qa: dict, spec: dict) -> dict[int, list[dict]]:
        deck_to_plan = {s["number"]: s.get("plan_slide") for s in spec["slides"]}
        out: dict[int, list[dict]] = {}
        for i in qa["issues"]:
            if i.get("fixable") and i.get("slide") and (i["severity"] == "error" or i["code"] == "vision_notes_mismatch"):
                pn = deck_to_plan.get(i["slide"])
                if pn:
                    out.setdefault(pn, []).append(i)
        return out

    def _fix(self, fixable: dict[int, list[dict]], salt: str) -> None:
        plan = self.plan()
        feedback = {}
        overrides = self.title_overrides()
        reviewer = self.reviewer_feedback()
        ef = self.p("04_content", "content_edits.json")
        for e in (json.loads(ef.read_text(encoding="utf-8")) if ef.exists() else []):   # exact edits must survive too
            ops = "; ".join(f"{o['path']} -> {o.get('set', o.get('append', o.get('replace')))}" for o in e["edits"])
            reviewer[e["slide"]] = (reviewer.get(e["slide"], "") + f"\nKeep these reviewed content edits: {ops}").strip()
        for n, issues in fixable.items():
            msgs = "\n".join(f"- {i['code']}: {i['message']}" for i in issues)
            fb = (f"Reviewer requirements for this slide (must still be met after the fix):\n{reviewer[n]}\n\n"
                  if n in reviewer else "")
            layoutish = {"text_overflow", "title_too_long", "code_too_large", "table_overflow", "overlap", "dense",
                         "overflow_predicted", "out_of_bounds", "header_intrusion", "footer_intrusion", "small_font"}
            fb += "The rendered slide failed QA:\n" + msgs
            if any(i["code"] in layoutish for i in issues):
                fb += ("\nRewrite the on-slide text about 35% shorter (fewer words per item, fewer items if needed), "
                       "keep every fact accurate and keep the same structure.")
            else:
                fb += "\nFix exactly these problems. Keep every fact accurate and everything else as it is."
            for i in issues:   # spec 17.11: a repeated error is diagnosed first; the cause goes to the writer
                if i.get("recurring"):
                    fb += "\nThis problem was 'fixed' once and came back. Root cause: " + i["root_cause"]
                    if i.get("root_cause_kind") == "no_drawing":
                        fb += ("\nDo not mention, label or point to any drawing, diagram, picture, beam or grid. Say each "
                               "step in words only.")
            if any(i["code"] == "title_too_long" for i in issues):
                fb += "\nAlso provide a shorter `title` (max 32 characters)."
            if any(i["code"] == "block_id_on_slide" for i in issues):
                fb += ("\nNever write reading block ids (like B0006) in learner-facing text: say what the item is "
                       "(e.g. 'the three setup lines from the prerequisites'); citations belong only in speaker_notes.")
            if any(i["code"] in ("code_too_large",) for i in issues):
                fb += "\nShow a shorter line range of the code (at most 14 lines)."
            feedback[n] = fb
        results = self.generate_content(feedback=feedback, salt=salt)
        for n, issues in fixable.items():
            if any(i["code"] == "title_too_long" for i in issues):
                c = results.get(n)
                title = getattr(c, "title", None)
                current = overrides.get(n) or next(s.title for s in plan.slides if s.number == n)
                if title and len(title) < len(current):
                    overrides[n] = title
        _write(self.p("04_content", "title_overrides.json"), {str(k): v for k, v in overrides.items()})
        log.info("regenerated content for slides %s", sorted(fixable))

    def export(self, dest: str | None = None, allow_fail: bool = False) -> list[str]:
        qa = json.loads(self.p("07_qa", "qa.json").read_text(encoding="utf-8"))
        deck = self.p("06_render", "deck.pptx")
        name = Path(self.state["original_input"]).stem
        out = []
        suffix = "" if qa["passed"] else "_NEEDS_REVIEW"
        local = self.p("output", f"{name}{suffix}.pptx")
        local.parent.mkdir(parents=True, exist_ok=True)
        out.append(_copy_unlocked(deck, local))
        if dest:
            if not qa["passed"] and not allow_fail:
                raise PipelineError("Deck did not pass QA; not exporting to destination (use --allow-fail to override).")
            Path(dest).parent.mkdir(parents=True, exist_ok=True)
            out.append(_copy_unlocked(deck, Path(dest).resolve()))
        self.save_state("export", files=out, passed=qa["passed"])
        return out

    def regenerate_slide(self, number: int, feedback: str | None = None) -> dict:
        """Regenerate one plan slide's content (optionally with feedback) and re-run render + QA."""
        self.require_approval()
        fb = {number: feedback or "Regenerate this slide with a fresh, clearer presentation of the same content."}
        self.generate_content(feedback=fb, salt=f"regen-{_now()}")
        return self.render_and_qa()
