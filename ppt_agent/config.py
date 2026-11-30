"""Configuration: environment (.env), settings.toml, course profiles and themes.

Secrets and model names come only from the environment. Nothing here is ever logged
except through `Settings.describe()`, which masks the key.
"""
from __future__ import annotations

import json
import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
PROMPTS_DIR = ROOT / "prompts"
RENDERER_DIR = ROOT / "renderer"
RUNS_DIR = ROOT / "runs"


class ConfigError(RuntimeError):
    pass


def _env_bool(name: str, default: bool) -> bool:
    v = os.getenv(name)
    if v is None or v == "":
        return default
    return v.strip().lower() in ("1", "true", "yes", "on")


@dataclass
class Settings:
    api_key: str | None
    model: str | None
    image_model: str | None
    vision_model: str | None
    reasoning_effort: str | None
    raw: dict = field(default_factory=dict)

    # convenience accessors -------------------------------------------------
    def gen(self, key, default=None):
        return self.raw.get("generation", {}).get(key, default)

    def img(self, key, default=None):
        return self.raw.get("images", {}).get(key, default)

    def qa(self, key, default=None):
        return self.raw.get("qa", {}).get(key, default)

    def iqa(self, key, default=None):
        return self.raw.get("image_qa", {}).get(key, default)

    @property
    def images_enabled(self) -> bool:
        return bool(self.img("enabled", True)) and not _env_bool("PPT_AGENT_DISABLE_IMAGES", False) \
            and bool(self.image_model)

    @property
    def max_images(self) -> int:
        return int(os.getenv("PPT_AGENT_MAX_IMAGES") or self.img("max_images", 8))

    def require_llm(self) -> None:
        missing = [n for n, v in (("OPENAI_API_KEY", self.api_key), ("OPENAI_MODEL", self.model)) if not v]
        if missing:
            raise ConfigError(
                f"Missing {', '.join(missing)}. Copy .env.example to .env in {ROOT} and fill it in.")

    def describe(self) -> dict:
        key = self.api_key or ""
        return {
            "api_key": (key[:3] + "…" + key[-4:]) if len(key) > 10 else ("set" if key else "missing"),
            "model": self.model, "image_model": self.image_model, "vision_model": self.vision_model,
            "reasoning_effort": self.reasoning_effort, "images_enabled": self.images_enabled,
            "max_images": self.max_images,
        }


def load_settings(env_file: str | os.PathLike | None = None) -> Settings:
    load_dotenv(env_file or ROOT / ".env", override=False)
    with open(CONFIG_DIR / "settings.toml", "rb") as fh:
        raw = tomllib.load(fh)
    model = os.getenv("OPENAI_MODEL") or None
    return Settings(
        api_key=os.getenv("OPENAI_API_KEY") or None,
        model=model,
        image_model=os.getenv("OPENAI_IMAGE_MODEL") or None,
        vision_model=os.getenv("OPENAI_VISION_MODEL") or model,
        reasoning_effort=os.getenv("OPENAI_REASONING_EFFORT") or None,
        raw=raw,
    )


@dataclass
class Profile:
    id: str
    name: str
    theme: str
    course_label: str
    audience: str
    environment: str
    code_languages: list[str]
    technical_rules: list[str]
    image_style: str
    style_guide_text: str
    section_label_from: str = "section"
    characters: list = field(default_factory=list)
    image_subjects: str = ""
    course_context: str = ""
    example_launch: str = ""
    hands_on_tokens: dict = field(default_factory=dict)   # {"environment": {token: meaning}, "runtime": {...}}

    def prompt_block(self) -> str:
        rules = "\n".join(f"- {r}" for r in self.technical_rules)
        out = (f"COURSE PROFILE: {self.name}\nAUDIENCE: {self.audience}\nENVIRONMENT: {self.environment}\n"
               f"TECHNICAL RULES:\n{rules}")
        if self.example_launch:
            out += ("\nEXAMPLE ROBOT LAUNCH (course profile; the ONLY example launch command you may show, labeled "
                    f"'Example'; a name or command given in the reading always wins): {self.example_launch}")
        if self.hands_on_tokens:
            env, run = self.hands_on_tokens.get("environment", {}), self.hands_on_tokens.get("runtime", {})
            out += ("\nHANDS-ON TOKENS (the ONLY values allowed in `needs` and `provides`). Environment tokens are always "
                    "true at the start of a hands-on: " + "; ".join(f"{k} ({v})" for k, v in env.items())
                    + ". Runtime tokens are false at the start and true only after an earlier step provides them: "
                    + "; ".join(f"{k} ({v})" for k, v in run.items()) + ".")
        return out


def list_profiles() -> list[str]:
    return sorted(p.stem for p in (CONFIG_DIR / "profiles").glob("*.toml"))


def load_profile(profile_id: str) -> Profile:
    path = CONFIG_DIR / "profiles" / f"{profile_id}.toml"
    if not path.exists():
        raise ConfigError(f"Unknown profile '{profile_id}'. Available: {', '.join(list_profiles())}")
    with open(path, "rb") as fh:
        d = tomllib.load(fh)
    guide = ""
    if d.get("style_guide"):
        gp = ROOT / d["style_guide"]
        if gp.exists():
            guide = gp.read_text(encoding="utf-8")
    return Profile(
        id=d["id"], name=d["name"], theme=d.get("theme", "nxtwave"), course_label=d.get("course_label", d["name"]),
        audience=d["audience"].strip(), environment=d["environment"].strip(),
        code_languages=d.get("code_languages", []), technical_rules=d.get("technical_rules", []),
        image_style=" ".join(d.get("image_style", "").split()), style_guide_text=guide,
        section_label_from=d.get("section_label_from", "section"),
        characters=[{**c, "description": " ".join(c["description"].split())}
                    for c in (d.get("characters") or load_image_styles().get("characters", []))],
        image_subjects=" ".join(d.get("image_subjects", {}).get("notes", "").split()),
        example_launch=" ".join(str(d.get("example_launch", "")).split()),
        hands_on_tokens={k: dict(v) for k, v in (d.get("hands_on_tokens") or {}).items()},
        course_context=(ROOT / d["syllabus"]).read_text(encoding="utf-8") if d.get("syllabus") and (ROOT / d["syllabus"]).exists() else "",
    )


def list_themes() -> list[str]:
    return sorted(p.name for p in (CONFIG_DIR / "themes").iterdir() if (p / "theme.json").exists())


def load_theme(theme_id: str) -> dict:
    tdir = CONFIG_DIR / "themes" / theme_id
    path = tdir / "theme.json"
    if not path.exists():
        raise ConfigError(f"Unknown theme '{theme_id}'. Available: {', '.join(list_themes())}")
    theme = json.loads(path.read_text(encoding="utf-8"))
    # resolve asset paths to absolute so the Node renderer can load them from anywhere
    for k, v in list(theme.get("assets", {}).items()):
        if v:
            theme["assets"][k] = str((tdir / v).resolve())
    theme["id"] = theme_id
    return theme


def load_image_styles() -> dict:
    with open(CONFIG_DIR / "image_styles.toml", "rb") as fh:
        return tomllib.load(fh)


def load_prompt(name: str) -> str:
    return (PROMPTS_DIR / f"{name}.md").read_text(encoding="utf-8")
