"""Command-line interface.

  python -m ppt_agent new <input.docx|.md|.pdf> --profile applied_iot      parse, analyse, plan
  python -m ppt_agent review <run>                                          interactive approve / revise
  python -m ppt_agent revise <run> --feedback "..."                         revise plan with feedback
  python -m ppt_agent approve <run> [--by NAME]                             approve the current plan
  python -m ppt_agent generate <run> [--export-to X.pptx] [--slide-feedback F.json]  content, visuals, render, QA
  python -m ppt_agent edit-content <run> --edits E.json  exact edits of existing slide content, then render + QA
  python -m ppt_agent regen-image <run> --slide N --feedback TEXT [--match-slide M]  fix one illustration
  python -m ppt_agent regenerate-slide <run> <plan_no> [--feedback "..."]   redo one slide, re-render, QA
  python -m ppt_agent run <input> --profile P --auto-approve [--export-to]  everything (benchmarks)
  python -m ppt_agent status <run> | profiles | themes

Module planning (agent-owned, human-approved):
  python -m ppt_agent propose-session <module> --profile P --readings R1 R2 .. [--syllabus F] [--context F]
                      [--previous-runs RUN ..] [--previous-context F] [--slot-minutes N]
  python -m ppt_agent revise-proposal <module> --feedback "..."    next proposal version
  python -m ppt_agent approve-proposal <module> --by NAME          a person approves (orchestrator: only with --instruction)
  python -m ppt_agent make-sessions <module>                       session specs from the APPROVED proposal
Plan review workflow:
  python -m ppt_agent new --session runs/_modules/<m>/sessions/unitN_session.toml --profile P --run-id ID --review-cycle
  python -m ppt_agent review-cycle <run>      review -> revise answering every finding -> review the revised plan
  python -m ppt_agent checkpoint <run>        review checkpoint: findings, responses, second review, open issues
  python -m ppt_agent provenance <run|module> provenance manifest and inputs changed since
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from ppt_agent.config import RUNS_DIR, list_profiles, list_themes, load_settings
from ppt_agent.module_planner import ModulePlan, ModulePlanError
from ppt_agent.pipeline import PipelineError, Run
from ppt_agent.reading_review import ReadingReviewError



def _instruction_args(a) -> None:
    a.add_argument("--instruction", help="the user's instruction, verbatim, when the orchestrator executes the "
                   "decision on their behalf (stored with the approval)")
    a.add_argument("--instruction-file", help="file holding the user's instruction verbatim")


def _instruction(args) -> str | None:
    if getattr(args, "instruction_file", None):
        return Path(args.instruction_file).read_text(encoding="utf-8")
    return getattr(args, "instruction", None)

def _run(arg: str) -> Run:
    p = Path(arg)
    if not p.exists():
        p = RUNS_DIR / arg
    return Run(p)


def _print_plan_summary(run: Run) -> None:
    plan = run.plan()
    findings = json.loads(run.p("03_plan", "validation.json").read_text(encoding="utf-8"))
    print(f"\nPlan: {plan.deck_title}  ({len(plan.slides)} content slides + bookends)")
    sec = None
    for s in plan.slides:
        if s.section != sec:
            sec = s.section
            print(f"  [{sec}]")
        dur = f"{s.duration_minutes:>4g}m {s.teaching_method or '':<16}" if s.duration_minutes is not None else ""
        print(f"   {s.number:>2}. {s.title:<46} {s.layout:<15} {dur}{s.visual.kind}")
    if findings:
        print("\nValidation findings:")
        for f in findings:
            print(f"   - {f['severity'].upper():7} {('slide ' + str(f['slide']) + ': ') if f.get('slide') else ''}{f['message']}")
    if any(s.duration_minutes for s in plan.slides):
        print(f"\nPlanned time: {sum(s.duration_minutes or 0 for s in plan.slides):g} min")
    print(f"\nFull plan for review: {run.p('03_plan', 'slide_plan.md')}")
    if run.p("03_plan", "instructor_timing_guide.md").exists():
        print(f"Instructor timing guide: {run.p('03_plan', 'instructor_timing_guide.md')}")


def _print_proposal(mp: ModulePlan) -> None:
    p = mp.proposal()
    print(f"\nModule proposal v{mp.state['version']}: {p.module_title}  ({len(p.units)} units, "
          f"{sum(u.recommended_minutes for u in p.units):g} min)")
    for u in p.units:
        print(f"  {u.number}. {u.title:<52} {u.recommended_minutes:>5g} min  ({u.theory_minutes:g} theory / "
              f"{u.practical_minutes:g} hands-on)  readings: {', '.join(r.file for r in u.readings)}")
    f = mp.findings()
    if f:
        print("\nValidation findings:")
        for x in f:
            print(f"   - {x['severity'].upper():7} {('unit ' + str(x['unit']) + ': ') if x.get('unit') else ''}{x['message']}")
    print(f"\nGaps: {len(p.gaps)} ({sum(g.decision_needed for g in p.gaps)} need a decision) - coverage rows: "
          f"{len(p.coverage_matrix)} - dependencies: {len(p.dependencies)}")
    print(f"Proposal for review: {mp.dir / 'proposal' / 'proposal.md'}")
    print(f'Approve: python -m ppt_agent approve-proposal {mp.id} --by "Your Name" (orchestrator: add --instruction "<the user words>")')


def _report(res: dict) -> None:
    qa = res["qa"]
    print(f"\nQA: {'PASS' if qa['passed'] else 'FAIL'}  errors={qa['errors']} warnings={qa['warnings']}  "
          f"render_verified={qa['render_verified']}")
    print(f"Deck:          {res['deck']}")
    print(f"Report:        {res['report']}")
    if res.get("contact_sheet"):
        print(f"Contact sheet: {res['contact_sheet']}")
    if res.get("cost"):
        c = res["cost"]["summary"]
        inr = f" (~INR {c['total_cost_inr']:.2f}, estimate)" if c.get("total_cost_inr") is not None else ""
        print(f"Cost:          ${c['total_cost_usd']:.4f}{' (estimate)' if c['is_estimate'] else ''}{inr}  -> {res['cost']['md']}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="ppt_agent", description="Reading material -> editable teaching PowerPoint")
    ap.add_argument("-v", "--verbose", action="store_true")
    sub = ap.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("new"); a.add_argument("input", nargs="?", help="reading (default: the session's `reading`)")
    a.add_argument("--profile", required=True)
    a.add_argument("--theme"); a.add_argument("--run-id")
    a.add_argument("--session", help="TOML session spec: title, target_minutes, segments, scope exclusions")
    a.add_argument("--review-cycle", action="store_true", help="then review, revise answering every finding, re-review")
    a = sub.add_parser("review"); a.add_argument("run")
    a = sub.add_parser("revise"); a.add_argument("run"); a.add_argument("--feedback", default="")
    a.add_argument("--feedback-file"); a.add_argument("--with-review", action="store_true",
                                                      help="include the findings of the last review-deck run")
    a = sub.add_parser("review-deck"); a.add_argument("run"); a.add_argument("--force", action="store_true")
    a = sub.add_parser("cold-read", help="a beginner reads every planned slide cold (one model call per slide)")
    a.add_argument("run")
    a = sub.add_parser("review-cycle"); a.add_argument("run"); a.add_argument("--feedback", default="")
    a = sub.add_parser("checkpoint"); a.add_argument("run")
    a = sub.add_parser("provenance"); a.add_argument("target", help="run id/dir or module id")
    a = sub.add_parser("reload-plan", help="re-validate slide_plan.json; an edited plan needs --actor and --reason")
    a.add_argument("run"); a.add_argument("--actor", choices=["human", "orchestrator"]); a.add_argument("--reason", default="")
    a = sub.add_parser("approve"); a.add_argument("run"); a.add_argument("--by", default="reviewer")
    a.add_argument("--accept-unreviewed", action="store_true", help="approve although the current plan was not reviewed")
    _instruction_args(a)
    a = sub.add_parser("add-note", help="instructor note appended to a slide's speaker notes and the timing guide")
    a.add_argument("run"); a.add_argument("--slide", type=int, required=True); a.add_argument("--text")
    a.add_argument("--text-file"); a.add_argument("--note", default="")
    a = sub.add_parser("set-timing-review", help="timing realism review shown at the top of the timing guide")
    a.add_argument("run"); a.add_argument("--file", required=True); a.add_argument("--note", default="")
    a = sub.add_parser("propose-session", help="agent proposes the module's units, durations and segments")
    a.add_argument("module"); a.add_argument("--profile"); a.add_argument("--readings", nargs="+")
    a.add_argument("--retry", action="store_true", help="propose again for a module whose earlier attempt failed")
    a.add_argument("--syllabus", nargs="*", default=[]); a.add_argument("--context", nargs="*", default=[])
    a.add_argument("--previous-runs", nargs="*", default=[]); a.add_argument("--previous-context", nargs="*", default=[])
    a.add_argument("--slot-minutes", type=float, help="usual teaching slot: a delivery constraint, not a target")
    a = sub.add_parser("revise-proposal"); a.add_argument("module"); a.add_argument("--feedback", default="")
    a.add_argument("--feedback-file")
    a = sub.add_parser("approve-proposal"); a.add_argument("module"); a.add_argument("--by", required=True)
    _instruction_args(a)
    a = sub.add_parser("make-sessions"); a.add_argument("module")
    a = sub.add_parser("review-readings", help="agent compares original readings with their final decks and proposes updates")
    a.add_argument("review"); a.add_argument("--profile", required=True)
    a.add_argument("--readings", nargs="+", help="readings in unit order (default: each run's original input)")
    a.add_argument("--decks", nargs="+", required=True, help="final PPTX files in unit order")
    a.add_argument("--runs", nargs="*", default=[], help="agent runs in unit order (correction records, earlier analysis)")
    a.add_argument("--labels", nargs="*", default=[]); a.add_argument("--syllabus", nargs="*", default=[])
    a.add_argument("--references", nargs="*", default=[]); a.add_argument("--units", nargs="*", type=int)
    a.add_argument("--retry", action="store_true", help="compare again for an existing review (same inputs)")
    a = sub.add_parser("revise-reading-review", help="agent revises units' findings from reviewer feedback (in parallel)")
    a.add_argument("review"); a.add_argument("--unit", type=int, nargs="+", required=True)
    a.add_argument("--feedback", default="", help="same feedback for every unit given")
    a.add_argument("--feedback-file", nargs="*", default=[], help="one file for all units, or one per unit in order")
    a = sub.add_parser("reading-proposal", help="rebuild the reading-update proposal from stored findings (no model call)")
    a.add_argument("review")
    a = sub.add_parser("approve-reading-changes"); a.add_argument("review"); a.add_argument("--by", required=True)
    _instruction_args(a)
    a.add_argument("--all", action="store_true", help="every approvable change except subject-matter-review findings")
    a.add_argument("--findings", nargs="*", default=[]); a.add_argument("--reject", nargs="*", default=[])
    a.add_argument("--sme-resolved", nargs="*", default=[], help="SME-flagged ids whose uncertainty you have resolved")
    a = sub.add_parser("apply-reading-changes"); a.add_argument("review")
    a = sub.add_parser("validate-reading-update"); a.add_argument("review")
    a = sub.add_parser("export-reading-review"); a.add_argument("review"); a.add_argument("--to", required=True)
    a = sub.add_parser("generate"); a.add_argument("run"); a.add_argument("--export-to"); a.add_argument("--allow-fail", action="store_true")
    a.add_argument("--no-vision", action="store_true"); a.add_argument("--max-fix", type=int)
    a.add_argument("--limit", type=int, help="trial: only generate the first N plan slides")
    a.add_argument("--regenerate-images", action="store_true", help="re-run image direction, generation and image QA")
    a.add_argument("--slide-feedback", help="JSON file {plan_slide_number: feedback} - those slides' content is regenerated with it")
    a = sub.add_parser("regenerate-slide"); a.add_argument("run"); a.add_argument("number", type=int); a.add_argument("--feedback")
    a = sub.add_parser("revise-slides", help="targeted correction: regenerate ONLY the slides in a feedback file, "
                                             "keep all other content, then render + QA")
    a.add_argument("run"); a.add_argument("--slide-feedback", required=True, help="JSON {plan_slide_number: feedback}")
    a.add_argument("--export-to"); a.add_argument("--allow-fail", action="store_true"); a.add_argument("--max-fix", type=int)
    a = sub.add_parser("edit-content", help="exact, schema-validated edits of existing slide content, then render + QA")
    a.add_argument("run"); a.add_argument("--edits", required=True, help="JSON {plan_slide: [{path, set|append|replace}]}")
    a.add_argument("--note", default=""); a.add_argument("--max-fix", type=int); a.add_argument("--allow-fail", action="store_true")
    a = sub.add_parser("regen-image", help="regenerate ONE slide's illustration from reviewer feedback")
    a.add_argument("run"); a.add_argument("--slide", type=int, required=True, help="plan slide number")
    a.add_argument("--feedback", required=True)
    a.add_argument("--match-slide", type=int, help="plan slide whose accepted image shows the same robot/object")
    a = sub.add_parser("run"); a.add_argument("input"); a.add_argument("--profile", required=True); a.add_argument("--theme")
    a.add_argument("--session")
    a.add_argument("--run-id"); a.add_argument("--auto-approve", action="store_true"); a.add_argument("--export-to")
    a.add_argument("--allow-fail", action="store_true"); a.add_argument("--no-vision", action="store_true"); a.add_argument("--max-fix", type=int)
    a = sub.add_parser("status"); a.add_argument("run")
    a = sub.add_parser("cost"); a.add_argument("run")
    a = sub.add_parser("costs"); a.add_argument("--csv", help="export the comparison to this CSV file")
    sub.add_parser("profiles"); sub.add_parser("themes"); sub.add_parser("config")

    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("ppt_agent").setLevel(logging.INFO)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        if args.cmd == "profiles":
            print("\n".join(list_profiles()))
        elif args.cmd == "themes":
            print("\n".join(list_themes()))
        elif args.cmd == "config":
            print(json.dumps(load_settings().describe(), indent=1))
        elif args.cmd in ("new", "run"):
            src = args.input
            if not src and getattr(args, "session", None):
                from ppt_agent.session import load_session
                src = load_session(args.session).get("reading")
            if not src:
                raise PipelineError("give the reading, or a session spec that names its `reading`")
            run = Run.create(src, args.profile, args.theme, args.run_id, getattr(args, "session", None))
            o = run.state.get("session_origin")
            if o:
                print(f"Session spec: {o['kind']} (verified: {o['verified']}) - {o['note']}")
            print(f"Run: {run.dir}")
            doc = run.parse()
            print(f"Parsed: {doc.title} {doc.stats()}")
            an = run.analyze()
            print(f"Analysis: {len(an.learning_objectives)} objectives, {len(an.concepts)} concepts, "
                  f"{len(an.activities)} activities, {len(an.gaps)} gaps")
            run.make_plan()
            _print_plan_summary(run)
            if args.cmd == "new" and args.review_cycle:
                st = run.review_cycle()
                print(f"\nReview cycle: {st['state']}, {st['rounds']} review rounds; open findings on the current plan: "
                      f"{st['open_findings_on_current_plan']} ({st['open_high']} high); not fully addressed by the "
                      f"revision: {len(st['unresolved_from_last_revision'])}")
                print(f"Review checkpoint: {run.p('03_plan', 'review_checkpoint.md')}")
            if args.cmd == "new":
                print(f"\nNext: review the plan, then `python -m ppt_agent approve {run.dir.name}` "
                      f"(or `review {run.dir.name}` for interactive review).")
                return 0
            if not args.auto_approve:
                print("\nPlan awaits approval (pass --auto-approve to continue automatically).")
                return 0
            run.approve(by="auto-approve")
            run.generate_content()
            res = run.render_and_qa(max_fix=args.max_fix, vision=False if args.no_vision else None)
            _report(res)
            print("Exported:", run.export(args.export_to, allow_fail=args.allow_fail))
        elif args.cmd == "review":
            run = _run(args.run)
            while True:
                _print_plan_summary(run)
                ans = input("\n[a]pprove, [r]evise with feedback, [e]dited JSON by hand -> reload, [q]uit: ").strip().lower()
                if ans == "a":
                    print("Approved:", run.approve(by=input("Your name: ").strip() or "reviewer"))
                    print(f"Next: python -m ppt_agent generate {run.dir.name}")
                    break
                if ans == "r":
                    fb = input("Feedback: ").strip()
                    if fb:
                        _, summary = run.revise(fb)
                        print("Revised:", summary)
                elif ans == "e":
                    run.reload_edited_plan(actor="human", reason=input("What did you change, and why? ").strip()
                                           or "edited in interactive review")
                elif ans == "q":
                    break
        elif args.cmd == "review-deck":
            run = _run(args.run)
            rv = run.review(force=args.force)
            st = run.review_status()
            print(f"Reviewed {len(rv.slides)} slides (round {st['current_review_round']}); "
                  f"report: {run.p('03_plan', 'review_report.md')}")
            print(f"Review checkpoint: {run.p('03_plan', 'review_checkpoint.md')}")
        elif args.cmd == "cold-read":
            run = _run(args.run)
            res = run.cold_read()
            print(f"Cold read of {res['reviewed']} slides; blocking: {res['blocking'] or 'none'}; "
                  f"report: {run.p('03_plan', 'cold_read.md')}")
        elif args.cmd == "review-cycle":
            run = _run(args.run)
            st = run.review_cycle(args.feedback)
            _print_plan_summary(run)
            print(f"\nReview status: {st['state']} ({st['rounds']} rounds); open findings on the current plan: "
                  f"{st['open_findings_on_current_plan']} ({st['open_high']} high); not fully addressed by the revision: "
                  f"{', '.join(st['unresolved_from_last_revision']) or 'none'}")
            print(f"Review checkpoint: {run.p('03_plan', 'review_checkpoint.md')}")
        elif args.cmd == "checkpoint":
            run = _run(args.run)
            print(run.write_review_checkpoint().read_text(encoding="utf-8"))
        elif args.cmd == "provenance":
            from ppt_agent.module_planner import modules_dir
            from ppt_agent.provenance import Provenance
            t = Path(args.target)
            base = t if t.exists() else (RUNS_DIR / args.target if (RUNS_DIR / args.target).exists()
                                         else modules_dir() / args.target)
            pv = Provenance(base)
            print(pv.summary_md(f"Provenance: {base.name}"))
            stale = pv.stale_inputs()
            print("Inputs changed after use:" if stale else "No input changed after it was used.")
            for s in stale:
                print(f"  - {s['artifact']} was produced with an earlier {s['input']}")
        elif args.cmd == "add-note":
            run = _run(args.run)
            text = args.text or (Path(args.text_file).read_text(encoding="utf-8") if args.text_file else "")
            if not text.strip():
                raise PipelineError("give --text or --text-file")
            e = run.add_note(args.slide, text.strip(), args.note)
            print(f"Note added to plan slide {args.slide} ({e['producer']}). Re-render with `generate`.")
        elif args.cmd == "set-timing-review":
            run = _run(args.run)
            e = run.set_timing_review(Path(args.file).read_text(encoding="utf-8"), args.note)
            print(f"Timing review set ({e['producer']}); guide: {run.p('03_plan', 'instructor_timing_guide.md')}")
        elif args.cmd == "propose-session":
            if args.retry:     # the module's inputs were collected but proposing failed: propose again, same inputs
                mp = ModulePlan(args.module)
                if mp.state.get("status") not in ("inputs_collected", "proposal_failed"):
                    raise ModulePlanError(f"module '{args.module}' is {mp.state.get('status')}; --retry only follows a failure")
            else:
                if not args.profile or not args.readings:
                    raise ModulePlanError("--profile and --readings are required")
                mp = ModulePlan.create(args.module, args.profile, args.readings, args.syllabus, args.context,
                                       args.previous_runs, args.previous_context, args.slot_minutes)
            print(f"Module plan: {mp.dir}")
            mp.propose()
            _print_proposal(mp)
        elif args.cmd == "revise-proposal":
            mp = ModulePlan(args.module)
            fb = args.feedback
            if args.feedback_file:
                fb = (fb + "\n\n" if fb else "") + Path(args.feedback_file).read_text(encoding="utf-8")
            mp.revise(fb)
            _print_proposal(mp)
        elif args.cmd == "review-readings":
            from ppt_agent.reading_review import ReadingReview
            if args.retry:
                rr = ReadingReview(args.review)
            else:
                readings = args.readings or []
                if not readings:
                    for r in args.runs:
                        readings.append(json.loads((RUNS_DIR / r / "run.json").read_text(encoding="utf-8"))["original_input"])
                if len(readings) != len(args.decks) or (args.runs and len(args.runs) != len(args.decks)):
                    raise PipelineError("give one reading (or run) and one deck per unit, in the same order")
                units = [{"reading": r, "deck": d, "run": args.runs[i] if args.runs else None,
                          "label": args.labels[i] if i < len(args.labels) else None}
                         for i, (r, d) in enumerate(zip(readings, args.decks))]
                rr = ReadingReview.create(args.review, args.profile, units, args.syllabus, args.references)
            print(f"Reading review: {rr.dir}")
            for u in rr.state["units"]:
                print(f"  Unit {u['n']}: {u['reading_name']}  <->  {u['deck_name']} ({u['n_slides']} slides)"
                      f"{'  run ' + u['run'] if u['run'] else ''}")
            print(json.dumps(rr.compare(args.units), indent=1))
            print(f"Proposal for review: {rr.dir / 'proposal' / 'proposal.md'}")
        elif args.cmd == "revise-reading-review":
            from ppt_agent.reading_review import ReadingReview
            files = args.feedback_file
            if files and len(files) not in (1, len(args.unit)):
                raise PipelineError("give one feedback file, or one per unit")
            fbs = {}
            for i, n in enumerate(args.unit):
                text = Path(files[0 if len(files) == 1 else i]).read_text(encoding="utf-8") if files else ""
                fbs[n] = "\n\n".join(x for x in (args.feedback, text) if x.strip())
                if not fbs[n].strip():
                    raise PipelineError("give --feedback or --feedback-file")
            print(json.dumps(ReadingReview(args.review).revise_units(fbs), indent=1))
        elif args.cmd == "reading-proposal":
            from ppt_agent.reading_review import ReadingReview
            rr = ReadingReview(args.review)
            rr._assemble()          # deterministic: no model call
            print(json.dumps(rr.summary(), indent=1))
            print(f"Proposal: {rr.dir / 'proposal' / 'proposal.md'}")
        elif args.cmd == "approve-reading-changes":
            from ppt_agent.reading_review import ReadingReview
            print(json.dumps(ReadingReview(args.review).approve(args.by, args.findings, args.all, args.reject,
                                                                args.sme_resolved, _instruction(args)), indent=1))
        elif args.cmd == "apply-reading-changes":
            from ppt_agent.reading_review import ReadingReview
            print(json.dumps(ReadingReview(args.review).apply(), indent=1))
        elif args.cmd == "validate-reading-update":
            from ppt_agent.reading_review import ReadingReview
            ReadingReview(args.review).validate()
            print("Validated: deterministic checks and agent re-comparison written to validation/.")
        elif args.cmd == "export-reading-review":
            from ppt_agent.reading_review import ReadingReview
            for f in ReadingReview(args.review).export(args.to):
                print(f)
        elif args.cmd == "approve-proposal":
            print(json.dumps(ModulePlan(args.module).approve(args.by, _instruction(args)), indent=1))
            print(f"Next: python -m ppt_agent make-sessions {args.module}")
        elif args.cmd == "make-sessions":
            mp = ModulePlan(args.module)
            files = mp.make_sessions()
            prof = mp.state["profile"]
            print("Session specs (from the approved proposal):")
            for f in files:
                print(f"  {f}")
            print("\nPlan each unit with the agent:")
            for i, f in enumerate(files, 1):
                print(f'  python -m ppt_agent new --session "{f}" --profile {prof} --run-id {args.module}_u{i} --review-cycle')
        elif args.cmd == "revise":
            run = _run(args.run)
            fb = args.feedback
            if args.feedback_file:
                fb = (fb + "\n\n" if fb else "") + Path(args.feedback_file).read_text(encoding="utf-8")
            _, summary = run.revise(fb, with_review=args.with_review)
            print("Revised:", summary)
            _print_plan_summary(run)
        elif args.cmd == "reload-plan":
            run = _run(args.run); run.reload_edited_plan(actor=args.actor, reason=args.reason); _print_plan_summary(run)
            print(f"Recorded as: {run.state['stages']['plan'].get('note')}")
        elif args.cmd == "approve":
            print(json.dumps(_run(args.run).approve(by=args.by, accept_unreviewed=args.accept_unreviewed,
                                                    instruction=_instruction(args)), indent=1))
        elif args.cmd == "generate":
            run = _run(args.run)
            only = list(range(1, args.limit + 1)) if args.limit else None
            run.generate_content(only=only)
            if args.slide_feedback:
                fb = {int(k): v for k, v in json.loads(Path(args.slide_feedback).read_text(encoding="utf-8")).items()}
                run.generate_content(feedback=fb, persist_feedback=True)
            res = run.render_and_qa(max_fix=args.max_fix, vision=False if args.no_vision else None, limit=args.limit,
                                    regenerate_images=args.regenerate_images)
            _report(res)
            if args.limit:
                print(f"Trial of {args.limit} slides: not exported to a destination.")
            else:
                print("Exported:", run.export(args.export_to, allow_fail=args.allow_fail))
        elif args.cmd == "regenerate-slide":
            run = _run(args.run)
            res = run.regenerate_slide(args.number, args.feedback)
            _report(res)
            print("Exported:", run.export())
        elif args.cmd == "revise-slides":
            run = _run(args.run)
            fb = {int(k): v for k, v in json.loads(Path(args.slide_feedback).read_text(encoding="utf-8")).items()}
            if fb:   # only these slides; all other content is kept as is ({} = re-render + QA only)
                run.generate_content(feedback=fb, persist_feedback=True)
            res = run.render_and_qa(max_fix=args.max_fix)
            _report(res)
            print("Exported:", run.export(args.export_to, allow_fail=args.allow_fail))
        elif args.cmd == "edit-content":
            run = _run(args.run)
            ed = {int(k): v for k, v in json.loads(Path(args.edits).read_text(encoding="utf-8")).items()}
            print("Edited plan slides:", run.edit_content(ed, args.note))
            res = run.render_and_qa(max_fix=args.max_fix)
            _report(res)
            print("Exported:", run.export(None, allow_fail=args.allow_fail))
        elif args.cmd == "regen-image":
            run = _run(args.run)
            e = run.regenerate_image(args.slide, args.feedback, args.match_slide)
            print(f"Plan slide {args.slide}: {e['path']} (image QA: {e['qa_verdict']}). "
                  f"Re-render with: python -m ppt_agent generate {args.run}")
        elif args.cmd == "cost":
            res = _run(args.run).cost_report()
            print(Path(res["md"]).read_text(encoding="utf-8"))
            print(f"CSV: {res['csv']}")
        elif args.cmd == "costs":
            from ppt_agent.cost_db import CostDB, compare_runs
            rows = compare_runs(CostDB(), Path(args.csv) if args.csv else None)
            print(f"{'run':<28}{'slides':>7}{'in tok':>10}{'out tok':>10}{'images':>7}{'text $':>9}{'image $':>9}{'total $':>9}  est")
            for r in rows:
                print(f"{r['run_id']:<28}{r['n_slides'] or 0:>7}{r['input_tokens']:>10,}{r['output_tokens']:>10,}"
                      f"{r['images_generated']:>7}{r['text_cost_usd']:>9.4f}{r['image_cost_usd']:>9.4f}{r['total_cost_usd']:>9.4f}"
                      f"  {'yes' if r['is_estimate'] else 'no'}")
            if args.csv:
                print("CSV:", args.csv)
        elif args.cmd == "status":
            print(json.dumps(_run(args.run).state, indent=1))
        return 0
    except (PipelineError, ModulePlanError, ReadingReviewError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
