"""Meal analyzer adapters: Groq (hosted), Ollama (local) and a remote Colab server, plus the factory.

Privacy (CI04): each adapter sends only the downscaled photo and the fixed prompt. No user id, name or profile field.
"""

import base64
import time
from typing import Any

import httpx

from app.analyzer.base import PROMPT, AnalyzerResult, IMealAnalyzer, Outcome, for_model, parse_reply
from app.core.config import Settings, get_settings


def _ms(t0: float) -> int:
    return int((time.monotonic() - t0) * 1000)


def _result(a: IMealAnalyzer, raw: str, t0: float, version: str | None = None, **extra: Any) -> AnalyzerResult:
    preds = parse_reply(raw)
    return AnalyzerResult(
        outcome="ok" if preds else "no_food",
        analyzer=a.name,
        model_id=a.model_id,
        model_version=version,
        predictions=preds,
        raw_reply=raw[:2000],
        latency_ms=_ms(t0),
        message=None if preds else "The model found no food in this photo.",
        **extra,
    )


def _failure(a: IMealAnalyzer, exc: Exception, t0: float, timeout_s: float) -> AnalyzerResult:
    if isinstance(exc, httpx.TimeoutException):
        return AnalyzerResult(
            "timeout", a.name, a.model_id, latency_ms=_ms(t0),
            message=f"The photo model did not answer within {int(timeout_s)} seconds.",
        )  # fmt: skip
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        outcome: Outcome = "unavailable" if code in (401, 403, 404, 429) or code >= 500 else "error"
        why = {401: "the API key was refused", 403: "access was refused", 404: "the model was not found",
               429: "the rate limit was reached"}.get(code, f"it answered with error {code}")  # fmt: skip
        return AnalyzerResult(outcome, a.name, a.model_id, latency_ms=_ms(t0),
                              message=f"The photo model could not be used: {why}.")  # fmt: skip
    return AnalyzerResult(
        "unavailable", a.name, a.model_id, latency_ms=_ms(t0),
        message="The photo model cannot be reached right now.",
    )  # fmt: skip


class GroqAnalyzer:
    """Groq's OpenAI-compatible chat API with an image (base64 data URL) and JSON mode."""

    name = "groq"

    def __init__(self, s: Settings) -> None:
        self.key, self.model_id, self.base = s.groq_api_key, s.groq_model, s.groq_base_url.rstrip("/")

    def ready(self) -> tuple[bool, str]:
        return (True, "Groq is configured.") if self.key else (False, "GROQ_API_KEY is not set in .env.")

    def analyze(self, jpeg: bytes, timeout_s: float) -> AnalyzerResult:
        if not self.key:
            return AnalyzerResult("not_configured", self.name, self.model_id, message=self.ready()[1])
        b64 = base64.b64encode(for_model(jpeg)).decode()
        body = {
            "model": self.model_id,
            "temperature": 0,
            "max_completion_tokens": 600,
            "response_format": {"type": "json_object"},
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": PROMPT},
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                    ],
                }
            ],
        }
        t0 = time.monotonic()
        try:
            r = httpx.post(
                f"{self.base}/chat/completions",
                json=body,
                headers={"Authorization": f"Bearer {self.key}"},
                timeout=timeout_s,
            )
            r.raise_for_status()
            data = r.json()
        except Exception as exc:
            return _failure(self, exc, t0, timeout_s)
        raw = str(data.get("choices", [{}])[0].get("message", {}).get("content") or "")
        usage = {k: int(v) for k, v in (data.get("usage") or {}).items() if isinstance(v, int)}
        return _result(self, raw, t0, version=str(data.get("model") or self.model_id), usage=usage)


class OllamaAnalyzer:
    """A local model through Ollama's chat API (the `local-vlm` Compose profile). Nothing leaves the computer."""

    name = "ollama"

    def __init__(self, s: Settings) -> None:
        self.url = (s.ollama_url or "http://localhost:11434").rstrip("/")
        self.model_id = s.ollama_model

    def ready(self) -> tuple[bool, str]:
        try:
            r = httpx.get(f"{self.url}/api/tags", timeout=3)
            r.raise_for_status()
            names = [m.get("name", "") for m in r.json().get("models", [])]
        except Exception:
            return False, "Ollama is not running (docker compose --profile local-vlm up -d ollama)."
        if self.model_id not in names:
            return False, f"Ollama is running but the model is missing: ollama pull {self.model_id}"
        return True, "Ollama is ready."

    def _digest(self) -> str | None:
        try:
            r = httpx.post(f"{self.url}/api/show", json={"model": self.model_id}, timeout=3)
            r.raise_for_status()
            details = r.json().get("details", {})
            return f"{details.get('parameter_size', '')} {details.get('quantization_level', '')}".strip() or None
        except Exception:
            return None

    def analyze(self, jpeg: bytes, timeout_s: float) -> AnalyzerResult:
        b64 = base64.b64encode(for_model(jpeg)).decode()
        body = {
            "model": self.model_id,
            "stream": False,
            "format": "json",
            "keep_alive": "30m",
            "options": {"temperature": 0},
            "messages": [{"role": "user", "content": PROMPT, "images": [b64]}],
        }
        t0 = time.monotonic()
        try:
            r = httpx.post(f"{self.url}/api/chat", json=body, timeout=timeout_s)
            r.raise_for_status()
            raw = str(r.json().get("message", {}).get("content") or "")
        except Exception as exc:
            return _failure(self, exc, t0, timeout_s)
        return _result(self, raw, t0, version=self._digest())


class RemoteAnalyzer:
    """The Colab notebook server (docs/reference/legacy_demo/Qwen_on_Colab.ipynb): POST /recognize {image, prompt}."""

    name = "remote"

    def __init__(self, s: Settings) -> None:
        self.url = (s.vlm_remote_url or "").rstrip("/")
        self.model_id = "Qwen2.5-VL-3B-Instruct (Colab)"

    def ready(self) -> tuple[bool, str]:
        if not self.url:
            return False, "VLM_REMOTE_URL is not set in .env."
        try:
            httpx.get(f"{self.url}/health", timeout=5).raise_for_status()
        except Exception:
            return False, "The Colab server cannot be reached. Is the notebook still running?"
        return True, "The Colab server is ready."

    def analyze(self, jpeg: bytes, timeout_s: float) -> AnalyzerResult:
        if not self.url:
            return AnalyzerResult("not_configured", self.name, self.model_id, message=self.ready()[1])
        t0 = time.monotonic()
        try:
            r = httpx.post(
                f"{self.url}/recognize",
                json={"image": base64.b64encode(for_model(jpeg)).decode(), "prompt": PROMPT},
                timeout=timeout_s,
            )
            r.raise_for_status()
            raw = str(r.json().get("text") or "")
        except Exception as exc:
            return _failure(self, exc, t0, timeout_s)
        return _result(self, raw, t0)


ADAPTERS: dict[str, type[GroqAnalyzer] | type[OllamaAnalyzer] | type[RemoteAnalyzer]] = {
    "groq": GroqAnalyzer,
    "ollama": OllamaAnalyzer,
    "remote": RemoteAnalyzer,
}


def get_analyzer(name: str | None = None, settings: Settings | None = None) -> IMealAnalyzer | None:
    """The configured adapter (MEAL_ANALYZER), or None when photo analysis is off."""
    s = settings or get_settings()
    choice = name or s.meal_analyzer
    cls = ADAPTERS.get(choice)
    return cls(s) if cls else None
