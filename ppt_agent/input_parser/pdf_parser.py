"""PDF -> Document via pymupdf4llm (layout-aware PDF->Markdown), then the markdown parser."""
from __future__ import annotations

from ppt_agent.document import Document
from ppt_agent.input_parser.markdown_parser import parse_markdown_text


def parse_pdf(path: str, asset_dir: str | None = None) -> Document:
    import pymupdf4llm

    kwargs = {}
    if asset_dir:
        kwargs.update(write_images=True, image_path=asset_dir)
    md = pymupdf4llm.to_markdown(path, **kwargs)
    title, blocks = parse_markdown_text(md)
    for b in blocks:
        if b.type == "image" and b.src and not b.src.startswith("http"):
            b.local_path = b.src
    warnings = ["PDF converted with layout heuristics; headings and code blocks may be approximate."]
    return Document(title=title, source_path=str(path), source_format="pdf", blocks=blocks, warnings=warnings)
