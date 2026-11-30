from ppt_agent.config import load_settings, load_theme
from ppt_agent.quality_checker import check_deck, parse_name

THEME = load_theme("nxtwave")
SETTINGS = load_settings()


def shape(name, x, y, w, h, text=None, bound=None, wrap=True, fonts=("Montserrat",), sizes=(14,)):
    d = {"name": name, "x": x, "y": y, "w": w, "h": h, "type": 1, "has_text": text is not None, "is_table": False}
    if text is not None:
        d.update(text=text, bound=bound or {"x": x, "y": y, "w": w, "h": h * 0.8}, word_wrap=wrap,
                 fonts=list(fonts), sizes=list(sizes))
    return d


def frame_shapes(n):
    return [shape("frame:frame:slide-number", 0.3, 5.13, 0.8, 0.25, text=str(n)),
            shape("title:frame:title", 0.27, 0.64, 9.0, 0.6, text="Title", sizes=(25,))]


def deck(shapes_per_slide, layouts=None):
    n = len(shapes_per_slide)
    layouts = layouts or ["concept"] * n
    spec = {"slides": [{"number": i + 1, "layout": layouts[i], "title": f"T{i}", "content": {}, "plan_slide": None}
                       for i in range(n)]}
    manifest = {"slides": [{"number": i + 1, "elements": [], "warnings": []} for i in range(n)]}
    measure = {"slides": [{"number": i + 1, "image": "", "shapes": frame_shapes(i + 1) + s}
                          for i, s in enumerate(shapes_per_slide)]}
    return spec, manifest, measure


def run(shapes_per_slide, **kw):
    spec, manifest, measure = deck(shapes_per_slide, kw.get("layouts"))
    return check_deck(spec, manifest, measure, {}, None, THEME, SETTINGS)


def codes(r):
    return [i["code"] for i in r["issues"]]


def test_parse_name():
    assert parse_name("text:card1:body") == ("text", "card1", "body")
    assert parse_name("Picture 3")[0] == "unknown"


def test_clean_slide_passes():
    r = run([[shape("panel:a:card", 0.5, 1.5, 4, 2), shape("text:a:t", 0.7, 1.7, 3.6, 1.0, text="hello")]])
    assert r["passed"], r["issues"]


def test_text_overflow_detected():
    s = shape("text:a:t", 0.5, 1.5, 4, 1.0, text="long", bound={"x": 0.5, "y": 1.5, "w": 4, "h": 1.6})
    r = run([[s]])
    assert "text_overflow" in codes(r) and not r["passed"]


def test_overlap_between_groups_detected_but_not_within_group():
    a = shape("text:a:t", 0.5, 1.5, 4, 1, text="a", bound={"x": 0.5, "y": 1.5, "w": 4, "h": 1})
    b = shape("text:b:t", 3.5, 1.8, 4, 1, text="b", bound={"x": 3.5, "y": 1.8, "w": 4, "h": 1})
    assert "overlap" in codes(run([[a, b]]))
    b_same = shape("text:a:t2", 3.5, 1.8, 4, 1, text="b", bound={"x": 3.5, "y": 1.8, "w": 4, "h": 1})
    assert "overlap" not in codes(run([[a, b_same]]))


def test_header_and_footer_intrusion():
    r = run([[shape("panel:a:card", 0.5, 0.9, 4, 1)], [shape("panel:a:card", 0.5, 4.5, 4, 1)]])
    assert "header_intrusion" in codes(r) and "footer_intrusion" in codes(r)


def test_numbering_checked():
    spec, manifest, measure = deck([[]])
    measure["slides"][0]["shapes"][0]["text"] = "7"
    r = check_deck(spec, manifest, measure, {}, None, THEME, SETTINGS)
    assert "numbering" in codes(r)


def test_unexpected_font_and_small_font():
    s = shape("text:a:t", 0.5, 1.5, 4, 1, text="x", fonts=("Comic Sans MS",), sizes=(7,))
    c = codes(run([[s]]))
    assert "font" in c and "small_font" in c


def test_out_of_bounds():
    assert "out_of_bounds" in codes(run([[shape("panel:a:p", 8.0, 2.0, 2.5, 1)]]))


def test_not_render_verified_cannot_pass():
    spec, manifest, _ = deck([[]])
    r = check_deck(spec, manifest, None, {}, None, THEME, SETTINGS)
    assert r["errors"] == 0 and r["passed"] is False
