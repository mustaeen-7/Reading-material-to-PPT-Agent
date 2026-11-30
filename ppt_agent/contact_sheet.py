"""Contact sheet (grid of slide thumbnails with numbers and QA status badges)."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def _font(size: int, bold: bool = False):
    for name in (("segoeuib.ttf" if bold else "segoeui.ttf"), ("arialbd.ttf" if bold else "arial.ttf")):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def build_contact_sheet(images: list[str], out_path: str | Path, cols: int = 4, thumb_w: int = 480,
                        labels: list[str] | None = None, status: list[str] | None = None,
                        title: str | None = None) -> str:
    """status entries: 'pass' | 'warn' | 'fail' (badge colour)."""
    if not images:
        raise ValueError("no images")
    first = Image.open(images[0])
    thumb_h = int(thumb_w * first.height / first.width)
    pad, cap = 14, 30
    head = 56 if title else 0
    rows = (len(images) + cols - 1) // cols
    W = cols * (thumb_w + pad) + pad
    H = head + rows * (thumb_h + cap + pad) + pad
    sheet = Image.new("RGB", (W, H), (236, 240, 245))
    d = ImageDraw.Draw(sheet)
    if title:
        d.text((pad, 14), title, fill=(15, 23, 42), font=_font(26, True))
    colors = {"pass": (22, 163, 74), "warn": (245, 158, 11), "fail": (229, 72, 77)}
    for i, p in enumerate(images):
        r, c = divmod(i, cols)
        x = pad + c * (thumb_w + pad)
        y = head + pad + r * (thumb_h + cap + pad)
        im = Image.open(p).convert("RGB").resize((thumb_w, thumb_h), Image.LANCZOS)
        sheet.paste(im, (x, y + cap))
        d.rectangle((x - 1, y + cap - 1, x + thumb_w, y + cap + thumb_h), outline=(203, 213, 225))
        label = labels[i] if labels and i < len(labels) else f"{i + 1}"
        d.text((x + 2, y + 4), label[:60], fill=(30, 41, 59), font=_font(16, True))
        if status and i < len(status) and status[i] in colors:
            d.ellipse((x + thumb_w - 20, y + 6, x + thumb_w - 4, y + 22), fill=colors[status[i]])
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path)
    return str(out_path)
