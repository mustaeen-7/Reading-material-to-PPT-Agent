"""Cross-check a slide plan against the reading: commands, topics, frames, numbers, ROS 2 Humble CLI syntax.

Produces 03_plan/verification.md. Deterministic: no model calls.
"""
from __future__ import annotations

import re
from math import cos, exp, hypot, pi, radians, sin

from ppt_agent.document import Document
from ppt_agent.schemas import SlidePlan

# ROS 2 Humble CLI: verbs and flags used in course practicals (ros2cli / ros2topic / ros2run, Humble).
HUMBLE_CLI = {
    ("topic", "list"): {"-t", "--show-types", "-v", "--verbose", "-c", "--count-topics", "--include-hidden-topics"},
    ("topic", "info"): {"-v", "--verbose"},
    ("topic", "echo"): {"--once", "--no-arr", "--no-str", "--qos-profile", "--qos-reliability", "--qos-durability",
                        "--qos-depth", "--qos-history", "--csv", "--field", "-f", "--flow-style"},
    ("topic", "hz"): {"--window", "-w", "--filter"},
    ("topic", "type"): set(),
    ("topic", "bw"): set(),
    ("topic", "pub"): {"--once", "-1", "--rate", "-r", "--times", "-t"},
    ("interface", "show"): set(),
    ("interface", "list"): set(),
    ("run", None): {"--prefix"},                          # arguments after <package> <executable> belong to the program
    ("launch", None): {"--show-args", "--show-arguments", "-s", "--debug", "-d", "--print", "--print-description", "-p",
                       "--noninteractive", "-n", "--launch-prefix"},
    ("node", "list"): {"-a", "--all", "-c", "--count-nodes"},
    ("node", "info"): set(),
    ("lifecycle", "set"): set(), ("lifecycle", "get"): set(), ("lifecycle", "list"): set(), ("lifecycle", "nodes"): set(),
    ("service", "list"): {"-t", "--show-types", "-c", "--count-services"},
    ("service", "call"): set(), ("service", "type"): set(), ("service", "find"): set(),
    ("pkg", "list"): set(), ("pkg", "prefix"): {"--share"}, ("pkg", "executables"): set(), ("pkg", "xml"): set(),
    ("param", "list"): set(), ("param", "get"): set(), ("param", "set"): set(), ("param", "dump"): set(),
    ("action", "list"): {"-t", "--show-types"}, ("action", "info"): set(),
    ("action", "send_goal"): {"-f", "--feedback", "-t"},   # Humble: [-f] [-t N] action_name action_type goal
}
GLOBAL_FLAGS = {"-h", "--help"}


def _inflation(d, r=0.25, radius=0.55, k=3.0):
    """Nav2 inflation cost at distance d (the formula the readings state)."""
    if d <= 0:
        return 254
    if d <= r:
        return 253
    return int(252 * exp(-k * (d - r))) if d <= radius else 0


# Calculations a reading may state, recomputed independently. A check is reported only when ALL of its
# literal strings occur in the reading, so a unit never shows checks for numbers it does not contain.
# (name, computed value, value the reading states, literals that identify the calculation in the reading)
KNOWN_CALCULATIONS = [
    ("beam end point, sensor frame", (round(2.0 * cos(radians(30)), 2), round(2.0 * sin(radians(30)), 2)), (1.73, 1.00),
     ["cos 30° = 1.73"]),
    ("beam end point, map frame (robot (1.0, 1.0), heading 0, sensor at centre)",
     (round(1.0 + 2.0 * cos(radians(30)), 2), round(1.0 + 2.0 * sin(radians(30)), 2)), (2.73, 2.00), ["(2.73, 2.00)"]),
    ("drift 10 m at 1 deg", round(10 * sin(radians(1)), 2), 0.17, ["sin(1°) = 0.17"]),
    ("drift 10 m at 2 deg", round(10 * sin(radians(2)), 2), 0.35, ["sin(2°) = 0.35"]),
    ("drift 20 m at 0.5 deg", round(20 * sin(radians(0.5)), 2), 0.17, ["sin 0.5° ≈ 0.17"]),
    ("grid width 200 cells x 0.05 m", round(200 * 0.05, 2), 10.0, ["200 cells wide at 0.05"]),
    ("quaternion for yaw pi/2 (z, w)", (round(sin(pi / 4), 4), round(cos(pi / 4), 4)), (0.7071, 0.7071), ["0.7071"]),
    ("quaternion for yaw pi (z, w)", (round(sin(pi / 2), 4), round(cos(pi / 2), 4)), (1.0, 0.0), ["(0, 0, 1, 0)"]),
    ("world (1.5, 1.45) -> map with map = world + (3.0, -0.5)", (round(1.5 + 3.0, 2), round(1.45 - 0.5, 2)), (4.5, 0.95),
     ["(4.50, 0.95)", "(1.50, 1.45)"]),
    ("world (-2.0, 2.4) -> map", (round(-2.0 + 3.0, 2), round(2.4 - 0.5, 2)), (1.0, 1.9), ["(1.00, 1.90)", "(−2.00, 2.40)"]),
    ("chassis corner distance sqrt(0.20^2 + 0.14^2)", round(hypot(0.20, 0.14), 3), 0.244, ["0.244"]),
    ("inflation cost at 0.30 m", _inflation(0.30), 216, ["216"]),
    ("inflation cost at doorway centre (0.45 m)", _inflation(0.45), 138, ["138"]),
    ("inflation cost at corridor centre (0.475 m)", _inflation(0.475), 128, ["128"]),
    ("inflation cost at pillar-gap centre (0.275 m)", _inflation(0.275), 233, ["233"]),
    ("straight-line distance start -> (4.5, 0.95)", round(hypot(4.5, 0.95), 1), 4.6, ["4.6 m"]),
]
SUBCOMMAND_VERBS = {"topic", "interface", "node", "lifecycle", "service", "pkg", "param", "action"}
CMD_RE = re.compile(r"`(ros2 [^`]+)`|^\s*(ros2 [^\n#]+)", re.M)
TOPIC_RE = re.compile(r"(?<![\w/])(/[a-z_]+(?:/[a-z_]+)*)\b")
FRAME_WORDS = ("map", "odom", "base_link", "lidar_link", "base_footprint", "laser")


def _norm(s: str) -> str:
    return " ".join(s.split())


def check_humble(cmd: str) -> str | None:
    # only the ros2 command itself: stop at a pipe / command separator (flags after it belong to grep etc.)
    # quoted arguments (YAML goals, messages) are single values, never flags: "{... z: -0.7071 ...}"
    cmd = re.sub(r'"[^"]*"|\'[^\']*\'', "QUOTED", cmd)
    cmd = re.split(r"\s(?:\||&&|;)\s?", cmd, maxsplit=1)[0]
    parts = cmd.split()
    if len(parts) < 2:
        return "incomplete command"
    verb = parts[1]
    sub = parts[2] if len(parts) > 2 and verb in SUBCOMMAND_VERBS else None
    allowed = HUMBLE_CLI.get((verb, sub))
    if allowed is None:
        return f"'ros2 {verb} {sub or ''}' not in the checked Humble command list"
    args = parts[2:]
    if verb == "run":
        args = []        # everything after <package> <executable> belongs to the program or to --ros-args
    for tok in args:
        if tok == "--ros-args":
            break                                   # node arguments (-p, -r) follow
        if tok.startswith("-") and tok.split("=")[0] not in allowed | GLOBAL_FLAGS:
            return f"flag {tok} not in the checked Humble flags for ros2 {verb} {sub or ''}"
    return None


def verify(plan: SlidePlan, doc: Document) -> tuple[str, int]:
    corpus = doc.full_text()
    ncorpus = _norm(corpus)
    code_text = "\n".join(b.text for b in doc.by_type("code"))
    issues = 0
    L = ["# Plan verification against the reading", "",
         f"Plan: {plan.deck_title} ({len(plan.slides)} slides). Source: `{doc.source_path}`.", ""]

    # commands
    L += ["## Commands", "", "| Slide | Command | In reading | ROS 2 Humble syntax |", "|---|---|---|---|"]
    seen = set()
    for s in plan.slides:
        text = "\n".join([s.visual.description, *s.key_points, s.speaker_notes])
        for m in CMD_RE.finditer(text):
            cmd = _norm((m.group(1) or m.group(2)).strip().rstrip(".,;"))
            if (s.number, cmd) in seen:
                continue
            seen.add((s.number, cmd))
            inread = cmd in _norm(code_text) or cmd in ncorpus
            hum = check_humble(cmd)
            issues += (not inread) + bool(hum)
            L.append(f"| {s.number} | `{cmd}` | {'yes' if inread else '**NO**'} | {'ok' if not hum else '**' + hum + '**'} |")
        for bid in s.code_block_ids:
            b = doc.block(bid)
            if b and b.type == "code" and (b.language or "").startswith(("bash", "sh")):
                for line in b.text.splitlines():
                    line = line.split("#")[0].strip()
                    if line.startswith("ros2 ") and (s.number, line) not in seen:
                        seen.add((s.number, line))
                        hum = check_humble(line)
                        issues += bool(hum)
                        L.append(f"| {s.number} | `{line}` (block {bid}) | yes (verbatim block) | {'ok' if not hum else '**' + hum + '**'} |")

    # topics and frames
    L += ["", "## Topics and frames", ""]
    topics, frames = set(), set()
    for s in plan.slides:
        text = " ".join([s.title, s.visual.description, *s.key_points, s.explanation])
        topics |= {t for t in TOPIC_RE.findall(text) if t.count("/") == 1 and len(t) > 2}
        frames |= {f for f in FRAME_WORDS if re.search(rf"(?<![\w/]){f}(?![\w/])", text)}
    for t in sorted(topics):
        ok = t in corpus
        issues += not ok
        L.append(f"- topic `{t}`: {'in reading' if ok else '**NOT in reading**'}")
    for f in sorted(frames):
        ok = re.search(rf"(?<![\w/]){f}(?![\w/])", corpus) is not None
        note = " (the reading says this robot has **no** base_footprint)" if f == "base_footprint" else ""
        issues += not ok
        L.append(f"- frame `{f}`: {'in reading' if ok else '**NOT in reading**'}{note}")

    # calculations recomputed
    L += ["", "## Calculations (recomputed independently)", ""]
    applicable = [c for c in KNOWN_CALCULATIONS if all(lit in corpus for lit in c[3])]
    if not applicable:
        L.append("- No known calculation pattern appears in this reading; nothing recomputed.")
    for name, got, stated, _lits in applicable:
        ok = got == stated
        issues += not ok
        L.append(f"- {name}: computed {got}, reading states {stated} -> {'OK' if ok else '**MISMATCH**'}")

    # numbers with units in key points must be in the reading
    L += ["", "## Values on slides (key points)", ""]
    unit = re.compile(r"(\d+(?:\.\d+)?)\s*(m|cm|Hz|°|deg)\b")
    vals = []
    for s in plan.slides:
        for kp in s.key_points:
            for m in unit.finditer(kp):
                v = m.group(1)
                ok = re.search(rf"(?<![\d.]){re.escape(v)}(?![\d])", corpus) is not None
                vals.append((s.number, m.group(0), ok))
    bad = [v for v in vals if not v[2]]
    issues += len(bad)
    L.append(f"{len(vals)} values checked; {len(bad)} not found verbatim in the reading" + (":" if bad else "."))
    L += [f"- slide {n}: `{v}`" for n, v, _ in bad]

    # supplementary
    L += ["", "## Supplementary (declared, not in the reading)", ""]
    L += [f"- slide {s.number} ({s.title}): {s.supplementary}" for s in plan.slides if s.supplementary] or ["None declared."]
    L += ["", f"**Result: {issues} issue(s).**"]
    return "\n".join(L) + "\n", issues
