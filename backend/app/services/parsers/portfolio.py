"""Portfolio site scraper (httpx + BeautifulSoup) with link health checks."""

import asyncio
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

UA = {"User-Agent": "Mozilla/5.0 (compatible; BearcatCareerAI/1.0; portfolio-check)"}
MAX_LINKS = 25


def normalize_url(url: str) -> str:
    url = url.strip()
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    return url


async def _check(client: httpx.AsyncClient, url: str) -> tuple[str, bool]:
    try:
        r = await client.head(url, follow_redirects=True)
        if r.status_code in (405, 403, 400):  # some hosts reject HEAD
            r = await client.get(url, follow_redirects=True)
        return url, r.status_code < 400
    except httpx.HTTPError:
        return url, False


async def scrape_portfolio(url: str) -> dict:
    url = normalize_url(url)
    async with httpx.AsyncClient(headers=UA, timeout=15) as client:
        try:
            r = await client.get(url, follow_redirects=True)
        except httpx.HTTPError as e:
            return {"url": url, "reachable": False, "error": str(e), "title": "", "text": "", "links_ok": [], "links_broken": [url]}
        if r.status_code >= 400:
            return {"url": url, "reachable": False, "error": f"HTTP {r.status_code}", "title": "", "text": "",
                    "links_ok": [], "links_broken": [url]}
        soup = BeautifulSoup(r.text, "html.parser")
        for t in soup(["script", "style", "noscript", "svg"]):
            t.decompose()
        title = (soup.title.string or "").strip() if soup.title else ""
        text = " ".join(soup.get_text(" ").split())[:15000]
        base_host = urlparse(str(r.url)).netloc
        links: list[str] = []
        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            if href.startswith(("mailto:", "tel:", "#", "javascript:")):
                continue
            full = urljoin(str(r.url), href).split("#")[0]
            if full not in links and full.startswith("http"):
                links.append(full)
        # Prioritize internal links + well-known profile links.
        links.sort(key=lambda u: (urlparse(u).netloc != base_host and not any(d in u for d in ("github.com", "linkedin.com")), len(u)))
        results = await asyncio.gather(*(_check(client, u) for u in links[:MAX_LINKS]))
    ok = [u for u, good in results if good]
    broken = [u for u, good in results if not good and "linkedin.com" not in u]  # LinkedIn blocks bots (999)
    return {"url": str(r.url), "reachable": True, "title": title, "text": text, "links_ok": ok, "links_broken": broken}
