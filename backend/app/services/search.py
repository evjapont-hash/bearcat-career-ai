"""Web search: Tavily when TAVILY_API_KEY is set, otherwise DuckDuckGo (ddgs)."""

import asyncio
import logging
from dataclasses import dataclass

import httpx

from ..config import get_settings

log = logging.getLogger(__name__)


@dataclass
class SearchResult:
    title: str
    url: str
    snippet: str


class SearchError(RuntimeError):
    pass


def provider_name() -> str:
    return "tavily" if get_settings().tavily_api_key else "duckduckgo"


async def _tavily(query: str, max_results: int) -> list[SearchResult]:
    key = get_settings().tavily_api_key
    async with httpx.AsyncClient(timeout=25) as client:
        r = await client.post(
            "https://api.tavily.com/search",
            headers={"Authorization": f"Bearer {key}"},
            json={"query": query, "max_results": max_results, "search_depth": "basic"},
        )
    if r.status_code >= 400:
        raise SearchError(f"Tavily HTTP {r.status_code}: {r.text[:200]}")
    return [SearchResult(x.get("title", ""), x.get("url", ""), x.get("content", "")) for x in r.json().get("results", [])]


def _ddg_sync(query: str, max_results: int) -> list[SearchResult]:
    from ddgs import DDGS

    with DDGS() as d:
        rows = d.text(query, max_results=max_results) or []
    return [SearchResult(x.get("title", ""), x.get("href", ""), x.get("body", "")) for x in rows]


async def web_search(query: str, max_results: int = 10) -> list[SearchResult]:
    if get_settings().tavily_api_key:
        try:
            return await _tavily(query, max_results)
        except Exception as e:
            log.warning("Tavily failed (%s); falling back to DuckDuckGo", e)
    try:
        return await asyncio.to_thread(_ddg_sync, query, max_results)
    except Exception as e:
        raise SearchError(f"DuckDuckGo search failed (often rate-limiting; add TAVILY_API_KEY): {e}") from e
