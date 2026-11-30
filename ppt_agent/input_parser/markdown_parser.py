"""Markdown -> Document blocks (also used for markdown-in-DOCX and PDF->markdown)."""
from __future__ import annotations

import re

from markdown_it import MarkdownIt
from markdown_it.token import Token

from ppt_agent.document import Block, Document

_CALLOUT_PATTERNS = [
    (re.compile(r"^\**\s*try it\b", re.I), "try_it"),
    (re.compile(r"^\**\s*assumptions?\b", re.I), "assumption"),
    (re.compile(r"^\**\s*teaching model\b", re.I), "teaching_model"),
    (re.compile(r"^\**\s*example values?\b", re.I), "example_values"),
    (re.compile(r"^\**\s*(note|tip|important|warning|caution)\b", re.I), "note"),
]


def _md() -> MarkdownIt:
    return MarkdownIt("commonmark", {"html": False}).enable("table").enable("strikethrough")


def _inline_text(tok: Token) -> str:
    """Reconstruct inline markdown (keeping **bold**, *em* and `code`) from an inline token."""
    if not tok.children:
        return tok.content
    out = []
    for c in tok.children:
        t = c.type
        if t == "text":
            out.append(c.content)
        elif t == "code_inline":
            out.append(f"`{c.content}`")
        elif t in ("strong_open", "strong_close"):
            out.append("**")
        elif t in ("em_open", "em_close"):
            out.append("*")
        elif t in ("softbreak", "hardbreak"):
            out.append(" ")
        elif t == "image":
            out.append(f"![{c.content}]({c.attrs.get('src', '')})")
        elif t in ("link_open", "link_close", "s_open", "s_close"):
            pass
        else:
            out.append(c.content)
    return "".join(out).strip()


def _images_in(tok: Token) -> list[tuple[str, str]]:
    return [(c.attrs.get("src", ""), c.content) for c in (tok.children or []) if c.type == "image"]


def classify_callout(text: str) -> str:
    t = text.lstrip("> ").strip()
    for pat, kind in _CALLOUT_PATTERNS:
        if pat.search(t):
            return kind
    return "other"


class _Builder:
    def __init__(self) -> None:
        self.blocks: list[Block] = []
        self.path: list[tuple[int, str]] = []

    def section_path(self) -> list[str]:
        return [t for _, t in self.path]

    def add(self, **kw) -> Block:
        b = Block(id=f"B{len(self.blocks) + 1:04d}", section_path=self.section_path(), **kw)
        self.blocks.append(b)
        return b

    def heading(self, level: int, text: str) -> None:
        while self.path and self.path[-1][0] >= level:
            self.path.pop()
        self.add(type="heading", level=level, text=text)
        self.path.append((level, text))


def parse_markdown_text(text: str) -> tuple[str, list[Block]]:
    tokens = _md().parse(text)
    b = _Builder()
    i = 0
    n = len(tokens)
    while i < n:
        tok = tokens[i]
        t = tok.type
        if t == "heading_open":
            level = int(tok.tag[1])
            b.heading(level, _inline_text(tokens[i + 1]))
            i += 3
            continue
        if t == "paragraph_open":
            inline = tokens[i + 1]
            imgs = _images_in(inline)
            txt = _inline_text(inline)
            if imgs and re.fullmatch(r"(!\[[^\]]*\]\([^)]*\)\s*)+", txt):
                for src, alt in imgs:
                    b.add(type="image", src=src, alt=alt)
            elif txt:
                b.add(type="paragraph", text=txt)
            i += 3
            continue
        if t in ("bullet_list_open", "ordered_list_open"):
            items, j = _collect_list(tokens, i)
            b.add(type="list", items=items, ordered=(t == "ordered_list_open"))
            i = j
            continue
        if t in ("fence", "code_block"):
            lang = (tok.info or "").strip().split(" ")[0] or None
            b.add(type="code", text=tok.content.rstrip("\n"), language=lang)
            i += 1
            continue
        if t == "table_open":
            rows, j = _collect_table(tokens, i)
            b.add(type="table", rows=rows)
            i = j
            continue
        if t == "blockquote_open":
            j, depth = i + 1, 1
            while j < n and depth:
                if tokens[j].type == "blockquote_open":
                    depth += 1
                elif tokens[j].type == "blockquote_close":
                    depth -= 1
                j += 1
            inner = tokens[i + 1 : j - 1]
            text_parts, rows = [], []
            k = 0
            while k < len(inner):
                it = inner[k]
                if it.type == "inline":
                    text_parts.append(_inline_text(it))
                elif it.type in ("bullet_list_open", "ordered_list_open"):
                    items, kk = _collect_list(inner, k)
                    ordered = it.type == "ordered_list_open"
                    text_parts.extend((f"{x + 1}. " if ordered else "- ") + s for x, s in enumerate(items))
                    k = kk
                    continue
                elif it.type == "table_open":
                    rows, kk = _collect_table(inner, k)
                    text_parts.append("\n".join(" | ".join(r) for r in rows))
                    k = kk
                    continue
                elif it.type in ("fence", "code_block"):
                    text_parts.append(f"```\n{it.content.rstrip()}\n```")
                k += 1
            body = "\n".join(p for p in text_parts if p)
            b.add(type="callout", text=body, callout_kind=classify_callout(body), rows=rows)
            i = j
            continue
        if t == "hr":
            b.add(type="rule")
            i += 1
            continue
        i += 1

    title = next((x.text for x in b.blocks if x.type == "heading"), "Untitled")
    return title, b.blocks


def _collect_list(tokens: list[Token], i: int) -> tuple[list[str], int]:
    """Collect a (possibly nested) list starting at tokens[i]; nested items are indented with '  '."""
    items: list[str] = []
    depth = 0
    j = i
    item_depth = -1
    while j < len(tokens):
        tk = tokens[j]
        if tk.type in ("bullet_list_open", "ordered_list_open"):
            depth += 1
        elif tk.type in ("bullet_list_close", "ordered_list_close"):
            depth -= 1
            if depth == 0:
                return items, j + 1
        elif tk.type == "list_item_open":
            item_depth = depth
        elif tk.type == "inline" and item_depth > 0:
            prefix = "  " * (item_depth - 1)
            items.append(prefix + _inline_text(tk))
        elif tk.type in ("fence", "code_block"):
            items.append("```" + tk.content.rstrip() + "```")
        j += 1
    return items, j


def _collect_table(tokens: list[Token], i: int) -> tuple[list[list[str]], int]:
    rows: list[list[str]] = []
    row: list[str] = []
    j = i
    while j < len(tokens):
        tk = tokens[j]
        if tk.type == "tr_open":
            row = []
        elif tk.type == "inline":
            row.append(_inline_text(tk))
        elif tk.type == "tr_close":
            rows.append(row)
        elif tk.type == "table_close":
            return rows, j + 1
        j += 1
    return rows, j


def parse_markdown_file(path: str) -> Document:
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    title, blocks = parse_markdown_text(text)
    return Document(title=title, source_path=str(path), source_format="markdown", blocks=blocks)
