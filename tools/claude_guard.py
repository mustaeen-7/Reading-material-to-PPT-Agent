"""Claude Code guard hook for the presentation agent (stdlib only).

  pre   PreToolUse  (Write|Edit|MultiEdit|NotebookEdit|Bash|PowerShell): deny direct writes to protected agent
        artifacts and orchestrator approvals. Legitimate changes go through agent commands
        (`python -m ppt_agent ...`), which record provenance, or through a human authorisation.
  post  PostToolUse (same tools): log orchestrator changes to prompts, deterministic validators and profiles, with
        a timestamp and the runs/modules whose recorded inputs include the changed file.

Protected (relative to the project root):
  runs/*/03_plan/**, runs/*/04_content/**, runs/*/run.json, runs/*/provenance.jsonl, runs/*/input/**,
  runs/_modules/**, runs/_changelog/**, .claude/ppt_agent_authorisations.json
Authorisations (written by a person, never by a tool call): .claude/ppt_agent_authorisations.json
  {"authorisations": [{"operation": "edit" | "approve" | "approve-proposal", "target": "<path glob | run id | module id>",
                       "granted_by": "...", "reason": "...", "expires": "2026-11-21T18:00"}]}

This is a guardrail against accidental bypass, not a security boundary: shell detection is heuristic (redirections,
delete/copy/move verbs, in-line Python writes). It fails open on internal errors, with a visible warning.
"""
from __future__ import annotations

import datetime as dt
import fnmatch
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AUTH = ".claude/ppt_agent_authorisations.json"
CHANGELOG = ROOT / "runs" / "_changelog" / "orchestrator_changes.jsonl"
PROTECTED = ["runs/*/03_plan/*", "runs/*/04_content/*", "runs/*/run.json", "runs/*/provenance.jsonl",
             "runs/*/input/*", "runs/_modules/*", "runs/_changelog/*", "runs/_reading_reviews/*", AUTH,
             "benchmarks/*/unit_*.md",            # original readings (updated copies live in the reading reviews)
             "deliverables/*/*.pptx"]             # final decks
WATCHED = ["prompts/*", "config/profiles/*", "config/settings.toml", "ppt_agent/plan_verifier.py",
           "ppt_agent/pedagogical_validator.py", "ppt_agent/technical_validator.py", "ppt_agent/quality_checker.py",
           "ppt_agent/session.py", "ppt_agent/module_planner.py", "ppt_agent/deck_reviewer.py",
           "ppt_agent/provenance.py", "ppt_agent/slide_planner.py", "ppt_agent/reading_review.py",
           "tools/claude_guard.py", ".claude/settings.json",
           # beginner-spec checks and their tests, the benchmark thresholds (owner decision, Phase 3d)
           "ppt_agent/beginner_checks.py", "ppt_agent/schemas.py", "tests/*", "benchmarks/beginner_thresholds/*"]
FILE_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")
SHELL_TOOLS = ("Bash", "PowerShell")
WRITE_API = r"(write_text|write_bytes|\.unlink\(|rmtree|os\.remove|shutil\.(copy\w*|move)|json\.dump\(|\.rename\(|\.replace\()"


def rel(p: str) -> str | None:
    """Project-relative posix path (lower-case for matching on Windows), or None outside the project."""
    if not p:
        return None
    s = p.strip().strip("'\"").replace("\\", "/")
    m = re.match(r"^/([a-zA-Z])/(.*)$", s)              # git-bash /c/Users/... form
    if m:
        s = f"{m.group(1)}:/{m.group(2)}"
    root = ROOT.as_posix().lower().rstrip("/")
    low = s.lower()
    if re.match(r"^[a-z]:/", low) or low.startswith("/"):
        if not low.startswith(root + "/"):
            return None
        low = low[len(root) + 1:]
    return re.sub(r"^\./", "", low)


def matches(path: str | None, patterns) -> bool:
    return bool(path) and any(fnmatch.fnmatch(path, pat.lower()) for pat in patterns)


def authorised(operation: str, target: str) -> dict | None:
    f = ROOT / AUTH
    if not f.exists():
        return None
    try:
        entries = json.loads(f.read_text(encoding="utf-8")).get("authorisations", [])
    except (ValueError, AttributeError):
        return None
    now = dt.datetime.now()
    for e in entries:
        try:
            if e.get("operation") != operation or not (e.get("granted_by") and e.get("reason")):
                continue
            if not fnmatch.fnmatch(target.lower(), str(e.get("target", "")).lower().replace("\\", "/")):
                continue
            if e.get("expires") and dt.datetime.fromisoformat(e["expires"]) < now:
                continue
            return e
        except (TypeError, ValueError):
            continue
    return None


# ----------------------------------------------------------------------------- shell analysis
PATH_TOKEN = r"""(?:"[^"]*"|'[^']*'|[^\s'"|;&<>()]+)"""
TOP = r"(runs|prompts|config|ppt_agent|benchmarks|deliverables|\.claude)"


def _paths_in(text: str) -> list[str]:
    """Project paths mentioned in a command: anything containing runs/, prompts/, config/, ppt_agent/, .claude/."""
    out = []
    for m in re.finditer(PATH_TOKEN, text):
        tok = m.group(0).strip("'\"")
        if re.search(r"(^|[/\\])" + TOP + r"[/\\]", tok):
            r = rel(tok)
            if r is None:   # relative or partial: take the part from the known top-level folder
                mm = re.search(TOP + r"[/\\].*", tok)
                r = mm.group(0).replace("\\", "/").lower() if mm else None
            if r:
                out.append(r)
    return out


def shell_writes(cmd: str) -> set[str]:
    """Project paths a shell command (bash or PowerShell) would write, delete or replace (heuristic)."""
    targets: set[str] = set()
    for m in re.finditer(r"(?<![0-9&])>>?\s*(" + PATH_TOKEN + ")", cmd):          # redirections
        targets.update(_paths_in(m.group(1)))
    for m in re.finditer(r"\btee\b((?:\s+-a)?\s+" + PATH_TOKEN + ")", cmd):
        targets.update(_paths_in(m.group(1)))
    for seg in re.split(r"&&|\|\||;|\||\n", cmd):
        s = seg.strip()
        if re.match(r"^(sudo\s+)?(rm|rmdir|del|truncate|Remove-Item|Clear-Content|Set-Content|Add-Content|Out-File|"
                    r"New-Item)\b", s, re.I) or re.search(r"\b(sed|perl)\s+(-\w*\s+)*-i", s):
            targets.update(_paths_in(s))
        elif re.match(r"^(cp|mv|Copy-Item|Move-Item|install|rsync)\b", s, re.I):
            dest = re.search(r"-Destination\s+(" + PATH_TOKEN + ")", s, re.I)
            toks = re.findall(PATH_TOKEN, s)
            last = dest.group(1) if dest else (toks[-1] if len(toks) > 1 else "")
            targets.update(_paths_in(last))
    # in-line scripts (python/node heredocs, -c): a write API on a line that names a path, or on a variable
    # that was assigned a path
    lines = cmd.splitlines()
    var_paths: dict[str, list[str]] = {}
    for ln in lines:      # variables that hold a PATH (not data read from one)
        a = re.match(r"\s*(\w+)\s*=\s*((?:Path|pathlib\.Path|os\.path\.join)\(|['\"]|\w+\s*/\s*['\"])(.*)", ln)
        if a and _paths_in(a.group(2) + a.group(3)):
            var_paths[a.group(1)] = _paths_in(a.group(2) + a.group(3))
    for ln in lines:
        if re.search(WRITE_API, ln) or re.search(r"open\([^)]*['\"][wax]\+?b?['\"]", ln):
            if re.search(r"open\([^)]*['\"][wax]\+?b?['\"]", ln):   # only the path opened for writing
                for m in re.finditer(r"open\(\s*(" + PATH_TOKEN + r")\s*,\s*['\"][wax]", ln):
                    targets.update(_paths_in(m.group(1)))
            if re.search(WRITE_API, ln):
                targets.update(_paths_in(ln))
            for v, ps in var_paths.items():
                if re.search(rf"\b{re.escape(v)}\s*\.\s*(write_text|write_bytes|unlink|rename|replace|open\([^)]*['\"][wax])"
                             rf"|open\(\s*{re.escape(v)}\s*,\s*['\"][wax]|shutil\.\w+\([^)]*\b{re.escape(v)}\b"
                             rf"|os\.remove\(\s*{re.escape(v)}\b", ln):
                    targets.update(ps)
    return targets


# any way to set the actor variable: NAME=..., export/set/setx NAME, $env:NAME, os.environ[...] / putenv / setdefault
ACTOR_SET = re.compile(r"PPT_AGENT_ACTOR\s*=|(?:export|setx?)\s+PPT_AGENT_ACTOR|env:\s*PPT_AGENT_ACTOR|"
                       r"environ\s*\[\s*['\"]PPT_AGENT_ACTOR|putenv\(\s*['\"]PPT_AGENT_ACTOR|"
                       r"setdefault\(\s*['\"]PPT_AGENT_ACTOR", re.I)


def approval_commands(cmd: str) -> list[tuple[str, str]]:
    out = []
    for m in re.finditer(r"ppt_agent\s+(?:-v\s+)?(approve-reading-changes|approve-proposal|approve)\s+(" + PATH_TOKEN + ")", cmd):
        out.append((m.group(1), Path(m.group(2).strip("'\"")).name))
    return out


# ----------------------------------------------------------------------------- decisions
def tool_targets(tool: str, ti: dict) -> set[str]:
    if tool in FILE_TOOLS:
        r = rel(ti.get("file_path") or ti.get("notebook_path") or "")
        return {r} if r else set()
    if tool in SHELL_TOOLS:
        return shell_writes(ti.get("command") or "")
    return set()


def pre(event: dict) -> dict | None:
    tool, ti = event.get("tool_name", ""), event.get("tool_input") or {}
    reasons = []
    for path in sorted(tool_targets(tool, ti)):
        if matches(path, PROTECTED):
            if path == AUTH.lower():
                reasons.append(f"`{path}` holds human authorisations; only a person edits it (outside Claude Code).")
            elif authorised("edit", path):
                log({"event": "authorised_edit", "tool": tool, "file": path, "authorisation": authorised("edit", path)})
            else:
                reasons.append(f"`{path}` is an agent artifact. Change it through the agent (`python -m ppt_agent ...`: "
                               "revise, review-cycle, edit-content, add-note, set-timing-review, revise-proposal, "
                               "reload-plan --actor orchestrator --reason ...), so the change is recorded in "
                               "provenance, or ask the user to grant an 'edit' authorisation for it.")
    if tool in SHELL_TOOLS:
        cmd = ti.get("command") or ""
        for op, target in approval_commands(cmd):
            if re.search(r"--instruction(-file)?[\s=]", cmd):
                # executed on the user's quoted instruction; the agent stores the quote and applies stricter gates
                log({"event": "instructed_approval", "tool": tool, "operation": op, "target": target})
            elif not authorised(op, target):
                reasons.append(f"`{op} {target}` is a human decision. The user runs it, the orchestrator passes the "
                               f"user's instruction verbatim with --instruction, or the user grants an '{op}' "
                               f"authorisation in {AUTH}.")
    if tool in SHELL_TOOLS and ACTOR_SET.search(ti.get("command") or ""):
        reasons.append("Setting PPT_AGENT_ACTOR is not allowed. The project setting (orchestrator) decides who is "
                       "running a command; overriding it would label the orchestrator as a human and skip the agent's gates.")
    if not reasons:
        return None
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": "Presentation-agent guard: " + " ".join(reasons)}}


def _changelog_entries() -> list[dict]:
    if not CHANGELOG.exists():
        return []
    out = []
    for line in CHANGELOG.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def last_logged_hash(path: str) -> str | None:
    h = None
    for e in _changelog_entries():
        if e.get("event") == "orchestrator_change" and e.get("file") == path and e.get("sha256_after"):
            h = e["sha256_after"]
    return h


def affected_by(path: str) -> dict:
    runs, modules, legacy = [], [], 0
    for d in sorted((ROOT / "runs").glob("*")):
        if not d.is_dir() or d.name.startswith("_"):
            continue
        pv = d / "provenance.jsonl"
        if not pv.exists():
            legacy += (d / "run.json").exists()
            continue
        if _uses(pv, path):
            runs.append(d.name)
    for sub in ("_modules", "_reading_reviews"):
        for d in sorted((ROOT / "runs" / sub).glob("*")):
            if (d / "provenance.jsonl").exists() and _uses(d / "provenance.jsonl", path):
                modules.append(f"{sub.strip('_')}/{d.name}")
    return {"affected_runs": runs, "affected_modules": modules, "runs_without_provenance": legacy}


def _uses(pv: Path, path: str) -> bool:
    try:
        for line in pv.read_text(encoding="utf-8").splitlines():
            if line.strip() and any(str(i.get("path", "")).lower() == path for i in json.loads(line).get("inputs", [])):
                return True
    except (OSError, ValueError):
        pass
    return False


def post(event: dict) -> dict | None:
    tool, ti = event.get("tool_name", ""), event.get("tool_input") or {}
    changed = [p for p in sorted(tool_targets(tool, ti)) if matches(p, WATCHED)]
    if not changed:
        return None
    notes = []
    for p in changed:
        f = ROOT / p
        h = hashlib.sha256(f.read_bytes()).hexdigest() if f.is_file() else None
        prev = last_logged_hash(p)
        kind = ("deleted" if h is None else "first_observation" if prev is None
                else "no_content_change" if prev == h else "modified")
        if kind == "no_content_change":
            notes.append(f"{p}: no content change (same hash as the last logged version); logged as a no-op")
        aff = affected_by(p) if kind != "no_content_change" else {"affected_runs": [], "affected_modules": [],
                                                                    "runs_without_provenance": 0}
        log({"event": "orchestrator_change", "change_kind": kind, "tool": tool, "file": p, "sha256_after": h,
             "sha256_before_logged": prev, **aff, "command": (ti.get("command") or "")[:300] if tool in SHELL_TOOLS else None})
        if kind != "no_content_change":
            notes.append(f"{p} [{kind}] (affects runs {', '.join(aff['affected_runs']) or 'none'}; modules "
                         f"{', '.join(aff['affected_modules']) or 'none'})")
    return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext":
            "Logged orchestrator change to agent behaviour in runs/_changelog/orchestrator_changes.jsonl: "
            + "; ".join(notes) + ". Artifacts produced with the earlier version are now stale; say so to the user."}}


def log(entry: dict) -> None:
    """Hook events go to the changelog. With CLAUDE_GUARD_TEST=1 (test runs of this script) they go to a separate
    test log and are tagged, so a test can never look like a real change."""
    import os
    test = os.getenv("CLAUDE_GUARD_TEST") == "1"
    target = CHANGELOG.with_name("guard_test_events.jsonl") if test else CHANGELOG
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"at": dt.datetime.now().isoformat(timespec="seconds"),
                             "source": "test" if test else "hook", **entry}, ensure_ascii=False) + "\n")


def correct(argv: list[str]) -> int:
    """Append a correction to the changelog (never edits earlier lines):
    claude_guard.py correct --at <timestamp> --file <path> --reason <text>
    The claim is checked: the corrected entry must exist, and its hash is compared with the previously logged hash
    and the current file."""
    import argparse
    import os
    ap = argparse.ArgumentParser(prog="claude_guard.py correct")
    ap.add_argument("--at", required=True); ap.add_argument("--file", required=True); ap.add_argument("--reason", required=True)
    a = ap.parse_args(argv)
    path = a.file.replace("\\", "/").lower()
    entries = _changelog_entries()
    hits = [i for i, e in enumerate(entries) if e.get("at") == a.at and e.get("file") == path
            and e.get("event") == "orchestrator_change"]
    if len(hits) != 1:
        print(f"{'no' if not hits else len(hits)} orchestrator_change entries for {path} at {a.at}; "
              "a correction must identify exactly one", file=sys.stderr)
        return 2
    idx = hits[0]
    target = entries[idx]
    prev = next((e.get("sha256_after") for e in reversed(entries[:idx])
                 if e.get("event") == "orchestrator_change" and e.get("file") == path), None)
    f = ROOT / path
    now = hashlib.sha256(f.read_bytes()).hexdigest() if f.is_file() else None
    mtime = dt.datetime.fromtimestamp(f.stat().st_mtime).isoformat(timespec="seconds") if f.is_file() else None
    log({"event": "correction", "corrects": {"at": a.at, "file": path, "event": "orchestrator_change"},
         "reason": a.reason, "recorded_by": os.getenv("PPT_AGENT_ACTOR") or "human",
         "verification": {"logged_sha256": target.get("sha256_after"), "previous_logged_sha256": prev,
                          "current_sha256": now,
                          "hash_unchanged_by_that_event": None if prev is None else prev == target.get("sha256_after"),
                          "file_last_modified": mtime,
                          "file_not_modified_at_or_after_event": None if mtime is None else mtime < a.at,
                          "current_equals_logged": now == target.get("sha256_after")}})
    print("correction appended")
    return 0


def main(argv: list[str]) -> int:
    mode = argv[1] if len(argv) > 1 else "pre"
    if mode == "correct":
        return correct(argv[2:])
    try:
        event = json.loads(sys.stdin.read() or "{}")
        out = pre(event) if mode == "pre" else post(event)
    except Exception as e:  # noqa: BLE001 - a guard must never wedge the session; fail open, visibly
        out = {"systemMessage": f"claude_guard.py {mode} failed ({type(e).__name__}: {e}); the tool call was not checked."}
    if out:
        sys.stdout.write(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
