"""Technical and grounding validation of generated slide content.

- Code: references must point at real code blocks / line ranges; custom (non-source) code is
  flagged as supplementary and syntax-checked (Python: ast; C/C++: structural heuristics).
- Values: numbers with units / pin numbers shown on slides must appear in the material.
- Identifiers: inline `code` spans must use identifiers that exist in the material.
- Terminal: commands and output lines must appear in the material.
- Nothing is ever reported as "tested": practical items are listed for learner verification.
"""
from __future__ import annotations

import ast
import re

from pydantic import BaseModel

from ppt_agent.document import Document, normalise_ws, strip_inline_md
from ppt_agent.schemas import PlannedSlide

UNIT_RE = re.compile(
    r"(?<![\w.])(\d+(?:[.,]\d+)?)\s*(V|mV|mA|µA|uA|A|kΩ|Ω|ohms?|ms|s|Hz|kHz|MHz|%|°C|nA|W|bps|baud)\b", re.I)
GPIO_RE = re.compile(r"\bGPIO\s?(\d+)\b", re.I)
CODE_SPAN_RE = re.compile(r"`([^`]+)`")
IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
COMMON_WORDS = {"if", "else", "true", "false", "void", "int", "bool", "return", "for", "while", "and", "or", "not",
                "def", "import", "from", "class", "self", "None", "True", "False", "print", "x", "i", "n"}


def _f(severity, code, message, slide=None):
    return {"severity": severity, "code": code, "message": message, "slide": slide}


def _strings(obj) -> list[str]:
    out = []
    if isinstance(obj, BaseModel):
        obj = obj.model_dump()
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in ("speaker_notes", "explanation", "illustration_prompt", "alt", "answer", "language", "block_id",
                     "source_image_block", "table_block_id", "lo_id", "id", "from_id", "to_id", "custom_code",
                     # learner fields that are not drawn on the slide (yet): notes, why-it-matters, terms, think-first
                     "narration_notes", "why_it_matters", "new_terms", "think_first",
                     # data, not words a student reads: style names and visual kinds ('grey' tone, 'illustration' kind).
                     # Found in the u1b run: a tone name made a false "British spelling 'grey'" report on slide 10.
                     "visual", "tone", "icon", "kind"):
                continue
            out += _strings(v)
    elif isinstance(obj, list):
        for v in obj:
            out += _strings(v)
    elif isinstance(obj, str):
        out.append(obj)
    return out


def on_slide_text(content: BaseModel) -> str:
    return "\n".join(_strings(content))


def _norm_num(s: str) -> str:
    return s.replace(",", ".").rstrip("0").rstrip(".") if "." in s or "," in s else s


def cpp_issues(code: str) -> list[str]:
    issues = []
    stripped = re.sub(r"//.*", "", code)
    stripped = re.sub(r"/\*.*?\*/", "", stripped, flags=re.S)
    stripped = re.sub(r'"([^"\\]|\\.)*"', '""', stripped)
    for o, c in ("{}", "()", "[]"):
        if stripped.count(o) != stripped.count(c):
            issues.append(f"unbalanced '{o}{c}' ({stripped.count(o)} vs {stripped.count(c)})")
    for i, ln in enumerate(stripped.splitlines(), 1):
        s = ln.strip()
        if not s or s.startswith("#") or s in ("else", "do"):
            continue
        if s.endswith(("{", "}", ";", ",", ":", "(", "||", "&&", "+", "-", "*", "/")):
            continue
        if re.match(r"^(if|else|for|while|switch)\b", s):          # control header, body on next line
            continue
        if re.match(r"^[A-Za-z_][\w:<>]*[\s\*&]+[A-Za-z_]\w*\s*\([^;]*\)$", s):  # function definition header
            continue
        issues.append(f"line {i}: statement may be missing ';' -> {s[:50]}")
    return issues


def python_issues(code: str) -> list[str]:
    try:
        ast.parse(code)
        return []
    except SyntaxError as e:
        return [f"line {e.lineno}: {e.msg}"]


def syntax_issues(code: str, language: str | None) -> list[str]:
    lang = (language or "").lower()
    if lang in ("py", "python", "python3", "circuitpython", "micropython"):
        return python_issues(code)
    if lang in ("c", "cpp", "c++", "arduino", "ino"):
        return cpp_issues(code)
    return []


def resolve_code(content: BaseModel, doc: Document, s: PlannedSlide) -> tuple[dict | None, list[dict]]:
    """Return ({text, language, first_line, block_id, supplementary}, findings)."""
    findings = []
    ref = getattr(content, "code", None)
    if ref is None:
        if s.layout == "code" and s.code_block_ids:
            b = doc.block(s.code_block_ids[0])
            return {"text": b.text, "language": b.language or "text", "first_line": 1, "block_id": b.id,
                    "supplementary": False}, findings
        return None, findings
    if ref.block_id:
        b = doc.block(ref.block_id)
        if b is None or b.type != "code":
            findings.append(_f("error", "bad_code_ref", f"Code reference {ref.block_id} is not a code block.", s.number))
            if s.code_block_ids:
                b = doc.block(s.code_block_ids[0])
            else:
                return None, findings
        lines = b.text.splitlines()
        a = ref.line_start or 1
        z = ref.line_end or len(lines)
        if a < 1 or z > len(lines) or a > z:
            findings.append(_f("warning", "bad_line_range", f"Line range {a}-{z} invalid for {b.id} ({len(lines)} lines); showing whole block.", s.number))
            a, z = 1, len(lines)
        text = "\n".join(lines[a - 1:z])
        # trim common indentation of a partial range
        ind = min((len(l) - len(l.lstrip()) for l in text.splitlines() if l.strip()), default=0)
        if ind:
            text = "\n".join(l[ind:] for l in text.splitlines())
        return {"text": text, "language": b.language or ref.language or "text", "first_line": a, "block_id": b.id,
                "supplementary": False}, findings
    if ref.custom_code:
        code = ref.custom_code.strip("\n")
        if normalise_ws(code) in normalise_ws(doc.full_text()):
            return {"text": code, "language": ref.language, "first_line": 1, "block_id": None, "supplementary": False}, findings
        findings.append(_f("warning", "supplementary_code", "Slide shows code that is not in the material (marked supplementary).", s.number))
        for issue in syntax_issues(code, ref.language):
            findings.append(_f("warning", "syntax", f"Supplementary code: {issue}", s.number))
        return {"text": code, "language": ref.language, "first_line": 1, "block_id": None, "supplementary": True}, findings
    return None, findings


def validate_slide(content: BaseModel, s: PlannedSlide, doc: Document) -> list[dict]:
    findings: list[dict] = []
    if s.layout == "section":
        return findings
    corpus_raw = doc.full_text()
    corpus = normalise_ws(strip_inline_md(corpus_raw)).lower()
    cited = normalise_ws(strip_inline_md("\n".join(doc.block(b).plain() for b in s.source_refs + s.code_block_ids
                                                    if doc.block(b)))).lower()
    text = on_slide_text(content)
    plain = strip_inline_md(text)

    # values with units
    corpus_nums = {(_norm_num(m.group(1)), m.group(2).lower()) for m in UNIT_RE.finditer(corpus_raw)}
    corpus_numbers = set(_norm_num(n) for n in re.findall(r"\d+(?:[.,]\d+)?", corpus_raw))
    for m in UNIT_RE.finditer(plain):
        key = (_norm_num(m.group(1)), m.group(2).lower())
        if key not in corpus_nums and key[0] not in corpus_numbers:
            findings.append(_f("warning", "unverified_value", f"Value '{m.group(0)}' not found in the material.", s.number))
    for m in GPIO_RE.finditer(plain):
        if not re.search(rf"\bGPIO\s?{m.group(1)}\b", corpus_raw, re.I) and not re.search(rf"\b{m.group(1)}\b", cited):
            findings.append(_f("warning", "unverified_value", f"'GPIO {m.group(1)}' not found in the material.", s.number))

    # identifiers in inline code
    idents = set(IDENT_RE.findall(corpus_raw))
    for span in CODE_SPAN_RE.findall(text):
        for tok in IDENT_RE.findall(span):
            if tok not in idents and tok not in COMMON_WORDS and len(tok) > 1:
                findings.append(_f("warning", "unverified_identifier", f"Identifier '{tok}' (in `{span}`) not found in the material.", s.number))

    # terminal lines
    if s.layout == "terminal":
        for ln in getattr(content, "lines", []):
            t = normalise_ws(ln.text).lower()
            if ln.kind in ("command", "output") and t and t not in corpus:
                sev = "warning" if ln.kind == "command" else "info"
                findings.append(_f(sev, "unverified_terminal_line", f"{ln.kind} line not in material: '{ln.text[:50]}'", s.number))
    if s.layout == "verification":
        for ln in getattr(content, "expected_output", []):
            t = normalise_ws(ln).lower()
            if t and t not in corpus:
                findings.append(_f("info", "unverified_output", f"Expected-output line not verbatim in material: '{ln[:50]}'", s.number))

    # code
    _, code_findings = resolve_code(content, doc, s)
    findings += code_findings
    if s.layout == "table" and getattr(content, "table_block_id", None):
        b = doc.block(content.table_block_id)
        if not b or b.type != "table":
            findings.append(_f("warning", "bad_table_ref", f"Table reference {content.table_block_id} is not a table.", s.number))
    if s.layout == "diagram":
        findings += diagram_findings(content, s, corpus_raw)
    if s.supplementary:
        findings.append(_f("info", "supplementary", f"Supplementary content: {s.supplementary}", s.number))
    return findings


def _num_in(value: float, corpus_numbers: set[str]) -> bool:
    cands = {_norm_num(f"{value:g}"), _norm_num(f"{value:.1f}"), _norm_num(f"{value:.2f}")}
    return bool(cands & corpus_numbers) or value == 0


def diagram_findings(content, s: PlannedSlide, corpus_raw: str) -> list[dict]:
    """Every value a diagram is computed from must come from the reading (grids are labelled illustrative)."""
    out = []
    nums = {_norm_num(n) for n in re.findall(r"-?\d+(?:[.,]\d+)?", corpus_raw)}
    kind = getattr(content, "diagram_kind", None)
    if kind == "beam_geometry" and content.beam:
        b = content.beam
        for name, v in (("distance", b.distance_m), ("angle", b.angle_deg), ("robot x", b.robot_x), ("robot y", b.robot_y),
                        ("heading", b.heading_deg), ("sensor offset", b.sensor_offset_x)):
            if not _num_in(v, nums):
                out.append(_f("warning", "unverified_value", f"Beam diagram {name} {v:g} not found in the material.", s.number))
    elif kind == "drift" and content.drift:
        for name, v in (("distance", content.drift.distance_m), ("heading error", content.drift.heading_error_deg)):
            if not _num_in(v, nums):
                out.append(_f("warning", "unverified_value", f"Drift diagram {name} {v:g} not found in the material.", s.number))
    elif kind == "frame_chain" and content.chain:
        for l in content.chain.links:
            for token in (l.parent, l.child):
                if token not in corpus_raw:
                    out.append(_f("warning", "unverified_identifier", f"Frame '{token}' not found in the material.", s.number))
            if l.provider.lower() not in corpus_raw.lower():
                out.append(_f("info", "unverified_identifier", f"Frame-link provider '{l.provider}' is not verbatim in the material.", s.number))
    elif kind == "pose_effect" and content.pose_effect:
        pe = content.pose_effect
        if not _num_in(pe.distance_m, nums):
            out.append(_f("warning", "unverified_value", f"Pose diagram distance {pe.distance_m:g} not found in the material.", s.number))
        out.append(_f("info", "illustrative_diagram", "Pose-effect panels: poses other than the reading's worked example "
                                                      "are illustrative variations.", s.number))
    elif kind == "loop_closure":
        out.append(_f("info", "illustrative_diagram", "Loop-closure diagram is conceptual (no numeric correction).", s.number))
    elif kind == "occupancy_grid" and content.grid:
        out.append(_f("info", "illustrative_diagram", "Occupancy-grid layout is an illustrative example; cell states are "
                                                      "computed by ray casting from the drawn walls and beams.", s.number))
    else:
        out.append(_f("error", "diagram_spec_missing", f"Diagram kind '{kind}' has no matching specification.", s.number))
    return out


def source_code_report(doc: Document) -> list[dict]:
    """Syntax status of every code block in the material (intentional errors in debug exercises are expected)."""
    out = []
    for b in doc.by_type("code"):
        issues = syntax_issues(b.text, b.language)
        if issues:
            debug = any("debug" in p.lower() for p in b.section_path)
            out.append({"block": b.id, "language": b.language, "issues": issues,
                        "note": "inside a debugging exercise (likely intentional)" if debug else "check the source"})
    return out


PRACTICAL_LAYOUTS = {"code", "terminal", "activity", "verification", "predict", "troubleshooting"}


def practical_items(plan_slides: list[PlannedSlide]) -> list[dict]:
    return [{"slide": s.number, "title": s.title, "layout": s.layout,
             "status": "NOT EXECUTED - requires practical verification by the instructor/learners"}
            for s in plan_slides if s.layout in PRACTICAL_LAYOUTS]
