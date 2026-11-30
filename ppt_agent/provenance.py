"""Provenance manifest: who produced every artifact of a run (or of a module plan), from what, and how.

One JSON line per artifact write in `<dir>/provenance.jsonl`:

  {"at", "artifact", "sha256", "previous_sha256", "action", "producer", "operation", "invoked_by",
   "actor", "request_ids", "inputs": [{"path", "sha256"}], "note"}

producer   agent-model          text produced by the agent's model call (request ids given)
           agent-deterministic  derived by agent code without a model (parsing, validation, reports, copies)
           human                written or decided by a person (approval, a hand edit)
           orchestrator         written or decided by the orchestrating assistant (e.g. Claude Code)
action     created | modified | revalidated (rewritten with identical content) | failed (operation failed, nothing written)
invoked_by who ran the command: "human" or "orchestrator" (PPT_AGENT_ACTOR; Claude Code's project settings set
           it to "orchestrator", a person's own terminal leaves it unset = "human").

The manifest is append-only and is written only by agent code. It records; it does not judge.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
from pathlib import Path

from ppt_agent.config import ROOT

PRODUCERS = ("agent-model", "agent-deterministic", "human", "orchestrator")
ACTORS = ("human", "orchestrator")
MANIFEST = "provenance.jsonl"


def invoking_actor() -> str:
    """Who is running this command. Claude Code's project settings export PPT_AGENT_ACTOR=orchestrator."""
    v = (os.getenv("PPT_AGENT_ACTOR") or "human").strip().lower()
    return v if v in ACTORS else "human"


def sha256(path: str | Path) -> str | None:
    p = Path(path)
    if not p.is_file():
        return None
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def rel(path: str | Path, base: Path | None = None) -> str:
    """Stable display path: relative to `base` (the run/module dir) or to the project root, else absolute."""
    p = Path(path).resolve()
    for b in [base, ROOT]:
        if b is None:
            continue
        try:
            return p.relative_to(Path(b).resolve()).as_posix()
        except ValueError:
            pass
    return p.as_posix()


def _now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


class Provenance:
    def __init__(self, base_dir: str | Path) -> None:
        self.base = Path(base_dir)
        self.path = self.base / MANIFEST

    # ---------------------------------------------------------------- reading
    def entries(self) -> list[dict]:
        if not self.path.exists():
            return []
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def latest(self, artifact: str | Path) -> dict | None:
        key = artifact if isinstance(artifact, str) and not Path(artifact).is_absolute() else rel(artifact, self.base)
        found = None
        for e in self.entries():
            if e.get("artifact") == key and e.get("action") != "failed":
                found = e
        return found

    def last_hash(self, artifact: str | Path) -> str | None:
        e = self.latest(artifact)
        return e["sha256"] if e else None

    # ---------------------------------------------------------------- writing
    def record(self, artifact: str | Path, *, producer: str, operation: str, inputs=(), request_ids=(),
               actor: str | None = None, note: str = "", action: str | None = None,
               previous_sha256: str | None | type(...) = ...) -> dict:
        """Record that `artifact` was just written. `previous_sha256` defaults to the last recorded hash."""
        if producer not in PRODUCERS:
            raise ValueError(f"unknown producer {producer!r}")
        art = Path(artifact) if Path(artifact).is_absolute() else self.base / artifact
        key = rel(art, self.base)
        h = sha256(art)
        prev = self.last_hash(key) if previous_sha256 is ... else previous_sha256
        if action is None:
            action = "created" if prev is None else ("revalidated" if prev == h else "modified")
        entry = {"at": _now(), "artifact": key, "sha256": h, "previous_sha256": prev, "action": action,
                 "producer": producer, "operation": operation, "invoked_by": invoking_actor(), "actor": actor,
                 "request_ids": list(request_ids), "inputs": [self._input(i) for i in inputs], "note": note}
        self._append(entry)
        return entry

    def failure(self, operation: str, error: str, inputs=(), request_ids=()) -> dict:
        """An operation failed: nothing was written, and nothing was substituted."""
        entry = {"at": _now(), "artifact": None, "sha256": None, "previous_sha256": None, "action": "failed",
                 "producer": None, "operation": operation, "invoked_by": invoking_actor(), "actor": None,
                 "request_ids": list(request_ids), "inputs": [self._input(i) for i in inputs], "note": error[:500]}
        self._append(entry)
        return entry

    def _input(self, i) -> dict:
        if isinstance(i, dict):
            return i
        p = Path(i) if Path(i).is_absolute() else (self.base / i if (self.base / i).exists() else ROOT / i)
        return {"path": rel(p, self.base), "sha256": sha256(p)}

    def _append(self, entry: dict) -> None:
        self.base.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")

    # ---------------------------------------------------------------- analysis
    def stale_inputs(self) -> list[dict]:
        """Inputs (prompts, validator code, source files) that changed after the latest record of an artifact."""
        latest: dict[str, dict] = {}
        for e in self.entries():
            if e.get("artifact") and e.get("action") != "failed":
                latest[e["artifact"]] = e
        out = []
        for art, e in latest.items():
            for i in e.get("inputs", []):
                p = Path(i["path"])
                p = p if p.is_absolute() else (self.base / p if (self.base / p).exists() else ROOT / p)
                try:
                    now = sha256(p)
                except PermissionError:          # e.g. a deck open in PowerPoint: report, do not guess
                    out.append({"artifact": art, "input": i["path"], "recorded": i.get("sha256"),
                                "current": "unreadable (locked by another program)"})
                    continue
                if i.get("sha256") and now != i["sha256"]:
                    out.append({"artifact": art, "input": i["path"], "recorded": i["sha256"], "current": now})
        return out

    def summary_md(self, title: str = "Provenance") -> str:
        L = [f"## {title}", "", "| Time | Artifact | Action | Producer | Operation | Invoked by | Model requests |",
             "|---|---|---|---|---|---|---|"]
        for e in self.entries():
            L.append(f"| {e['at']} | `{e['artifact'] or '—'}` | {e['action']} | {e['producer'] or '—'} | {e['operation']} | "
                     f"{e.get('invoked_by') or '—'}{(' (' + e['actor'] + ')') if e.get('actor') else ''} | "
                     f"{', '.join(str(r) for r in e.get('request_ids', [])) or '—'} |")
        return "\n".join(L) + "\n"


AUTH_FILE = ROOT / ".claude" / "ppt_agent_authorisations.json"


def authorisation(operation: str, target: str, auth_file: Path | None = None) -> dict | None:
    """A human-granted authorisation for an operation the orchestrator may not perform on its own (approving a plan
    or proposal, editing a protected artifact). The file is edited by a person; the Claude Code guard hook blocks
    tool writes to it. Entry: {"operation", "target" (run id, module id or path glob), "granted_by", "reason",
    "expires" (ISO time)}."""
    import fnmatch
    f = auth_file or AUTH_FILE
    if not f.exists():
        return None
    try:
        entries = json.loads(f.read_text(encoding="utf-8")).get("authorisations", [])
    except (ValueError, AttributeError):
        return None
    now = dt.datetime.now()
    for e in entries:
        try:
            if e.get("operation") != operation or not fnmatch.fnmatch(target, e.get("target", "")):
                continue
            if e.get("expires") and dt.datetime.fromisoformat(e["expires"]) < now:
                continue
            if not (e.get("granted_by") and e.get("reason")):
                continue
            return e
        except (TypeError, ValueError):
            continue
    return None


MIN_INSTRUCTION_CHARS = 20


def require_human(operation: str, target: str, instruction: str | None = None) -> dict:
    """Decisions reserved for a person. Returns how the decision is attributed, or raises PermissionError.

    The orchestrator may execute a decision only (a) on the user's instruction, quoted verbatim in `instruction`
    and stored with the decision (`decided_by` says it was executed by the orchestrator, so it is never mistaken
    for a decision typed by the person), or (b) under an authorisation in AUTH_FILE. Callers apply stricter gates
    to instruction-based decisions (see `instructed`)."""
    if invoking_actor() == "human":
        return {"decided_by": "human", "authorisation": None}
    if instruction and len(instruction.strip()) >= MIN_INSTRUCTION_CHARS:
        return {"decided_by": "user instruction (executed by orchestrator)", "authorisation": None,
                "user_instruction": instruction.strip()}
    auth = authorisation(operation, target)
    if auth is None:
        raise PermissionError(
            f"'{operation}' on '{target}' is a human decision and this command was invoked by the orchestrator "
            f"(PPT_AGENT_ACTOR=orchestrator). Run it yourself, pass the user's instruction verbatim with "
            f"--instruction, or grant it in {rel(AUTH_FILE)}.")
    return {"decided_by": "human (authorisation executed by orchestrator)", "authorisation": auth}


def instructed(decision: dict) -> bool:
    """True when the orchestrator executed the decision on a quoted instruction (stricter gates apply)."""
    return "user_instruction" in decision


# code whose behaviour shapes deterministic artifacts: recorded as inputs so a later change shows up as stale
PLAN_VALIDATION_CODE = ["ppt_agent/pedagogical_validator.py", "ppt_agent/session.py", "ppt_agent/plan_verifier.py",
                        "ppt_agent/slide_planner.py", "ppt_agent/beginner_checks.py"]
