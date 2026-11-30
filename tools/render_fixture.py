"""Render tests/fixtures/sample_slides.json (every layout) for visual inspection of the renderer.

usage: python tools/render_fixture.py [out_dir]
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PIL import Image  # noqa: E402

from ppt_agent.config import load_theme  # noqa: E402
from ppt_agent.contact_sheet import build_contact_sheet  # noqa: E402
from ppt_agent.input_parser import fetch_remote_images, parse_document  # noqa: E402
from ppt_agent.ppt_renderer import render_pptx  # noqa: E402
from ppt_agent.slide_renderer import render_and_measure  # noqa: E402


def main(out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    doc = parse_document(str(ROOT / "benchmarks/applied_iot/input_reading_material.docx"))
    print(fetch_remote_images(doc, str(out_dir / "source_images")))
    codes = {b.id: b for b in doc.by_type("code")}
    blink = next(b for b in codes.values() if "delay(250)" in b.text)
    setup = next(b for b in codes.values() if b.text.startswith("void setup() {\n  pinMode(4, OUTPUT);"))
    circuit = next(b for b in doc.by_type("image") if "GPIO 7" in (b.alt or ""))
    ill = out_dir / "placeholder_illustration.png"
    Image.new("RGB", (1536, 1024), (225, 238, 252)).save(ill)

    def vis(p, alt):
        im = Image.open(p)
        return {"path": str(Path(p).resolve()), "dims": [im.width, im.height], "alt": alt}

    slides = json.loads((ROOT / "tests/fixtures/sample_slides.json").read_text(encoding="utf-8"))
    for i, s in enumerate(slides, 1):
        s["number"] = i
        s.setdefault("label", "")
        if s.get("code") == "CODE_BLINK":
            s["code"] = {"text": blink.text, "language": "cpp", "first_line": 1}
        elif s.get("code") == "CODE_SETUP":
            s["code"] = {"text": setup.text, "language": "cpp", "first_line": 1}
        if s.get("visual") == "ILLUSTRATION":
            s["visual"] = vis(ill, "placeholder")
        elif s.get("visual") == "CIRCUIT":
            s["visual"] = vis(circuit.local_path, circuit.alt) if circuit.local_path else None
        s["notes"] = f"Fixture slide {i}: {s['layout']}"
    spec = {"theme": load_theme("nxtwave"), "meta": {"title": "Renderer fixture"}, "slides": slides}
    pptx = out_dir / "fixture.pptx"
    manifest = render_pptx(spec, pptx)
    for s in manifest["slides"]:
        for w in s["warnings"]:
            print(f"slide {s['number']} {s['layout']}: {w['type']}: {w['message']}")
    meas = render_and_measure(pptx, out_dir / "png", width=1280)
    imgs = [s["image"] for s in meas["slides"]]
    labels = [f"{s['number']}. {s['layout']}" for s in manifest["slides"]]
    build_contact_sheet(imgs, out_dir / "contact_sheet.png", cols=4, thumb_w=440, labels=labels)
    (out_dir / "measure.json").write_text(json.dumps(meas, indent=1), encoding="utf-8")
    print("ok", pptx)


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "runs" / "_fixture")
