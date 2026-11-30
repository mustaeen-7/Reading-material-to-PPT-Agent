"""DOCX -> Document.

Two kinds of DOCX occur in practice:
1. *Markdown-in-DOCX*: markdown pasted as plain "Normal" paragraphs (the Applied IoT
   benchmark is like this). Detected heuristically and routed through the markdown parser.
2. *Structured DOCX*: real Heading styles, list styles, tables, monospace code runs and
   embedded images. Walked in body order so tables/images stay in sequence.
"""
from __future__ import annotations

import os
import re

import docx
from docx.document import Document as DocxDocument
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph

from ppt_agent.document import Block, Document
from ppt_agent.input_parser.markdown_parser import _Builder, classify_callout, parse_markdown_text

_MD_LINE = re.compile(r"^(#{1,6}\s|```|[-*]\s|\d+\.\s|>\s?|\|.*\|$|---$)")
_MONO_FONTS = {"consolas", "courier new", "courier", "menlo", "monaco", "source code pro",
               "lucida console", "roboto mono", "fira code", "jetbrains mono", "cascadia code"}


def looks_like_markdown(paragraph_texts: list[str]) -> bool:
    lines = [t for t in paragraph_texts if t.strip()]
    if not lines:
        return False
    md = sum(1 for t in lines if _MD_LINE.match(t.strip()))
    has_heading = any(t.startswith("#") for t in lines)
    has_fence = sum(1 for t in lines if t.strip().startswith("```")) >= 2
    return has_heading and (md / len(lines) > 0.15 or has_fence)


def _iter_body(d: DocxDocument):
    body = d.element.body
    for child in body.iterchildren():
        if child.tag == qn("w:p"):
            yield Paragraph(child, d)
        elif child.tag == qn("w:tbl"):
            yield Table(child, d)


def _para_inline_md(p: Paragraph) -> str:
    out = []
    for r in p.runs:
        t = r.text
        if not t:
            continue
        font = (r.font.name or "").lower()
        if font in _MONO_FONTS:
            out.append(f"`{t}`")
        elif r.bold:
            out.append(f"**{t}**")
        elif r.italic:
            out.append(f"*{t}*")
        else:
            out.append(t)
    s = "".join(out) or p.text
    return s.replace("****", "").replace("``", "").strip()


_CODE_START = re.compile(
    r"^(#!|import\s+\w|from\s+[\w.]+\s+import\s|def\s+\w+\(|class\s+\w+[(:]|if\s+__name__|return\b|"
    r"print\(|self\.|elif\b|else:|try:|except\b|while\s.*:$|for\s.*:$|with\s.*:$|@\w+|"
    r"cd\s+[~/.\w]|ls(\s|$)|source\s|ros2\s|colcon\s|python3?\s+\S+\.py|pip3?\s|sudo\s|mkdir\s|touch\s|"
    r"chmod\s|export\s+\w+=|git\s|apt(-get)?\s|#include\s|#define\s|void\s+\w+\(|int\s+\w+|bool\s+\w+|"
    r"\}|\{$|//)"
)
_CALLISH = re.compile(r"^[\w.\[\]]+\s*\(.*\)\s*;?\s*(#.*)?$")
_ASSIGN = re.compile(r"^[\w.\[\]]+\s*(=|\+=|-=)\s*[^=].*$")


def looks_like_code_line(text: str) -> bool:
    """Heuristic for unformatted code pasted into DOCX (no monospace font, no style)."""
    raw = text.replace("\xa0", " ").rstrip()
    s = raw.strip()
    if not s or len(s) > 160:
        return False
    words = s.split()
    prose = len(words) >= 7 and s.endswith((".", "!", "?", ":")) and not s.endswith("):")
    if prose and not s.startswith(("#!", "//")):
        return False
    if _CODE_START.match(s):
        return True
    if raw.startswith(("    ", "\t")) and len(words) <= 12:
        return True
    if _CALLISH.match(s) and len(words) <= 8:
        return True
    if _ASSIGN.match(s) and len(words) <= 8 and not s.endswith("."):
        return True
    return False


def guess_language(lines: list[str]) -> str | None:
    text = "\n".join(lines)
    if re.search(r"^\s*(cd|ros2|colcon|source|ls|mkdir|sudo|pip3?|python3?\s+\S+\.py)\b", text, re.M):
        if not re.search(r"^\s*(import|def|from)\s", text, re.M):
            return "bash"
    if re.search(r"^\s*(import\s+\w|def\s|from\s+\S+\s+import|print\()", text, re.M) or "rclpy" in text:
        return "python"
    if re.search(r"(#include|void\s+\w+\(|pinMode|digitalWrite)", text):
        return "cpp"
    return None


def _is_code_para(p: Paragraph) -> bool:
    style = (p.style.name or "").lower() if p.style is not None else ""
    if "code" in style or "source" in style or "preformatted" in style:
        return True
    runs = [r for r in p.runs if r.text.strip()]
    if runs and all((r.font.name or "").lower() in _MONO_FONTS for r in runs):
        return True
    shd = p._p.pPr.find(qn("w:shd")) if p._p.pPr is not None else None
    if shd is not None and (shd.get(qn("w:fill")) or "auto").lower() not in ("auto", "ffffff"):
        return True
    numbered = p._p.pPr is not None and p._p.pPr.numPr is not None
    return (not numbered) and looks_like_code_line(p.text)


def _pseudo_heading_level(p: Paragraph) -> int | None:
    """Bold-only short lines act as headings in pasted documents."""
    text = p.text.replace("\xa0", " ").strip()
    runs = [r for r in p.runs if r.text.strip()]
    if not runs or not all(r.bold for r in runs):
        return None
    if len(text) > 90 or text.endswith((".", ",", ";")) or looks_like_code_line(text):
        return None
    if p._p.pPr is not None and p._p.pPr.numPr is not None:
        return None
    if re.match(r"^\d+\.\d+\s", text):
        return 2
    return 3


def _list_info(p: Paragraph) -> tuple[bool, bool, int]:
    """(is_list, ordered, level)"""
    style = (p.style.name or "") if p.style is not None else ""
    numpr = p._p.pPr.numPr if p._p.pPr is not None else None
    if numpr is None and not style.lower().startswith("list"):
        return False, False, 0
    level = 0
    if numpr is not None and numpr.ilvl is not None:
        level = int(numpr.ilvl.val)
    ordered = "number" in style.lower()
    return True, ordered, level


def _heading_level(p: Paragraph) -> int | None:
    style = (p.style.name or "") if p.style is not None else ""
    m = re.match(r"Heading\s*(\d)", style, re.I)
    if m:
        return int(m.group(1))
    if style.lower() == "title":
        return 1
    return None


def _extract_images(p: Paragraph, d: DocxDocument, asset_dir: str | None, counter: list[int]) -> list[str]:
    paths = []
    for blip in p._p.iter(qn("a:blip")):
        rid = blip.get(qn("r:embed"))
        if not rid or rid not in d.part.related_parts:
            continue
        part = d.part.related_parts[rid]
        counter[0] += 1
        ext = os.path.splitext(part.partname)[1] or ".png"
        if asset_dir:
            os.makedirs(asset_dir, exist_ok=True)
            fp = os.path.join(asset_dir, f"docx_image_{counter[0]:03d}{ext}")
            with open(fp, "wb") as fh:
                fh.write(part.blob)
            paths.append(fp)
        else:
            paths.append(f"docx:{part.partname}")
    return paths


def parse_docx(path: str, asset_dir: str | None = None) -> Document:
    d = docx.Document(path)
    paras = [p.text for p in d.paragraphs]
    styles = {(p.style.name if p.style is not None else "Normal") for p in d.paragraphs}
    has_heading_styles = any(re.match(r"Heading\s*\d", s or "", re.I) for s in styles)

    if not has_heading_styles and looks_like_markdown(paras):
        text = "\n".join(paras)
        title, blocks = parse_markdown_text(text)
        return Document(title=title, source_path=str(path), source_format="docx", blocks=blocks,
                        warnings=["DOCX contains raw Markdown in plain paragraphs; parsed as Markdown."])

    b = _Builder()
    warnings: list[str] = []
    code_buf: list[str] = []
    list_buf: list[str] = []
    list_ordered = False
    img_counter = [0]

    def flush_code():
        if code_buf:
            lines = [ln.replace("\xa0", " ").rstrip() for ln in code_buf]
            b.add(type="code", text="\n".join(lines).strip("\n"), language=guess_language(lines))
            code_buf.clear()

    first_heading_done = [False]

    def flush_list():
        if list_buf:
            b.add(type="list", items=list(list_buf), ordered=list_ordered)
            list_buf.clear()

    for el in _iter_body(d):
        if isinstance(el, Table):
            flush_code(); flush_list()
            rows = [[c.text.strip() for c in r.cells] for r in el.rows]
            # de-duplicate merged cells repeated by python-docx
            rows = [[c for k, c in enumerate(r) if k == 0 or c != r[k - 1] or c == ""] for r in rows]
            if rows:
                b.add(type="table", rows=rows)
            continue
        p: Paragraph = el
        imgs = _extract_images(p, d, asset_dir, img_counter)
        text = p.text.rstrip()
        if imgs:
            flush_code(); flush_list()
            for ip in imgs:
                b.add(type="image", src=ip, local_path=ip if os.path.exists(ip) else None,
                      alt=text or None)
            if not text.strip():
                continue
        if not text.strip():
            if code_buf:
                code_buf.append("")  # keep blank lines inside a code listing
            continue
        lvl = _heading_level(p)
        if lvl is None and not has_heading_styles and not _is_code_para(p):
            lvl = _pseudo_heading_level(p)
            if lvl is not None and not first_heading_done[0]:
                lvl = 1
        if lvl and text.strip():
            flush_code(); flush_list()
            first_heading_done[0] = True
            b.heading(lvl, text.replace("\xa0", " ").strip())
            continue
        if _is_code_para(p):
            flush_list()
            code_buf.append(p.text)
            continue
        flush_code()
        is_list, ordered, level = _list_info(p)
        if is_list and text.strip():
            if not list_buf:
                list_ordered = ordered
            list_buf.append("  " * level + _para_inline_md(p))
            continue
        flush_list()
        if not text.strip():
            continue
        md = _para_inline_md(p)
        kind = classify_callout(md)
        if kind in ("try_it", "assumption", "teaching_model") and len(md) < 2000:
            b.add(type="callout", text=md, callout_kind=kind)
        else:
            b.add(type="paragraph", text=md)
    flush_code(); flush_list()

    if not has_heading_styles:
        warnings.append("No heading styles found; headings inferred from bold lines and code from "
                        "code-like lines (heuristic, verify code blocks).")
    title = next((x.text for x in b.blocks if x.type == "heading"), os.path.splitext(os.path.basename(path))[0])
    return Document(title=title, source_path=str(path), source_format="docx", blocks=b.blocks, warnings=warnings)
