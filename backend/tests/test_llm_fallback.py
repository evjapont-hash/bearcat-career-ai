import asyncio

import pytest

from app.services.llm import providers
from app.services.llm.providers import GeminiProvider, LLMHTTPError


def _run(monkeypatch, status):
    providers._busy_until.clear()
    calls = []

    async def fake_post(url, headers, payload, timeout=None):
        calls.append(url)
        if "/main:" in url:
            raise LLMHTTPError("nope", status)
        return {"candidates": [{"content": {"parts": [{"text": "ok"}]}}]}

    monkeypatch.setattr(providers, "_post", fake_post)
    return calls, GeminiProvider("k", "main", "lite")


def test_overloaded_model_falls_back_then_skips_primary(monkeypatch):
    calls, p = _run(monkeypatch, 503)
    assert asyncio.run(p.complete("s", "u")) == "ok"
    assert asyncio.run(p.complete("s", "u")) == "ok"
    assert [("/main:" in c) for c in calls] == [True, False, False]


def test_bad_key_does_not_fall_back(monkeypatch):
    calls, p = _run(monkeypatch, 401)
    with pytest.raises(LLMHTTPError):
        asyncio.run(p.complete("s", "u"))
    assert len(calls) == 1


def test_fallback_model_is_retried(monkeypatch):
    monkeypatch.setattr(providers, "RETRY_DELAYS", (0, 0))
    providers._busy_until.clear()
    calls = []

    async def fake_post(url, headers, payload, timeout=None):
        calls.append(url)
        if len(calls) < 3:
            raise LLMHTTPError("busy", 503)
        return {"candidates": [{"content": {"parts": [{"text": "ok"}]}}]}

    monkeypatch.setattr(providers, "_post", fake_post)
    assert asyncio.run(GeminiProvider("k", "main", "lite").complete("s", "u")) == "ok"
    assert len(calls) == 3


def test_http_client_does_not_log_urls():
    """SerpApi takes its key in the URL, which httpx logs at INFO."""
    import logging

    import app.main  # noqa: F401

    assert logging.getLogger("httpx").getEffectiveLevel() >= logging.WARNING
