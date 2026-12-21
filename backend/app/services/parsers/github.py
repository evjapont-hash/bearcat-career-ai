"""Public GitHub REST (and GraphQL for pinned repos when a token is configured)."""

import asyncio
import base64
import logging
import re

import httpx

from ...config import get_settings

log = logging.getLogger(__name__)
API = "https://api.github.com"
MAX_REPOS = 12


class GitHubError(RuntimeError):
    pass


def username_from_url(url: str) -> str:
    url = url.strip().rstrip("/")
    m = re.search(r"github\.com/([A-Za-z0-9\-]+)", url)
    if m:
        return m.group(1)
    if re.fullmatch(r"@?[A-Za-z0-9\-]{1,39}", url):
        return url.lstrip("@")
    raise GitHubError(f"Could not read a GitHub username from '{url}'")


def _headers() -> dict:
    h = {"Accept": "application/vnd.github+json", "User-Agent": "bearcat-career-ai"}
    tok = get_settings().github_token
    if tok:
        h["Authorization"] = f"Bearer {tok}"
    return h


async def _get(client: httpx.AsyncClient, path: str, **params):
    r = await client.get(f"{API}{path}", params=params or None)
    if r.status_code == 403 and r.headers.get("x-ratelimit-remaining") == "0":
        raise GitHubError("GitHub rate limit reached (60/hr without GITHUB_TOKEN). Add a token to .env.")
    if r.status_code == 404:
        return None
    if r.status_code >= 400:
        raise GitHubError(f"GitHub API {path} -> HTTP {r.status_code}")
    return r.json()


async def _pinned(client: httpx.AsyncClient, username: str) -> list[str]:
    if not get_settings().github_token:
        return []
    q = """query($login:String!){user(login:$login){pinnedItems(first:6,types:REPOSITORY){nodes{... on Repository{name}}}}}"""
    try:
        r = await client.post("https://api.github.com/graphql", json={"query": q, "variables": {"login": username}})
        nodes = r.json()["data"]["user"]["pinnedItems"]["nodes"]
        return [n["name"] for n in nodes if n]
    except Exception as e:
        log.info("pinned lookup failed: %s", e)
        return []


async def fetch_github(url: str) -> dict:
    """Return profile, repos (with README text + recent commit messages + suspicious paths)."""
    username = username_from_url(url)
    async with httpx.AsyncClient(headers=_headers(), timeout=20) as client:
        user = await _get(client, f"/users/{username}")
        if not user:
            raise GitHubError(f"GitHub user '{username}' not found")
        repos = await _get(client, f"/users/{username}/repos", sort="pushed", per_page=100) or []
        pinned = await _pinned(client, username)
        own = sorted(repos, key=lambda r: (r["name"] not in pinned, r.get("fork", False), -(r.get("stargazers_count") or 0)))
        own = own[:MAX_REPOS]

        async def detail(repo: dict) -> dict:
            name = repo["name"]
            readme_txt, commits, paths = "", [], []
            try:
                rd = await _get(client, f"/repos/{username}/{name}/readme")
                if rd and rd.get("content"):
                    readme_txt = base64.b64decode(rd["content"]).decode("utf-8", "ignore")[:20000]
            except GitHubError:
                pass
            if repo.get("size", 0) > 0:
                try:
                    cm = await _get(client, f"/repos/{username}/{name}/commits", per_page=30)
                    commits = [c["commit"]["message"][:500] for c in (cm or []) if isinstance(c, dict)]
                except GitHubError:
                    pass
                try:
                    branch = repo.get("default_branch") or "main"
                    tree = await _get(client, f"/repos/{username}/{name}/git/trees/{branch}", recursive=1)
                    paths = [t["path"] for t in (tree or {}).get("tree", []) if t.get("type") == "blob"][:3000]
                except GitHubError:
                    pass
            return {
                "name": name,
                "description": repo.get("description") or "",
                "language": repo.get("language") or "",
                "stars": repo.get("stargazers_count") or 0,
                "fork": bool(repo.get("fork")),
                "size": repo.get("size") or 0,
                "url": repo.get("html_url") or "",
                "topics": repo.get("topics") or [],
                "pinned": name in pinned,
                "readme": readme_txt,
                "commit_messages": commits,
                "paths": paths,
                "default_branch": repo.get("default_branch") or "main",
            }

        details = await asyncio.gather(*(detail(r) for r in own))

    return {
        "username": username,
        "name": user.get("name") or "",
        "bio": user.get("bio") or "",
        "url": user.get("html_url") or f"https://github.com/{username}",
        "public_repos": user.get("public_repos") or 0,
        "email": user.get("email") or "",
        "blog": user.get("blog") or "",
        "pinned": pinned,
        "pinned_source": "graphql" if pinned else "top_repos",
        "repos": list(details),
    }
