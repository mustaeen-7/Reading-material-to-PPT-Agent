"""Bridge to the Node/PptxGenJS renderer (renderer/render.js)."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from ppt_agent.config import RENDERER_DIR


class RenderError(RuntimeError):
    pass


def node_available() -> bool:
    return shutil.which("node") is not None and (RENDERER_DIR / "node_modules" / "pptxgenjs").exists()


def render_pptx(spec: dict, out_pptx: str | Path, timeout: int = 300) -> dict:
    """Write the spec next to the output, run the renderer, return the manifest."""
    out_pptx = Path(out_pptx).resolve()
    out_pptx.parent.mkdir(parents=True, exist_ok=True)
    spec_path = out_pptx.with_suffix(".spec.json")
    manifest_path = out_pptx.with_suffix(".manifest.json")
    spec_path.write_text(json.dumps(spec, indent=1, ensure_ascii=False), encoding="utf-8")
    node = shutil.which("node")
    if not node:
        raise RenderError("Node.js is not installed or not on PATH")
    proc = subprocess.run([node, str(RENDERER_DIR / "render.js"), str(spec_path), str(out_pptx), str(manifest_path)],
                          cwd=str(RENDERER_DIR), capture_output=True, text=True, encoding="utf-8", timeout=timeout)
    if proc.returncode != 0:
        raise RenderError(f"renderer failed ({proc.returncode}): {proc.stderr.strip()[-2000:]}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if proc.stderr.strip():
        manifest["stderr"] = proc.stderr.strip()[-4000:]
    return manifest
