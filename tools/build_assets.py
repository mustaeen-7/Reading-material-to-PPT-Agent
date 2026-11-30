"""One-off asset builder: bottom gradient strip + font metrics for the JS text fitter.

Font metrics are advance widths (per 1000 units of font size) measured with Pillow
from the real TTF files, so the renderer can wrap/fit text before PowerPoint sees it.
"""
import json, sys, glob, os
from PIL import Image, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def gradient_strip(path, w=2048, h=30, c1=(0x3E, 0xC6, 0xF5), c2=(0x00, 0x6D, 0xAF)):
    img = Image.new("RGB", (w, h))
    for x in range(w):
        t = x / (w - 1)
        col = tuple(int(a + (b - a) * t) for a, b in zip(c1, c2))
        for y in range(h):
            img.putpixel((x, y), col)
    img.save(path)

CHARS = [chr(c) for c in range(32, 127)] + list(
    "→←↑↓↔⇒≈≤≥≠×÷±µΩ°–—•·…‘’“”✓✗✔✘▶►▲▼■□●○◆★☆€£©®™½¼¾²³¹αβγδθλπσω√∞∑∆ńéèêáàâíóúüöäçñ‾╱╲▔─│┤├┬┴┼═║█░")

def measure(ttf):
    f = ImageFont.truetype(ttf, 1000)
    return {c: round(f.getlength(c), 1) for c in CHARS}

def find_montserrat():
    found = {}
    pats = [os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\FontCache\4\CloudFonts\Montserrat\*.ttf"),
            r"C:\Windows\Fonts\Montserrat*.ttf",
            os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Windows\Fonts\Montserrat*.ttf")]
    for p in pats:
        for f in glob.glob(p):
            try:
                fam, style = ImageFont.truetype(f, 10).getname()
            except OSError:
                continue
            if fam == "Montserrat":
                found[style] = f
    return found

def build_icons(out_dir, bold_ttf):
    """White line icons on transparent backgrounds (placed over theme-coloured circles)."""
    from PIL import ImageDraw
    os.makedirs(out_dir, exist_ok=True)
    S, W = 512, (255, 255, 255, 255)

    def canvas():
        im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        return im, ImageDraw.Draw(im)

    def glyph(name, ch, size=330, dy=0):
        im, d = canvas()
        f = ImageFont.truetype(bold_ttf, size)
        l, t, r, b = d.textbbox((0, 0), ch, font=f)
        d.text(((S - (r - l)) / 2 - l, (S - (b - t)) / 2 - t + dy), ch, font=f, fill=W)
        im.save(os.path.join(out_dir, f"{name}.png"))

    # idea: lightbulb
    im, d = canvas()
    d.ellipse((136, 70, 376, 310), outline=W, width=34)
    d.rectangle((196, 290, 316, 330), fill=(0, 0, 0, 0))
    d.line((206, 300, 206, 360), fill=W, width=30)
    d.line((306, 300, 306, 360), fill=W, width=30)
    d.rounded_rectangle((190, 360, 322, 396), radius=14, fill=W)
    d.rounded_rectangle((206, 410, 306, 444), radius=14, fill=W)
    d.line((60, 190, 100, 190), fill=W, width=26); d.line((412, 190, 452, 190), fill=W, width=26)
    d.line((256, 0, 256, 40), fill=W, width=26)
    d.line((96, 60, 124, 88), fill=W, width=24); d.line((416, 60, 388, 88), fill=W, width=24)
    im.save(os.path.join(out_dir, "idea.png"))
    # action: lightning bolt
    im, d = canvas()
    d.polygon([(290, 40), (130, 290), (240, 290), (210, 472), (382, 210), (270, 210)], fill=W)
    im.save(os.path.join(out_dir, "action.png"))
    # next: arrow
    im, d = canvas()
    d.rounded_rectangle((90, 222, 330, 290), radius=20, fill=W)
    d.polygon([(300, 130), (440, 256), (300, 382)], fill=W)
    im.save(os.path.join(out_dir, "next.png"))
    # check: tick
    im, d = canvas()
    d.line((110, 270, 215, 375), fill=W, width=62); d.line((195, 375, 410, 150), fill=W, width=62)
    d.ellipse((84, 240, 140, 300), fill=W); d.ellipse((380, 120, 440, 180), fill=W)
    im.save(os.path.join(out_dir, "check.png"))
    # cross
    im, d = canvas()
    d.line((140, 140, 372, 372), fill=W, width=64); d.line((372, 140, 140, 372), fill=W, width=64)
    im.save(os.path.join(out_dir, "cross.png"))
    glyph("question", "?", 360, 6)
    glyph("warning", "!", 360, 6)
    glyph("info", "i", 340, 6)


def main():
    assets = os.path.join(ROOT, "config", "themes", "nxtwave", "assets")
    gradient_strip(os.path.join(assets, "bottom_strip.png"))
    m = find_montserrat()
    if "Bold" in m:
        build_icons(os.path.join(assets, "icons"), m["Bold"])
    need = {"Montserrat": "Regular", "Montserrat|bold": "Bold", "Montserrat SemiBold": "SemiBold"}
    metrics = {}
    for key, style in need.items():
        if style not in m:
            sys.exit(f"Montserrat {style} TTF not found; open any deck using Montserrat in PowerPoint once so Office caches it.")
        metrics[key] = measure(m[style])
    for name, ttf in {"Consolas": r"C:\Windows\Fonts\consola.ttf", "Consolas|bold": r"C:\Windows\Fonts\consolab.ttf",
                      "Calibri": r"C:\Windows\Fonts\calibri.ttf", "Calibri|bold": r"C:\Windows\Fonts\calibrib.ttf"}.items():
        if os.path.exists(ttf):
            metrics[name] = measure(ttf)
    out = os.path.join(ROOT, "renderer", "fonts", "metrics.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(metrics, fh, ensure_ascii=False)
    print("wrote", out, "fonts:", list(metrics))

if __name__ == "__main__":
    main()
