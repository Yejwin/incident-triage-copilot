"""LLM provider layer with an on-disk cache.

Every call is keyed by sha256(provider, model, system, prompt, schema, params). A cache hit returns the stored
response without any network call, so re-running an evaluation is free and deterministic. Each cache entry also
stores token counts and the original latency, which the cost/latency evaluation reads later.

Providers:
  ollama  local, http://127.0.0.1:11434/api/chat, JSON-schema constrained output (`format`).
  gemini  Gemini API (free tier), generateContent with responseMimeType=application/json + responseJsonSchema.
  fake    deterministic stand-in for tests (no network); returns the `fake_response` param.

The API key is read from the environment or .env (GEMINI_API_KEY); it is never logged or written to the cache.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
CACHE_VERSION = 1


class LLMError(RuntimeError):
    pass


class InvalidOutput(LLMError, ValueError):
    """The model's output did not parse as JSON (e.g. truncated or looping). Not cached."""


class CacheMiss(LLMError):
    """Raised in offline mode when a call is not in the cache (tests and replay never reach the network)."""


@dataclass
class LLMResult:
    text: str
    data: Any            # parsed JSON when a schema was given, else None
    provider: str
    model: str
    input_tokens: int | None
    output_tokens: int | None
    latency_s: float     # latency of the original (uncached) call
    cached: bool
    key: str
    extra: dict = field(default_factory=dict)


def _load_env_key(name: str) -> str | None:
    if os.environ.get(name):
        return os.environ[name]
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8-sig").splitlines():
            if line.strip().startswith(name + "="):
                return line.split("=", 1)[1].strip() or None
    return None


def load_llm_config() -> dict:
    return yaml.safe_load((ROOT / "config" / "config.yaml").read_text())["llm"]


def cache_key(provider: str, model: str, system: str, prompt: str, schema: dict | None, params: dict) -> str:
    blob = json.dumps({"v": CACHE_VERSION, "provider": provider, "model": model, "system": system,
                       "prompt": prompt, "schema": schema, "params": params}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


class LLMClient:
    def __init__(self, provider: str, model: str, cache_dir: Path | None = None, offline: bool = False,
                 min_interval_s: float = 0.0, max_retries: int = 6, timeout_s: float = 300.0,
                 ollama_url: str = "http://127.0.0.1:11434"):
        self.provider, self.model = provider, model
        cfg_cache = cache_dir or ROOT / ".cache" / "llm"
        self.cache_dir = Path(cfg_cache)
        self.offline = offline
        self.min_interval_s = min_interval_s
        self.max_retries = max_retries
        self.timeout_s = timeout_s
        self.ollama_url = ollama_url.rstrip("/")
        self._last_call = 0.0
        self.stats = {"hits": 0, "misses": 0}

    @classmethod
    def from_config(cls, name: str, **overrides) -> "LLMClient":
        """name: a key under llm.providers in config.yaml (e.g. 'local', 'hosted')."""
        cfg = load_llm_config()
        p = dict(cfg["providers"][name])
        p.update(overrides)
        cache = Path(p.pop("cache_dir", cfg.get("cache_dir", ".cache/llm")))
        return cls(cache_dir=cache if cache.is_absolute() else ROOT / cache, **p)

    # ---- cache -------------------------------------------------------------------------------------------------
    def _path(self, key: str) -> Path:
        return self.cache_dir / key[:2] / f"{key}.json"

    def _read(self, key: str) -> dict | None:
        p = self._path(key)
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    def _write(self, key: str, entry: dict) -> None:
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(entry, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(p)

    # ---- public ------------------------------------------------------------------------------------------------
    def complete(self, prompt: str, system: str = "", schema: dict | None = None,
                 temperature: float = 0.0, seed: int = 42, max_tokens: int = 2048, **params) -> LLMResult:
        params = {"temperature": temperature, "seed": seed, "max_tokens": max_tokens, **params}
        key = cache_key(self.provider, self.model, system, prompt, schema, params)
        hit = self._read(key)
        if hit is not None:
            self.stats["hits"] += 1
            if hit.get("invalid"):
                # Invalid outputs are cached too (marked), so a re-run replays the same failure instead of
                # calling a GPU model that is not bit-for-bit deterministic.
                raise InvalidOutput(f"invalid JSON from {self.provider}/{self.model} (cached)")
            return self._result(hit, key, cached=True, schema=schema)
        if self.offline:
            raise CacheMiss(f"not cached: {self.provider}/{self.model} key {key[:12]}")
        self.stats["misses"] += 1
        call = {"ollama": self._ollama, "gemini": self._gemini, "fake": self._fake}[self.provider]
        t0 = time.perf_counter()
        text, usage, extra = call(prompt, system, schema, params)
        entry = {"provider": self.provider, "model": self.model, "text": text, "usage": usage,
                 "latency_s": round(time.perf_counter() - t0, 3), "extra": extra,
                 "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
                 "request": {"system": system, "prompt": prompt, "schema": schema, "params": params}}
        if schema is not None:
            try:
                json.loads(text)
            except ValueError:
                entry["invalid"] = True
                self._write(key, entry)
                raise InvalidOutput(f"invalid JSON from {self.provider}/{self.model} ({len(text)} chars)") from None
        self._write(key, entry)
        return self._result(entry, key, cached=False, schema=schema)

    def complete_json(self, prompt: str, retries: int = 2, seed: int = 42, **kw) -> LLMResult:
        """complete() with a schema; on invalid JSON retry with seed+1, seed+2 (each attempt cached on its own)."""
        for i in range(retries + 1):
            try:
                return self.complete(prompt, seed=seed + i, **kw)
            except InvalidOutput:
                if i == retries:
                    raise
        raise AssertionError

    def _result(self, e: dict, key: str, cached: bool, schema: dict | None) -> LLMResult:
        u = e.get("usage") or {}
        return LLMResult(text=e["text"], data=json.loads(e["text"]) if schema is not None else None,
                         provider=e["provider"], model=e["model"], input_tokens=u.get("input_tokens"),
                         output_tokens=u.get("output_tokens"), latency_s=e["latency_s"], cached=cached, key=key,
                         extra=e.get("extra", {}))

    # ---- transport ---------------------------------------------------------------------------------------------
    def _post(self, url: str, body: dict, headers: dict) -> dict:
        data = json.dumps(body).encode("utf-8")
        for attempt in range(self.max_retries + 1):
            wait = self.min_interval_s - (time.monotonic() - self._last_call)
            if wait > 0:
                time.sleep(wait)
            self._last_call = time.monotonic()
            req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", **headers})
            try:
                with urllib.request.urlopen(req, timeout=self.timeout_s) as r:
                    return json.load(r)
            except urllib.error.HTTPError as e:
                msg = e.read()[:2000].decode("utf-8", "replace")
                if e.code in (429, 500, 502, 503, 504) and attempt < self.max_retries:
                    time.sleep(self._retry_delay(msg, attempt))
                    continue
                raise LLMError(f"{self.provider} HTTP {e.code}: {msg[:500]}") from None
            except (urllib.error.URLError, TimeoutError) as e:
                if attempt < self.max_retries:
                    time.sleep(self._retry_delay("", attempt))
                    continue
                raise LLMError(f"{self.provider} unreachable: {e}") from None
        raise LLMError("unreachable")

    @staticmethod
    def _retry_delay(msg: str, attempt: int) -> float:
        # Gemini 429 bodies carry a RetryInfo "retryDelay": "17s"; honour it when present.
        import re
        m = re.search(r'"retryDelay":\s*"(\d+(?:\.\d+)?)s"', msg)
        return float(m.group(1)) + 1.0 if m else min(60.0, 2.0 * 2 ** attempt)

    def _ollama(self, prompt, system, schema, params):
        msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        body = {"model": self.model, "messages": msgs, "stream": False,
                "options": {"temperature": params["temperature"], "seed": params["seed"],
                            "num_predict": params["max_tokens"], "num_ctx": params.get("num_ctx", 8192)}}
        if "think" in params:
            body["think"] = params["think"]
        if schema is not None:
            body["format"] = schema
        r = self._post(self.ollama_url + "/api/chat", body, {})
        msg = r.get("message", {})
        extra = {"thinking": msg["thinking"]} if msg.get("thinking") else {}
        return (msg.get("content", ""),
                {"input_tokens": r.get("prompt_eval_count"), "output_tokens": r.get("eval_count")}, extra)

    def _gemini(self, prompt, system, schema, params):
        key = _load_env_key("GEMINI_API_KEY")
        if not key:
            raise LLMError("GEMINI_API_KEY not set (put it in .env)")
        gen = {"temperature": params["temperature"], "seed": params["seed"],
               "maxOutputTokens": params["max_tokens"]}
        if "thinking_budget" in params:
            gen["thinkingConfig"] = {"thinkingBudget": params["thinking_budget"]}
        if schema is not None:
            gen["responseMimeType"] = "application/json"
            gen["responseJsonSchema"] = schema
        body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "generationConfig": gen}
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        r = self._post(url, body, {"x-goog-api-key": key})
        cands = r.get("candidates") or []
        if not cands or "content" not in cands[0]:
            raise LLMError(f"gemini returned no content: {json.dumps(r)[:500]}")
        text = "".join(p.get("text", "") for p in cands[0]["content"].get("parts", []) if not p.get("thought"))
        u = r.get("usageMetadata", {})
        return (text, {"input_tokens": u.get("promptTokenCount"),
                       "output_tokens": (u.get("candidatesTokenCount") or 0) + (u.get("thoughtsTokenCount") or 0)},
                {"finish_reason": cands[0].get("finishReason"), "thoughts_tokens": u.get("thoughtsTokenCount"),
                 "model_version": r.get("modelVersion")})

    def _fake(self, prompt, system, schema, params):
        return params.get("fake_response", "{}"), {"input_tokens": len(prompt.split()), "output_tokens": 1}, {}
