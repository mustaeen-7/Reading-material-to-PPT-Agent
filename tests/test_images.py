from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from ppt_agent.config import load_profile, load_settings
from ppt_agent.image_director import ImageBrief, build_prompt, enforce_rules
from ppt_agent.image_qa import deterministic_checks, judge
from ppt_agent.llm import FakeLLM
from ppt_agent.visual_generator import _produce

SETTINGS = load_settings()
PROFILE = load_profile("applied_iot")


def subject(path, box, size=(1536, 1024), blur=0):
    im = Image.new("RGB", size, (255, 255, 255))
    d = ImageDraw.Draw(im)
    d.ellipse(box, fill=(40, 90, 200))
    for k in range(0, 40, 4):  # texture so sharpness is realistic
        d.line((box[0] + k * 5, box[1] + 40, box[2] - k * 5, box[3] - 40), fill=(250, 170, 40), width=3)
    if blur:
        im = im.filter(ImageFilter.GaussianBlur(blur))
    im.save(path)
    return str(path)


def test_centered_subject_passes(tmp_path):
    r = deterministic_checks(subject(tmp_path / "a.png", (400, 200, 1100, 820)), "1536x1024", SETTINGS)
    assert r["passed"], r


def test_subject_cut_at_top_is_detected(tmp_path):
    r = deterministic_checks(subject(tmp_path / "b.png", (400, -150, 1100, 700)), "1536x1024", SETTINGS)
    assert not r["passed"] and r["touching"] == ["top"]
    verdict, problems, corr = judge(r, None, SETTINGS)
    assert verdict == "regenerate" and "zoom out" in corr


def test_wrong_aspect_and_blur_detected(tmp_path):
    r = deterministic_checks(subject(tmp_path / "c.png", (300, 300, 700, 700), size=(1024, 1024)), "1536x1024", SETTINGS)
    assert any("aspect" in p for p in r["problems"])
    r = deterministic_checks(subject(tmp_path / "d.png", (400, 200, 1100, 820), blur=12), "1536x1024", SETTINGS)
    assert any("blurry" in p for p in r["problems"])


def brief(**kw):
    base = dict(slide=2, decision="illustration", category="character", rationale="r", priority=5,
                main_subject="Maya pressing a button", scene="Maya presses a push button and an LED lights",
                technical_details=["LED lit only while pressed"], must_be_fully_visible=["Maya's ponytail", "both hands"],
                character_id="maya", framing="full_body", camera="eye level")
    base.update(kw)
    return ImageBrief(**base)


def test_prompts_differ_by_category_and_carry_safe_margins():
    pc = build_prompt(brief(), PROFILE)
    ph = build_prompt(brief(category="hardware", character_id=None, main_subject="ESP32-S3 on a breadboard"), PROFILE)
    assert "Maya" in pc and "lavender" in pc and "FULL BODY" in pc and "CHARACTER STYLE" in pc
    assert "photorealistic" in pc.lower() and "STYLE REFERENCES" in pc
    assert "header pins" in ph.lower() or "pin header" in ph.lower()
    assert "FULL BODY" not in ph and "MEDIUM SHOT" not in ph
    for p in (pc, ph):
        assert "SAFE MARGINS" in p and "no text" in p.lower()
    assert "CORRECTION" in build_prompt(brief(), PROFILE, correction="zoom out")


def test_director_guard_rails():
    cands = [{"slide": 2, "layout": "scenario", "source_image_available": False},
             {"slide": 4, "layout": "explanation", "source_image_available": False},
             {"slide": 9, "layout": "activity", "source_image_available": True},
             {"slide": 5, "layout": "concept", "source_image_available": False},
             {"slide": 6, "layout": "explanation", "source_image_available": True}]
    out = enforce_rules([
        brief(slide=2, priority=5),
        brief(slide=4, category="workflow_diagram", decision="illustration"),     # diagrams never generated
        brief(slide=9, category="hardware", priority=4, character_id=None),       # source image wins on activity
        brief(slide=6, category="hardware", priority=3, character_id=None),       # ...and for any hardware slide
        brief(slide=5, category="concept", priority=1, character_id="nobody"),   # over budget
        brief(slide=99),                                                           # not a candidate
    ], cands, PROFILE, budget=1)
    d = {b.slide: b for b in out}
    assert set(d) == {2, 4, 5, 6, 9}
    assert d[6].decision == "source_image"
    assert d[2].decision == "illustration"
    assert d[4].decision == "native_diagram"
    assert d[9].decision == "source_image"
    assert d[5].decision == "none" and d[5].character_id is None


def test_regenerates_once_after_crop_then_passes(tmp_path):
    calls = []

    def factory(prompt, meta):
        calls.append(meta)
        im = Image.new("RGB", (1536, 1024), (255, 255, 255))
        d = ImageDraw.Draw(im)
        box = (400, -150, 1100, 700) if meta["attempt"] == 1 else (400, 200, 1100, 820)
        d.ellipse(box, fill=(40, 90, 200))
        for k in range(0, 40, 4):
            d.line((box[0] + k * 5, box[1] + 40, box[2] - k * 5, box[3] - 40), fill=(250, 170, 40), width=3)
        return im

    llm = FakeLLM(image_factory=factory)
    out = _produce(brief(), PROFILE, SETTINGS, llm, tmp_path, style_ref=None)
    assert [a["verdict"] for a in out["attempts"]] == ["regenerate", "pass"]
    assert calls[1]["is_regeneration"] and "top" in calls[1]["reason"]
    assert "CORRECTION" in llm.image_prompts[1] and "CORRECTION" not in llm.image_prompts[0]


def test_regeneration_is_capped(tmp_path):
    def always_cropped(prompt, meta):
        im = Image.new("RGB", (1536, 1024), (255, 255, 255))
        ImageDraw.Draw(im).ellipse((400, -150, 1100, 700), fill=(40, 90, 200))
        return im

    llm = FakeLLM(image_factory=always_cropped)
    out = _produce(brief(), PROFILE, SETTINGS, llm, tmp_path, style_ref=None)
    assert len(out["attempts"]) == 1 + SETTINGS.img("max_regenerations", 1)


def test_medium_shot_allows_only_bottom_edge(tmp_path):
    from ppt_agent.image_director import allowed_edges
    b = brief(framing="medium_shot")
    assert allowed_edges(b) == ["bottom"] and "MEDIUM SHOT" in build_prompt(b, PROFILE)
    img = subject(tmp_path / "m.png", (400, 200, 1100, 1200))       # cut at the bottom only
    assert deterministic_checks(img, "1536x1024", SETTINGS, allowed_edges(b))["passed"]
    assert not deterministic_checks(img, "1536x1024", SETTINGS, allowed_edges(brief()))["passed"]


def test_reference_images_per_category_and_character():
    from ppt_agent.image_director import reference_images
    girl = reference_images(brief(), PROFILE)
    boy = reference_images(brief(character_id="arjun"), PROFILE)
    robot = reference_images(brief(category="robotics", character_id=None), PROFILE)
    assert girl and girl[0].endswith("character_girl.png")
    assert boy and boy[0].endswith("character_boy.png")
    assert robot and robot[0].endswith("robotics.png")
    hw = build_prompt(brief(category="hardware", character_id=None, main_subject="a board"), PROFILE)
    assert "CHARACTER STYLE" not in hw and "STYLE REFERENCES" in hw


def test_references_are_passed_to_generation(tmp_path):
    def ok(prompt, meta):
        im = Image.new("RGB", (1536, 1024), (255, 255, 255))
        d = ImageDraw.Draw(im)
        d.ellipse((400, 200, 1100, 820), fill=(40, 90, 200))
        for k in range(0, 40, 4):
            d.line((400 + k * 5, 240, 1100 - k * 5, 780), fill=(250, 170, 40), width=3)
        return im
    llm = FakeLLM(image_factory=ok)
    _produce(brief(character_id="arjun"), PROFILE, SETTINGS, llm, tmp_path, style_ref=None)
    assert llm.image_references[0] and llm.image_references[0][0].endswith("character_boy.png")


def test_photorealistic_person_is_a_style_failure():
    from ppt_agent.image_qa import VisionImageCheck
    det = {"problems": [], "touching": []}
    base = dict(matches_subject=True, fully_visible=True, cropped_elements=[], text_seen="", technical_issues=[],
                style_consistent=None, style_match=5, photorealistic_human=False, character_matches_reference=True,
                technical_objects_convincing=True, childish_or_lowres=False, quality_score=5, verdict="pass", correction="",
                unrequested_objects=[])
    assert judge(det, VisionImageCheck(**base), SETTINGS)[0] == "pass"
    v, problems, corr = judge(det, VisionImageCheck(**{**base, "photorealistic_human": True}), SETTINGS)
    assert v == "regenerate" and any("STYLE FAILURE" in p for p in problems) and "stylized" in corr
    assert judge(det, VisionImageCheck(**{**base, "style_match": 2}), SETTINGS)[0] == "regenerate"
    assert judge(det, VisionImageCheck(**{**base, "text_seen": "letters on the laptop screen"}), SETTINGS)[0] == "regenerate"
    v, problems, corr = judge(det, VisionImageCheck(**{**base, "unrequested_objects": ["robot arm"]}), SETTINGS)
    assert v == "regenerate" and "robot arm" in corr
