"""Play decks in PowerPoint Slide Show (windowed, from a private temp copy) and verify the click-by-click builds:
for every slide with timeline effects, the number of clicks, that each click stays on the slide, and that the click
after the last build advances to the next slide. Never touches presentations the user has open.

Usage: python tools/check_slideshow_builds.py OUT.json DECK.pptx [DECK.pptx ...]
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import time
import uuid
from pathlib import Path


def check(app, deck: Path) -> dict:
    tmp = Path(tempfile.gettempdir()) / "ppt_agent_render" / f"show_{uuid.uuid4().hex[:8]}.pptx"
    tmp.parent.mkdir(exist_ok=True)
    shutil.copy2(deck, tmp)
    pres = app.Presentations.Open(str(tmp), True, False, False)
    out = {"deck": deck.name, "slides": []}
    try:
        animated = []
        for i in range(1, pres.Slides.Count + 1):
            seq = pres.Slides(i).TimeLine.MainSequence
            if seq.Count:
                on_click = sum(1 for k in range(1, seq.Count + 1) if seq(k).Timing.TriggerType == 1)  # msoAnimTriggerOnPageClick
                names = [seq(k).Shape.Name for k in range(1, seq.Count + 1)]
                animated.append((i, seq.Count, on_click, names))
        ss = pres.SlideShowSettings
        ss.ShowType = 2            # ppShowTypeWindow: browsed in a window, not full screen
        ss.StartingSlide, ss.EndingSlide = 1, pres.Slides.Count
        win = ss.Run()
        time.sleep(1.0)
        view = win.View
        for i, n_eff, n_click_eff, names in animated:
            view.GotoSlide(i, True)          # ResetSlide: start the slide's builds from the beginning
            time.sleep(1.0)
            clicks = view.GetClickCount()
            stayed = True
            trace = [(view.Slide.SlideIndex, view.GetClickIndex())]
            for k in range(1, clicks + 1):
                view.Next()
                time.sleep(0.6)               # let each build finish before reading the state
                trace.append((view.Slide.SlideIndex, view.GetClickIndex()))
                if view.Slide.SlideIndex != i or view.GetClickIndex() != k:
                    stayed = False
            view.Next()
            time.sleep(0.6)
            advanced = view.State == 5 or view.Slide.SlideIndex == i + 1    # 5 = ppSlideShowDone (end of show)
            steps = sorted({n.split(":")[1] if n.count(":") >= 2 else n for n in names})
            out["slides"].append({"slide": i, "effects": n_eff, "click_triggered_effects": n_click_eff, "clicks": clicks,
                                  "each_click_stays_on_slide": stayed, "advances_after_last_click": advanced,
                                  "animated_groups": steps, "trace_slide_click": trace,
                                  "ok": clicks > 0 and stayed and advanced})
        try:
            view.Exit()
        except Exception:  # noqa: BLE001 - the show may already have ended after the last slide
            pass
    finally:
        try:
            pres.Close()
        except Exception:  # noqa: BLE001 - already closed together with the show
            pass
        try:
            tmp.unlink()
        except OSError:
            pass
    return out


def main() -> int:
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    app = win32com.client.Dispatch("PowerPoint.Application")
    pre = app.Presentations.Count
    res = []
    try:
        for d in sys.argv[2:]:
            res.append(check(app, Path(d).resolve()))
            r = res[-1]
            print(f"{r['deck']}: {len(r['slides'])} animated slide(s) -> " +
                  ", ".join(f"slide {s['slide']}: {s['clicks']} clicks {'OK' if s['ok'] else 'FAIL'}" for s in r["slides"]))
    finally:
        if pre == 0 and app.Presentations.Count == 0:
            app.Quit()
        pythoncom.CoUninitialize()
    Path(sys.argv[1]).write_text(json.dumps(res, indent=1), encoding="utf-8")
    return 0 if all(s["ok"] for r in res for s in r["slides"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
