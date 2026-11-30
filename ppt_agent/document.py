"""Normalised document model shared by every stage.

Every block gets a stable id (B0001, B0002, ...). Later stages cite these ids so that
every slide can be traced back to the reading material.
"""
from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field

BlockType = Literal["heading", "paragraph", "list", "code", "table", "callout", "image", "rule"]
CalloutKind = Literal["try_it", "assumption", "teaching_model", "example_values", "note", "other"]


class Block(BaseModel):
    id: str
    type: BlockType
    text: str = ""                      # heading/paragraph/callout text (inline markdown kept)
    level: int | None = None            # heading level (1..6)
    items: list[str] = Field(default_factory=list)      # list items
    ordered: bool = False
    language: str | None = None         # code language
    rows: list[list[str]] = Field(default_factory=list)  # table rows (first row = header)
    src: str | None = None              # image source (url or extracted path)
    alt: str | None = None
    local_path: str | None = None       # image downloaded/extracted locally
    callout_kind: CalloutKind | None = None
    section_path: list[str] = Field(default_factory=list)

    def plain(self) -> str:
        """Plain-text rendering used for prompts, search and grounding checks."""
        if self.type == "heading":
            return "#" * (self.level or 1) + " " + self.text
        if self.type == "list":
            return "\n".join(
                (f"{i + 1}. " if self.ordered else "- ") + it for i, it in enumerate(self.items)
            )
        if self.type == "code":
            return f"```{self.language or ''}\n{self.text}\n```"
        if self.type == "table":
            return "\n".join(" | ".join(r) for r in self.rows)
        if self.type == "image":
            return f"[image: {self.alt or ''}]({self.src or ''})"
        if self.type == "rule":
            return "---"
        if self.type == "callout":
            return f"> [{self.callout_kind}] {self.text}"
        return self.text


class Document(BaseModel):
    title: str
    source_path: str
    source_format: Literal["docx", "markdown", "pdf"]
    blocks: list[Block]
    warnings: list[str] = Field(default_factory=list)

    def block(self, block_id: str) -> Block | None:
        for b in self.blocks:
            if b.id == block_id:
                return b
        return None

    def by_type(self, t: str) -> list[Block]:
        return [b for b in self.blocks if b.type == t]

    def headings(self) -> list[Block]:
        return self.by_type("heading")

    def to_prompt_text(self, block_ids: list[str] | None = None) -> str:
        """Compact, citation-friendly serialisation: each block prefixed by its id."""
        wanted = set(block_ids) if block_ids else None
        out = []
        for b in self.blocks:
            if wanted is not None and b.id not in wanted:
                continue
            if b.type == "rule":
                continue
            out.append(f"[{b.id}] {b.plain()}")
        return "\n\n".join(out)

    def stats(self) -> dict:
        counts: dict[str, int] = {}
        for b in self.blocks:
            counts[b.type] = counts.get(b.type, 0) + 1
        words = sum(len(b.plain().split()) for b in self.blocks)
        return {"blocks": len(self.blocks), "words": words, **counts}

    def full_text(self) -> str:
        return "\n".join(b.plain() for b in self.blocks)


_WS = re.compile(r"\s+")


def normalise_ws(s: str) -> str:
    return _WS.sub(" ", s).strip()


def strip_inline_md(s: str) -> str:
    """Remove inline markdown emphasis/code markers for plain comparisons."""
    s = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)
    s = s.replace("**", "").replace("__", "").replace("`", "")
    s = re.sub(r"(?<!\w)\*(?!\s)([^*]+)(?<!\s)\*(?!\w)", r"\1", s)
    return s
