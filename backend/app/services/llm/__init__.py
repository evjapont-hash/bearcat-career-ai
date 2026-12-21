"""Provider-agnostic LLM client.

Usage:
    llm = get_llm()
    if llm.available:
        data = await llm.complete_json(system, user)

When no provider is configured, `available` is False and callers fall back to
deterministic heuristics (see each service). Nothing is fabricated.
"""

import json
import logging

from ...config import get_settings
from .base import LLMError, LLMProvider, extract_json
from .providers import AnthropicProvider, GeminiProvider, OpenAICompatibleProvider

log = logging.getLogger(__name__)


class LLMClient:
    def __init__(self, provider: LLMProvider | None, reason: str = ""):
        self.provider = provider
        self.reason = reason

    @property
    def available(self) -> bool:
        return self.provider is not None

    @property
    def name(self) -> str:
        return self.provider.name if self.provider else "none"

    async def complete_json(self, system: str, user: str, *, max_tokens: int = 4096):
        if not self.provider:
            raise LLMError(self.reason or "No LLM configured")
        reply = await self.provider.complete(system, user, json_mode=True, max_tokens=max_tokens)
        try:
            return extract_json(reply)
        except LLMError:
            # One repair attempt.
            fixed = await self.provider.complete(
                "You fix malformed JSON. Return only the corrected JSON.",
                reply[:12000],
                json_mode=True,
                max_tokens=max_tokens,
            )
            return extract_json(fixed)

    async def complete_text(self, system: str, user: str, *, max_tokens: int = 1024) -> str:
        if not self.provider:
            raise LLMError(self.reason or "No LLM configured")
        return (await self.provider.complete(system, user, json_mode=False, max_tokens=max_tokens)).strip()


def get_llm() -> LLMClient:
    s = get_settings()
    p = (s.llm_provider or "none").lower().strip()
    if p == "gemini" and s.gemini_api_key:
        return LLMClient(GeminiProvider(s.gemini_api_key, s.gemini_model, s.gemini_fallback_model))
    if p == "groq" and s.groq_api_key:
        return LLMClient(
            OpenAICompatibleProvider("groq", "https://api.groq.com/openai/v1", s.groq_api_key, s.groq_model)
        )
    if p == "openai" and s.openai_api_key:
        return LLMClient(
            OpenAICompatibleProvider("openai", "https://api.openai.com/v1", s.openai_api_key, s.openai_model)
        )
    if p == "anthropic" and s.anthropic_api_key:
        return LLMClient(AnthropicProvider(s.anthropic_api_key, s.anthropic_model))
    if p in ("", "none"):
        return LLMClient(None, "LLM_PROVIDER is 'none' — using heuristic mode.")
    return LLMClient(None, f"LLM_PROVIDER={p} but its API key is not set — using heuristic mode.")


def dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, default=str)


__all__ = ["LLMClient", "LLMError", "get_llm", "dumps"]
