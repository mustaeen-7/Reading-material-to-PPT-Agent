"""Measure a reference deck (words per slide, sentence length, words per bullet) and write thresholds.

Usage: python tools/measure_deck.py <deck.pptx> <out.json>
Read-only on the deck. Counts only text the learner sees (title, body, labels). Notes are not counted.
"""
from __future__ import annotations

import json
import re
import statistics as st
import sys
from pathlib import Path

from pptx import Presentation


def slide_lines(slide) -> list[str]:
    out = []
    for sh in slide.shapes:
        if sh.has_text_frame:
            for para in sh.text_frame.paragraphs:
                t = "".join(r.text for r in para.runs).strip()
                if t:
                    out.append(t)
        elif getattr(sh, "has_table", False) and sh.has_table:
            for row in sh.table.rows:
                for c in row.cells:
                    if c.text.strip():
                        out.append(c.text.strip())
    return out


def words(s: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9][A-Za-z0-9'.\-]*", s)


def is_running_text(line: str) -> bool:
    """Spec 17.9: sentence statistics count running text only. A label or list item (a short line with no sentence
    punctuation) is not a sentence; counting those gave a useless median of 4 words."""
    return len(words(line)) >= 5 and re.search(r"[.!?][\"')\]]?\s*$", line.strip()) is not None


def sentences(lines: list[str]) -> list[str]:
    out = []
    for ln in lines:
        if not is_running_text(ln):
            continue
        out += [x for x in re.split(r"(?<=[.!?])\s+", ln) if x.strip()]
    return out


def pct(vals, q):
    vals = sorted(vals)
    return vals[min(len(vals) - 1, int(round(q * (len(vals) - 1))))]


def main(src: str, dst: str) -> None:
    prs = Presentation(src)
    per_slide, sent_lens, bullet_lens = [], [], []
    for i, sl in enumerate(prs.slides, 1):
        lines = slide_lines(sl)
        w = sum(len(words(x)) for x in lines)
        per_slide.append({"slide": i, "words": w, "lines": len(lines), "text": " / ".join(lines)[:160]})
        for s in sentences(lines):
            sent_lens.append(len(words(s)))
        bullet_lens += [len(words(x)) for x in lines]
    content = [p["words"] for p in per_slide if p["words"] >= 15]   # skip bookends and near-empty slides
    res = {
        "source": Path(src).name, "slides": len(per_slide), "content_slides_counted": len(content),
        "words_per_slide": {"median": st.median(content), "mean": round(st.mean(content), 1),
                            "p75": pct(content, .75), "p90": pct(content, .9), "max": max(content)},
        "sentence_words": {"median": st.median(sent_lens), "mean": round(st.mean(sent_lens), 1),
                           "p90": pct(sent_lens, .9), "max": max(sent_lens)},
        "line_words": {"median": st.median(bullet_lens), "p90": pct(bullet_lens, .9)},
        "per_slide": per_slide,
    }
    Path(dst).write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k != "per_slide"}, indent=2))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
