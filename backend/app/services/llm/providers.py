"""HTTP implementations of the supported LLM providers (no vendor SDKs needed)."""

import asyncio
import logging
import time

import httpx

from .base import LLMError, LLMProvider

log = logging.getLogger(__name__)

TIMEOUT = httpx.Timeout(90.0, connect=15.0)
# Statuses worth retrying on another model: retired, rate-limited, overloaded.
FALLBACK_STATUSES = {404, 429, 500, 502, 503, 504}
PRIMARY_TIMEOUT = httpx.Timeout(45.0, connect=15.0)
COOLDOWN_SECONDS = 300
RETRY_DELAYS = (3, 8, 15)  # seconds between tries on the fallback model
_busy_until: dict[str, float] = {}


class LLMHTTPError(LLMError):
    def __init__(self, message: str, status: int):
        super().__init__(message)
        self.status = status


def _error_text(r: httpx.Response) -> str:
    try:
        return str(r.json()["error"]["message"])[:200]
    except (ValueError, KeyError, TypeError):
        return r.text[:200]


async def _post(url: str, headers: dict, payload: dict, timeout: httpx.Timeout = TIMEOUT) -> dict:
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.post(url, headers=headers, json=payload)
    except httpx.TimeoutException as e:
        raise LLMHTTPError(f"{url.split('/')[2]} timed out", 504) from e
    if r.status_code >= 400:
        raise LLMHTTPError(f"{url.split('/')[2]} returned HTTP {r.status_code}: {_error_text(r)}", r.status_code)
    return r.json()


class GeminiProvider(LLMProvider):
    name = "gemini"

    def __init__(self, api_key: str, model: str, fallback_model: str = ""):
        self.api_key, self.model = api_key, model
        self.fallback_model = fallback_model if fallback_model != model else ""

    async def complete(self, system, user, *, json_mode=True, max_tokens=4096):
        if not self.fallback_model:
            return await self._generate(self.model, TIMEOUT, system, user, json_mode, max_tokens)
        if time.monotonic() >= _busy_until.get(self.model, 0):
            try:
                return await self._generate(self.model, PRIMARY_TIMEOUT, system, user, json_mode, max_tokens)
            except LLMHTTPError as e:
                if e.status not in FALLBACK_STATUSES:
                    raise
                _busy_until[self.model] = time.monotonic() + COOLDOWN_SECONDS
                log.warning("%s unavailable (HTTP %s); using %s", self.model, e.status, self.fallback_model)
        for delay in (*RETRY_DELAYS, None):
            try:
                return await self._generate(self.fallback_model, TIMEOUT, system, user, json_mode, max_tokens)
            except LLMHTTPError as e:
                if delay is None or e.status not in FALLBACK_STATUSES - {404}:
                    raise
            await asyncio.sleep(delay)

    async def _generate(self, model, timeout, system, user, json_mode, max_tokens):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        payload = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            # Current Gemini models spend output tokens on thinking, so leave headroom.
            "generationConfig": {"temperature": 0.3, "maxOutputTokens": max(max_tokens, 16384)},
        }
        if json_mode:
            payload["generationConfig"]["responseMimeType"] = "application/json"
        data = await _post(url, {"x-goog-api-key": self.api_key}, payload, timeout)
        try:
            return "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])
        except (KeyError, IndexError) as e:
            raise LLMError(f"Unexpected Gemini response: {str(data)[:300]}") from e


class OpenAICompatibleProvider(LLMProvider):
    """Works for OpenAI and Groq (Groq exposes an OpenAI-compatible endpoint)."""

    def __init__(self, name: str, base_url: str, api_key: str, model: str):
        self.name, self.base_url, self.api_key, self.model = name, base_url, api_key, model

    async def complete(self, system, user, *, json_mode=True, max_tokens=4096):
        payload = {
            "model": self.model,
            "temperature": 0.3,
            "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        data = await _post(
            f"{self.base_url}/chat/completions", {"Authorization": f"Bearer {self.api_key}"}, payload
        )
        try:
            return data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError) as e:
            raise LLMError(f"Unexpected {self.name} response: {str(data)[:300]}") from e


class AnthropicProvider(LLMProvider):
    name = "anthropic"

    def __init__(self, api_key: str, model: str):
        self.api_key, self.model = api_key, model

    async def complete(self, system, user, *, json_mode=True, max_tokens=4096):
        if json_mode:
            system += "\n\nRespond with a single valid JSON value only — no prose, no code fences."
        payload = {
            "model": self.model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        }
        headers = {"x-api-key": self.api_key, "anthropic-version": "2023-06-01"}
        data = await _post("https://api.anthropic.com/v1/messages", headers, payload)
        try:
            return "".join(b.get("text", "") for b in data["content"] if b.get("type") == "text")
        except KeyError as e:
            raise LLMError(f"Unexpected Anthropic response: {str(data)[:300]}") from e
