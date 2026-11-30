"""Before/after comparison sheet for a run whose previous version was archived.

usage: python tools/compare_visuals.py <run_dir> <archive_subdir> [slide numbers...]
Writes <run_dir>/07_qa/before_after.png: for each listed deck slide, old slide | new slide,
plus a row of the old illustration vs every new illustration attempt with its QA verdict.
"""
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def font(sz, bold=False):
    for n in (("segoeuib.ttf" if bold else "segoeui.ttf"), "arial.ttf"):
        try:
            return ImageFont.truetype(n, sz)
        except OSError:
            pass
    return ImageFont.load_default()


def tile(path, w, label, sub=None, colour=(30, 41, 59)):
    im = Image.open(path).convert("RGB")
    h = int(w * im.height / im.width)
    t = Image.new("RGB", (w, h + 56), (255, 255, 255))
    t.paste(im.resize((w, h), Image.LANCZOS), (0, 56))
    d = ImageDraw.Draw(t)
    d.text((6, 4), label, fill=colour, font=font(20, True))
    if sub:
        d.text((6, 30), sub[:110], fill=(90, 100, 115), font=font(15))
    return t


def main(run_dir, archive, slides):
    run = Path(run_dir)
    arch = run / "archive" / archive
    rows = []
    for n in slides:
        old, new = arch / "png" / f"slide_{n:02d}.png", run / "07_qa" / "png" / f"slide_{n:02d}.png"
        if old.exists() and new.exists():
            rows.append([tile(old, 760, f"BEFORE - slide {n}"), tile(new, 760, f"AFTER - slide {n}")])
    data = json.loads((run / "05_visuals" / "illustrations.json").read_text(encoding="utf-8"))
    old_img = arch / "illustration_s02.png"
    for slide, v in sorted(data["images"].items(), key=lambda kv: int(kv[0])):
        if "attempts" not in v:
            continue
        r = []
        if int(slide) == 2 and old_img.exists():
            r.append(tile(old_img, 500, "BEFORE: v1 generic prompt", "no image QA; ponytail cropped at top edge", (185, 28, 28)))
        for a in v["attempts"]:
            colour = (21, 128, 61) if a["verdict"] == "pass" else (180, 83, 9)
            r.append(tile(a["path"], 500, f"AFTER plan slide {slide} - attempt {a['attempt']}: {a['verdict'].upper()}",
                          "; ".join(a["problems"]) or f"edges {a['deterministic']['edges']}", colour))
        rows.append(r)
    W = max(sum(t.width for t in r) + 20 * (len(r) + 1) for r in rows)
    H = sum(max(t.height for t in r) + 20 for r in rows) + 20
    sheet = Image.new("RGB", (W, H), (236, 240, 245))
    y = 20
    for r in rows:
        x = 20
        for t in r:
            sheet.paste(t, (x, y))
            x += t.width + 20
        y += max(t.height for t in r) + 20
    out = run / "07_qa" / "before_after.png"
    sheet.save(out)
    print(out)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], [int(x) for x in sys.argv[3:]] or [4])
