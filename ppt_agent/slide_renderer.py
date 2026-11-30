"""Render slides to PNG and measure real text bounds using PowerPoint (Windows COM).

PowerPoint is the ground truth for how the deck looks: it lays text out with the real fonts,
so measured text bounds give exact overflow detection. If PowerPoint is not available, the
pipeline still runs but marks the presentation as not render-verified.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

PT_PER_IN = 72.0


class SlideRenderUnavailable(RuntimeError):
    pass


def powerpoint_available() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import win32com.client  # noqa: F401
    except ImportError:
        return False
    return True


LOCK_FILE = Path(os.environ.get("TEMP", ".")) / "ppt_agent_powerpoint_render.lock"


class _RenderLock:
    """Cross-process lock: all runs share one PowerPoint COM server, and two renders at once fail with
    'Object does not exist'. A lock older than `stale_s` (a crashed holder) is taken over."""

    def __init__(self, path: Path = LOCK_FILE, wait_s: float = 1800, stale_s: float = 1200):
        self.path, self.wait_s, self.stale_s, self.fd = path, wait_s, stale_s, None

    def __enter__(self):
        import time
        start = time.time()
        while True:
            try:
                self.fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(self.fd, str(os.getpid()).encode())
                return self
            except FileExistsError:
                try:
                    if time.time() - self.path.stat().st_mtime > self.stale_s:
                        self.path.unlink(missing_ok=True)
                        continue
                except FileNotFoundError:
                    continue
                if time.time() - start > self.wait_s:
                    raise RuntimeError(f"timed out waiting for the PowerPoint render lock {self.path}")
                time.sleep(2)

    def __exit__(self, *exc):
        if self.fd is not None:
            os.close(self.fd)
        self.path.unlink(missing_ok=True)
        return False


def render_and_measure(pptx_path: str | Path, out_dir: str | Path, width: int = 1600, attempts: int = 3) -> dict:
    """Retrying wrapper: PowerPoint may still be shutting down from a previous automation call. Renders are serialised
    across processes, because parallel unit runs share one PowerPoint instance."""
    import time

    last = None
    with _RenderLock():
        for k in range(attempts):
            try:
                return _render_and_measure(pptx_path, out_dir, width)
            except SlideRenderUnavailable:
                raise
            except Exception as e:  # noqa: BLE001 - pywintypes.com_error and friends
                last = e
                time.sleep(2 + 2 * k)
    raise RuntimeError(f"PowerPoint rendering failed after {attempts} attempts: {last}")


def _render_and_measure(pptx_path: str | Path, out_dir: str | Path, width: int = 1600) -> dict:
    """Export every slide to out_dir/slide_NN.png and measure every shape.

    Returns {"slides": [{"number", "image", "shapes": [...]}], "slide_w_in", "slide_h_in"}.
    Shape geometry is in inches; text bounds are PowerPoint's laid-out text rectangle.
    """
    if not powerpoint_available():
        raise SlideRenderUnavailable("PowerPoint COM automation is only available on Windows with Office installed")
    import pythoncom
    import win32com.client

    import shutil
    import tempfile
    import uuid

    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("slide_*.png"):
        old.unlink()
    # Render from a private local copy: never the deck a user may have open, never a OneDrive-synced path.
    tmp_dir = Path(tempfile.gettempdir()) / "ppt_agent_render"
    tmp_dir.mkdir(exist_ok=True)
    work = tmp_dir / f"render_{uuid.uuid4().hex[:10]}.pptx"
    shutil.copy2(Path(pptx_path).resolve(), work)
    pptx_path = str(work)

    pythoncom.CoInitialize()
    app = win32com.client.Dispatch("PowerPoint.Application")
    _close_stale(app, tmp_dir)
    preexisting = app.Presentations.Count
    pres = None
    try:
        pres = app.Presentations.Open(pptx_path, True, False, False)  # ReadOnly, Untitled, WithWindow
        sw = pres.PageSetup.SlideWidth
        sh = pres.PageSetup.SlideHeight
        height = int(round(width * sh / sw))
        slides = []
        for i in range(1, pres.Slides.Count + 1):
            slide = pres.Slides(i)
            img = out_dir / f"slide_{i:02d}.png"
            slide.Export(str(img), "PNG", width, height)
            shapes = []
            for j in range(1, slide.Shapes.Count + 1):
                shapes.append(_measure_shape(slide.Shapes(j)))
            notes = ""
            try:
                if slide.HasNotesPage:
                    for k in range(1, slide.NotesPage.Shapes.Count + 1):
                        s = slide.NotesPage.Shapes(k)
                        if s.PlaceholderFormat.Type == 2 and s.HasTextFrame:  # ppPlaceholderBody
                            notes = s.TextFrame.TextRange.Text
            except Exception:  # noqa: BLE001
                pass
            slides.append({"number": i, "image": str(img), "shapes": shapes, "notes_chars": len(notes)})
        fonts = authored_fonts(pptx_path)
        for sl in slides:
            for shp in sl["shapes"]:
                f = fonts.get((sl["number"], shp["name"]))
                if f and shp.get("has_text"):
                    shp["fonts"], shp["sizes"] = f
        return {"slides": slides, "slide_w_in": sw / PT_PER_IN, "slide_h_in": sh / PT_PER_IN}
    finally:
        if pres is not None:
            try:
                pres.Close()
            except Exception:  # noqa: BLE001
                pass
        try:
            if preexisting == 0 and app.Presentations.Count == 0:
                app.Quit()
        except Exception:  # noqa: BLE001
            pass
        pythoncom.CoUninitialize()
        try:
            work.unlink()
        except OSError:
            pass


def _close_stale(app, tmp_dir: Path) -> None:
    """Close windowless presentations left by a crashed automation run (only our private render copies)."""
    marker = str(tmp_dir).replace("\\", "/").lower()
    try:
        for i in range(app.Presentations.Count, 0, -1):
            p = app.Presentations(i)
            name = p.FullName.replace("\\", "/").lower()
            if p.Windows.Count == 0 and marker in name:
                p.Close()
    except Exception:  # noqa: BLE001
        pass


def authored_fonts(pptx_path) -> dict:
    """{(slide_no, shape_name): (sorted fonts, sorted sizes)} for runs with visible text, from the PPTX XML."""
    from pptx import Presentation

    out = {}
    for i, slide in enumerate(Presentation(str(pptx_path)).slides, 1):
        for shp in slide.shapes:
            frames = []
            if shp.has_text_frame:
                frames.append(shp.text_frame)
            if getattr(shp, "has_table", False) and shp.has_table:
                frames += [c.text_frame for row in shp.table.rows for c in row.cells]
            fonts, sizes = set(), set()
            for tf in frames:
                for para in tf.paragraphs:
                    for run in para.runs:
                        if run.text.strip():
                            if run.font.name:
                                fonts.add(run.font.name)
                            if run.font.size is not None:
                                sizes.add(round(run.font.size.pt, 1))
            out[(i, shp.name)] = (sorted(fonts), sorted(sizes))
    return out


def _measure_shape(shp) -> dict:
    d = {
        "name": shp.Name,
        "x": shp.Left / PT_PER_IN, "y": shp.Top / PT_PER_IN,
        "w": shp.Width / PT_PER_IN, "h": shp.Height / PT_PER_IN,
        "type": int(shp.Type), "has_text": False, "is_table": False,
    }
    try:
        if shp.HasTable:
            d["is_table"] = True
            return d
    except Exception:  # noqa: BLE001
        pass
    try:
        if shp.HasTextFrame and shp.TextFrame2.HasText:
            tf = shp.TextFrame2
            tr = tf.TextRange
            d["has_text"] = True
            d["text"] = tr.Text[:200]
            d["bound"] = {"x": tr.BoundLeft / PT_PER_IN, "y": tr.BoundTop / PT_PER_IN,
                          "w": tr.BoundWidth / PT_PER_IN, "h": tr.BoundHeight / PT_PER_IN}
            d["lines"] = tr.Lines.Count          # TextRange2.Lines is a property under late binding
            d["word_wrap"] = bool(tf.WordWrap)
            d["margins"] = [tf.MarginLeft / PT_PER_IN, tf.MarginTop / PT_PER_IN,
                            tf.MarginRight / PT_PER_IN, tf.MarginBottom / PT_PER_IN]
            # fonts/sizes are read from the PPTX XML afterwards (authored_fonts): per-run COM calls are very slow
    except Exception as e:  # noqa: BLE001
        d["measure_error"] = f"{type(e).__name__}"
    return d
