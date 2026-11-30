"""OpenAI access: Responses API with structured outputs, Images API, disk cache, cost recording.

- `LLM.structured(...)` returns a validated Pydantic object (Responses API `parse`).
- Responses/images are cached on disk keyed by their full request, so reruns are cheap and
  reproducible; pass `cache=False` or a new `salt` to force a fresh call.
- If a `CostRecorder` is attached, every real API call (success or failure) and every cache hit
  is written to the cost database exactly once. Retries are done here (SDK retries disabled) so
  each attempt is visible.
- `FakeLLM` replays canned objects for tests (no network).
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import logging
import os
import time
from pathlib import Path
from typing import Callable, TypeVar

from pydantic import BaseModel

from ppt_agent.config import RUNS_DIR, Settings

log = logging.getLogger("ppt_agent.llm")
T = TypeVar("T", bound=BaseModel)

CACHE_DIR = RUNS_DIR / ".cache"
RETRYABLE = ("APIConnectionError", "APITimeoutError", "RateLimitError", "InternalServerError", "ValidationError",
             "LLMError", "JSONDecodeError")


class LLMError(RuntimeError):
    pass


def _hash(*parts: str) -> str:
    h = hashlib.sha256()
    for p in parts:
        h.update(p.encode("utf-8"))
        h.update(b"\x00")
    return h.hexdigest()[:32]


def _now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


class Usage:
    """In-process counters (the cost database is the durable record)."""

    def __init__(self) -> None:
        self.calls = self.cached = self.failed = 0
        self.input_tokens = self.output_tokens = self.reasoning_tokens = self.cached_input_tokens = 0
        self.images = self.cached_images = 0

    def as_dict(self) -> dict:
        return dict(llm_calls=self.calls, llm_cache_hits=self.cached, failed_requests=self.failed,
                    input_tokens=self.input_tokens, cached_input_tokens=self.cached_input_tokens,
                    output_tokens=self.output_tokens, reasoning_tokens=self.reasoning_tokens,
                    images_generated=self.images, image_cache_hits=self.cached_images)


def _text_usage(resp) -> dict | None:
    u = getattr(resp, "usage", None)
    if u is None:
        return None
    return {"input_tokens": getattr(u, "input_tokens", 0) or 0,
            "cached_input_tokens": getattr(getattr(u, "input_tokens_details", None), "cached_tokens", 0) or 0,
            "output_tokens": getattr(u, "output_tokens", 0) or 0,
            "reasoning_tokens": getattr(getattr(u, "output_tokens_details", None), "reasoning_tokens", 0) or 0}


def _image_usage(resp) -> dict | None:
    u = getattr(resp, "usage", None)
    if u is None:
        return None
    det = getattr(u, "input_tokens_details", None)
    return {"text_input_tokens": getattr(det, "text_tokens", None) if det is not None else getattr(u, "input_tokens", 0),
            "image_input_tokens": getattr(det, "image_tokens", 0) if det is not None else 0,
            "output_tokens": getattr(u, "output_tokens", 0) or 0}


class LLM:
    def __init__(self, settings: Settings, use_cache: bool | None = None, recorder=None) -> None:
        settings.require_llm()
        from openai import OpenAI

        self.settings = settings
        self.client = OpenAI(api_key=settings.api_key, timeout=settings.gen("llm_timeout_s", 300), max_retries=0)
        self.use_cache = settings.gen("llm_cache", True) if use_cache is None else use_cache
        self.usage = Usage()
        self.recorder = recorder
        self.max_attempts = int(settings.gen("max_api_attempts", 4))
        self.call_log: list[dict] = []   # one entry per structured() call: provenance takes the request ids from here

    # ------------------------------------------------------------------ text
    def structured(self, *, task: str, system: str, user: str, schema: type[T], model: str | None = None,
                   images: list[str] | None = None, cache: bool = True, salt: str = "") -> T:
        model = model or self.settings.model
        schema_json = json.dumps(schema.model_json_schema(), sort_keys=True)
        img_sig = "".join(_file_sig(p) for p in images or [])
        key = _hash(task, model or "", self.settings.reasoning_effort or "", system, user, schema_json, img_sig, salt)
        cpath = CACHE_DIR / "llm" / f"{task}_{key}.json"
        if self.use_cache and cache and cpath.exists():
            self.usage.cached += 1
            rid = None
            if self.recorder:
                rid = self.recorder.text(task=task, model=model, salt=salt, started_at=_now(), duration_s=0, usage=None,
                                         status="cache_hit")
            self.call_log.append({"task": task, "status": "cache_hit", "request_db_id": rid, "response_id": None,
                                  "model": model})
            return schema.model_validate_json(cpath.read_text(encoding="utf-8"))

        content: list[dict] = [{"type": "input_text", "text": user}]
        for p in images or []:
            b64 = base64.b64encode(Path(p).read_bytes()).decode()
            content.append({"type": "input_image", "image_url": f"data:image/png;base64,{b64}", "detail": "high"})
        kwargs = dict(model=model, input=[{"role": "system", "content": system}, {"role": "user", "content": content}],
                      text_format=schema)
        if self.settings.reasoning_effort:
            kwargs["reasoning"] = {"effort": self.settings.reasoning_effort}

        last_err: Exception | None = None
        for attempt in range(self.max_attempts):
            started, t0 = _now(), time.time()
            resp = None
            try:
                resp = self.client.responses.parse(**kwargs)
                parsed = resp.output_parsed
                if parsed is None:
                    raise LLMError("model returned no parsable output (refusal or truncation)")
            except Exception as e:  # noqa: BLE001
                last_err = e
                self.usage.failed += 1
                usage = _text_usage(resp) if resp is not None else None  # a parse failure may still be billed
                if self.recorder:
                    self.recorder.text(task=task, model=model, salt=salt, started_at=started, duration_s=time.time() - t0,
                                       usage=usage, status="failed", error=f"{type(e).__name__}: {e}",
                                       images_attached=len(images or []))
                name = type(e).__name__
                log.warning("%s attempt %d failed: %s: %s", task, attempt + 1, name, str(e)[:200])
                quota = name == "RateLimitError" and any(k in str(e).lower() for k in (
                    "spend limit", "insufficient_quota", "exceeded your current quota", "no credits remaining", "billing"))   # retrying cannot succeed
                if quota or name in ("BadRequestError", "AuthenticationError", "PermissionDeniedError", "NotFoundError"):
                    self.call_log.append({"task": task, "status": "failed", "request_db_id": None, "response_id": None,
                                          "model": model, "error": f"{name}: {str(e)[:200]}"})
                    raise LLMError(f"{task}: {name}: {e}") from e
                time.sleep(min(30, 2 ** (attempt + 1)))
                continue
            usage = _text_usage(resp)
            self.usage.calls += 1
            if usage:
                self.usage.input_tokens += usage["input_tokens"]
                self.usage.output_tokens += usage["output_tokens"]
                self.usage.reasoning_tokens += usage["reasoning_tokens"]
                self.usage.cached_input_tokens += usage["cached_input_tokens"]
            rid = None
            if self.recorder:
                usage_json = resp.usage.model_dump_json() if getattr(resp, "usage", None) is not None else None
                rid = self.recorder.text(task=task, model=model, salt=salt, started_at=started, duration_s=time.time() - t0,
                                         usage=usage, images_attached=len(images or []),
                                         response_model=getattr(resp, "model", None), usage_raw=usage_json)
            self.call_log.append({"task": task, "status": "success", "request_db_id": rid,
                                  "response_id": getattr(resp, "id", None), "model": model})
            log.info("%s done in %.1fs", task, time.time() - t0)
            if self.use_cache:
                cpath.parent.mkdir(parents=True, exist_ok=True)
                cpath.write_text(parsed.model_dump_json(indent=1), encoding="utf-8")
            return parsed
        self.call_log.append({"task": task, "status": "failed", "request_db_id": None, "response_id": None,
                              "model": model, "error": str(last_err)[:200]})
        raise LLMError(f"{task} failed after {self.max_attempts} attempts: {last_err}")

    # ---------------------------------------------------------------- images
    def image(self, *, prompt: str, out_path: str, size: str = "1536x1024", quality: str = "medium",
              cache: bool = True, meta: dict | None = None, references: list[str] | None = None,
              input_fidelity: str | None = None) -> dict:
        """Generate one image. meta: {slide, category, attempt, is_regeneration, reason}.

        Returns {"path", "request_id", "cached"}; request_id lets QA results be attached to the row.
        """
        meta = meta or {}
        model = self.settings.image_model
        if not model:
            raise LLMError("OPENAI_IMAGE_MODEL is not set")
        refs = [str(p) for p in (references or [])]
        key = _hash("img", model, prompt, size, quality, "|".join(_file_sig(p) for p in refs), input_fidelity or "")
        cpath = CACHE_DIR / "images" / f"{key}.png"
        rec = dict(model=model, size=size, quality=quality, slide=meta.get("slide"), category=meta.get("category"),
                   attempt=meta.get("attempt", 1), is_regeneration=meta.get("is_regeneration", False),
                   reason=meta.get("reason"), file_path=str(out_path),
                   task="image_edit_with_references" if refs else "image_generation")
        if self.use_cache and cache and cpath.exists():
            self.usage.cached_images += 1
            rid = self.recorder.image(started_at=_now(), duration_s=0, usage=None, status="cache_hit", **rec) if self.recorder else None
            os.makedirs(os.path.dirname(out_path), exist_ok=True)
            Path(out_path).write_bytes(cpath.read_bytes())
            return {"path": out_path, "request_id": rid, "cached": True}
        last_err = None
        for attempt in range(self.max_attempts):
            started, t0 = _now(), time.time()
            try:
                if refs:
                    kw = dict(model=model, prompt=prompt, size=size, quality=quality, n=1)
                    if input_fidelity and not getattr(self, "_no_input_fidelity", False):
                        kw["input_fidelity"] = input_fidelity
                    files = [open(p, "rb") for p in refs]
                    try:
                        resp = self.client.images.edit(image=files, **kw)
                    except Exception as e:  # noqa: BLE001
                        if "input_fidelity" in kw and "input_fidelity" in str(e):
                            self._no_input_fidelity = True   # model does not accept it: retry without
                            kw.pop("input_fidelity")
                            for f in files:
                                f.seek(0)
                            resp = self.client.images.edit(image=files, **kw)
                        else:
                            raise
                    finally:
                        for f in files:
                            f.close()
                else:
                    resp = self.client.images.generate(model=model, prompt=prompt, size=size, quality=quality, n=1)
                data = resp.data[0]
                if getattr(data, "b64_json", None):
                    raw = base64.b64decode(data.b64_json)
                elif getattr(data, "url", None):
                    import urllib.request
                    with urllib.request.urlopen(data.url, timeout=60) as r:
                        raw = r.read()
                else:
                    raise LLMError("image API returned no data")
            except Exception as e:  # noqa: BLE001
                last_err = e
                self.usage.failed += 1
                if self.recorder:
                    self.recorder.image(started_at=started, duration_s=time.time() - t0, usage=None, status="failed",
                                        error=f"{type(e).__name__}: {e}", **rec)
                name = type(e).__name__
                log.warning("image attempt %d failed: %s: %s", attempt + 1, name, str(e)[:200])
                if name in ("BadRequestError", "AuthenticationError", "PermissionDeniedError", "NotFoundError"):
                    raise LLMError(f"image: {name}: {e}") from e
                time.sleep(min(30, 2 ** (attempt + 1)))
                continue
            cpath.parent.mkdir(parents=True, exist_ok=True)
            cpath.write_bytes(raw)
            self.usage.images += 1
            usage_json = resp.usage.model_dump_json() if getattr(resp, "usage", None) is not None else None
            rid = self.recorder.image(started_at=started, duration_s=time.time() - t0, usage=_image_usage(resp),
                                      usage_raw=usage_json, **rec) if self.recorder else None
            os.makedirs(os.path.dirname(out_path), exist_ok=True)
            Path(out_path).write_bytes(raw)
            log.info("image s%s attempt %s done in %.1fs", meta.get("slide"), meta.get("attempt", 1), time.time() - t0)
            return {"path": out_path, "request_id": rid, "cached": False}
        raise LLMError(f"image generation failed after {self.max_attempts} attempts: {last_err}")


def _file_sig(path: str) -> str:
    try:
        st = os.stat(path)
        return f"{path}:{st.st_size}:{int(st.st_mtime)}"
    except OSError:
        return path


class FakeLLM:
    """Test double. `responders` maps task name (or prefix ending in '*') -> callable(system, user, schema)."""

    def __init__(self, responders: dict[str, Callable] | None = None, image_factory: Callable | None = None) -> None:
        self.responders = responders or {}
        self.calls: list[tuple[str, str]] = []
        self.usage = Usage()
        self.recorder = None
        self.image_factory = image_factory
        self.image_prompts: list[str] = []
        self.call_log: list[dict] = []

    def _find(self, task):
        if task in self.responders:
            return self.responders[task]
        for k, v in self.responders.items():
            if k.endswith("*") and task.startswith(k[:-1]):
                return v
        raise LLMError(f"FakeLLM has no responder for task {task!r}")

    def structured(self, *, task: str, system: str, user: str, schema, **_):
        self.calls.append((task, user))
        try:
            out = self._find(task)(system, user, schema)
        except Exception as e:
            self.call_log.append({"task": task, "status": "failed", "request_db_id": None, "response_id": None,
                                  "model": "fake", "error": str(e)[:200]})
            raise
        self.call_log.append({"task": task, "status": "success", "request_db_id": None,
                              "response_id": f"fake-{len(self.calls)}", "model": "fake"})
        return out if isinstance(out, schema) else schema.model_validate(out)

    def image(self, *, prompt: str, out_path: str, meta: dict | None = None, references=None, **_):
        from PIL import Image

        self.image_prompts.append(prompt)
        self.image_references = getattr(self, "image_references", []) + [list(references or [])]
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        if self.image_factory:
            self.image_factory(prompt, meta or {}).save(out_path)
        else:
            Image.new("RGB", (1536, 1024), (220, 235, 250)).save(out_path)
        self.usage.images += 1
        return {"path": out_path, "request_id": None, "cached": False}
