"""Input parsing: DOCX, Markdown and PDF into a normalised `Document`."""
from __future__ import annotations

import hashlib
import io
import os
import urllib.request

from ppt_agent.document import Document

SUPPORTED = {".docx": "docx", ".md": "markdown", ".markdown": "markdown", ".pdf": "pdf"}


def parse_document(path: str, asset_dir: str | None = None) -> Document:
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED:
        raise ValueError(f"Unsupported input format '{ext}'. Supported: {', '.join(SUPPORTED)}")
    if ext == ".docx":
        from ppt_agent.input_parser.docx_parser import parse_docx
        doc = parse_docx(path, asset_dir=asset_dir)
    elif ext == ".pdf":
        from ppt_agent.input_parser.pdf_parser import parse_pdf
        doc = parse_pdf(path, asset_dir=asset_dir)
    else:
        from ppt_agent.input_parser.markdown_parser import parse_markdown_file
        doc = parse_markdown_file(path)
    _check_structure(doc)
    return doc


def _check_structure(doc: Document) -> None:
    if len(doc.blocks) < 5:
        doc.warnings.append("Very little content was extracted; check the input file.")
    seen: dict[str, str] = {}
    for b in doc.blocks:
        if b.type in ("paragraph", "code") and len(b.text) > 80:
            key = " ".join(b.text.split()).lower()
            if key in seen:
                doc.warnings.append(f"Duplicate content: {b.id} repeats {seen[key]}.")
            else:
                seen[key] = b.id


def fetch_remote_images(doc: Document, asset_dir: str, timeout: float = 15.0) -> list[str]:
    """Download http(s) images referenced by the document into asset_dir (validated with Pillow).

    Returns warnings. Downloaded files are treated as untrusted data: only decoded as images.
    """
    from PIL import Image

    warnings = []
    os.makedirs(asset_dir, exist_ok=True)
    for b in doc.blocks:
        if b.type != "image" or not b.src or b.local_path:
            continue
        if not b.src.lower().startswith(("http://", "https://")):
            continue
        name = hashlib.sha1(b.src.encode()).hexdigest()[:16] + ".png"
        dest = os.path.join(asset_dir, name)
        try:
            if not os.path.exists(dest):
                req = urllib.request.Request(b.src, headers={"User-Agent": "ppt-agent/1.0"})
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    data = r.read(25_000_000)
                img = Image.open(io.BytesIO(data))
                img.load()
                img.convert("RGBA").save(dest, "PNG")
            b.local_path = dest
        except Exception as e:  # noqa: BLE001 - any failure just leaves the image unresolved
            warnings.append(f"Could not fetch image {b.id} ({b.src}): {type(e).__name__}")
    return warnings
