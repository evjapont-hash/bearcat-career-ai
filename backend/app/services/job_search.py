"""Internship Discovery Engine — SerpApi Google Jobs + public Greenhouse/Lever/Ashby boards,
ranked 0–100 against the StudentProfile."""

import asyncio
import html
import logging
import re
from collections.abc import Awaitable, Callable
from pathlib import Path

import httpx
import yaml
from bs4 import BeautifulSoup

from ..config import get_settings
from ..data.wordlists import ALL_SKILLS, COOP_KEYWORDS, INTERN_KEYWORDS
from ..schemas.profile import Preferences, StudentProfile
from .llm import dumps, get_llm
from .parsers.heuristic import extract_skills

log = logging.getLogger(__name__)
Emit = Callable[[str, str], Awaitable[None]]
BOARDS_FILE = Path(__file__).resolve().parent.parent / "data" / "ats_boards.yaml"
UA = {"User-Agent": "bearcat-career-ai/1.0"}


def html_to_text(s: str) -> str:
    if not s:
        return ""
    s = html.unescape(s)  # Greenhouse double-encodes its HTML content
    return " ".join(BeautifulSoup(s, "html.parser").get_text(" ").split())


def job(source, external_id, title, company, location, url, description, posted_at=None, remote=False) -> dict:
    return {
        "source": source, "external_id": str(external_id), "title": (title or "").strip(),
        "company": (company or "").strip(), "location": (location or "").strip(), "url": url or "",
        "description": (description or "")[:12000], "posted_at": posted_at, "remote": remote,
    }


def posting_text(title: str | None, raw_html: str) -> str:
    """Strip HTML only for student roles. Everything else is filtered out by title later, and parsing
    thousands of descriptions would block the event loop and time out the other downloads."""
    return html_to_text(raw_html) if is_student_role(title or "", "either") else ""


# ── Source parsers (pure functions → unit-testable on fixtures) ─────────────
def parse_greenhouse(data: dict, company: str) -> list[dict]:
    return [
        job("greenhouse", j["id"], j.get("title"), company, (j.get("location") or {}).get("name", ""),
            j.get("absolute_url"), posting_text(j.get("title"), j.get("content", "")), j.get("updated_at"),
            "remote" in ((j.get("location") or {}).get("name", "")).lower())
        for j in data.get("jobs", [])
    ]


def parse_lever(data: list, company: str) -> list[dict]:
    out = []
    for j in data if isinstance(data, list) else []:
        cats = j.get("categories") or {}
        desc = " ".join(filter(None, [j.get("descriptionPlain"), j.get("additionalPlain")]))
        for lst in j.get("lists") or []:
            desc += f" {lst.get('text', '')}: {posting_text(j.get('text'), lst.get('content', ''))}"
        out.append(job("lever", j["id"], j.get("text"), company, cats.get("location", ""), j.get("hostedUrl"),
                       desc, str(j.get("createdAt") or ""), j.get("workplaceType") == "remote"))
    return out


def parse_ashby(data: dict, company: str) -> list[dict]:
    return [
        job("ashby", j["id"], j.get("title"), company, j.get("location", ""), j.get("jobUrl"),
            j.get("descriptionPlain") or posting_text(j.get("title"), j.get("descriptionHtml", "")), j.get("publishedAt"),
            bool(j.get("isRemote")))
        for j in data.get("jobs", []) if j.get("isListed", True)
    ]


def parse_serpapi(data: dict) -> list[dict]:
    out = []
    for j in data.get("jobs_results", []):
        url = ""
        for opt in j.get("apply_options") or []:
            url = opt.get("link") or url
            if url:
                break
        url = url or j.get("share_link", "")
        ext = j.get("detected_extensions") or {}
        out.append(job("serpapi", j.get("job_id", url)[:255], j.get("title"), j.get("company_name"), j.get("location", ""),
                       url, j.get("description", ""), ext.get("posted_at"), bool(ext.get("work_from_home"))))
    return out


# ── Fetchers ────────────────────────────────────────────────────────────────
def load_boards() -> dict:
    try:
        return yaml.safe_load(BOARDS_FILE.read_text(encoding="utf-8")) or {}
    except Exception as e:
        log.warning("Could not read %s: %s", BOARDS_FILE, e)
        return {}


async def fetch_ats(client: httpx.AsyncClient, kind: str, token: str, company: str) -> list[dict]:
    if kind == "greenhouse":
        r = await client.get(f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs", params={"content": "true"})
        r.raise_for_status()
        return parse_greenhouse(r.json(), company)
    if kind == "lever":
        r = await client.get(f"https://api.lever.co/v0/postings/{token}", params={"mode": "json"})
        r.raise_for_status()
        return parse_lever(r.json(), company)
    if kind == "ashby":
        r = await client.get(f"https://api.ashbyhq.com/posting-api/job-board/{token}")
        r.raise_for_status()
        return parse_ashby(r.json(), company)
    return []


def build_queries(prefs: Preferences, profile: StudentProfile) -> list[str]:
    roles = prefs.target_roles or ([prefs.industry] if prefs.industry else [])
    if not roles and profile.experience:
        roles = [profile.experience[0].title]
    roles = [r for r in roles if r][:3] or ["software engineering"]
    kind = {"co-op": "co-op", "internship": "intern"}.get(prefs.job_type, "intern")
    return [f"{r} {kind}" for r in roles]


async def fetch_serpapi(client: httpx.AsyncClient, query: str, location: str) -> list[dict]:
    params = {"engine": "google_jobs", "q": query, "api_key": get_settings().serpapi_key, "hl": "en"}
    if location and location.lower() != "remote":
        params["location"] = location
    r = await client.get("https://serpapi.com/search.json", params=params)
    if r.status_code >= 400:
        raise RuntimeError(f"SerpApi HTTP {r.status_code}: {r.text[:200]}")
    data = r.json()
    if data.get("error") and "hasn't returned any results" not in data["error"]:
        raise RuntimeError(f"SerpApi: {data['error']}")
    return parse_serpapi(data)


# ── Filtering & scoring ─────────────────────────────────────────────────────
def is_student_role(title: str, job_type: str) -> bool:
    t = title.lower()
    if job_type == "co-op":
        return any(k in t for k in COOP_KEYWORDS) or "intern" in t
    return any(k in t for k in INTERN_KEYWORDS)


def detect_job_type(title: str, desc: str) -> str:
    t = f"{title} {desc[:400]}".lower()
    return "co-op" if any(k in t for k in COOP_KEYWORDS) else "internship"


def location_ok(job_: dict, prefs: Preferences) -> bool:
    if not prefs.locations:
        return True
    loc = job_["location"].lower()
    if prefs.remote_ok and (job_["remote"] or "remote" in loc):
        return True
    for want in prefs.locations:
        w = want.lower().strip()
        if not w:
            continue
        if w == "remote" and (job_["remote"] or "remote" in loc):
            return True
        city = w.split(",")[0].strip()
        if city and city in loc:
            return True
        state = w.split(",")[-1].strip()
        if len(state) == 2 and re.search(rf"\b{state}\b", loc):
            return True
    return False


def normalize_title(t: str) -> str:
    t = re.sub(r"\(.*?\)|\[.*?\]", "", t.lower())
    t = re.sub(r"\b(summer|fall|spring|winter|20\d\d)\b", "", t)
    return " ".join(re.sub(r"[^a-z ]", " ", t).split())


def heuristic_score(j: dict, profile: StudentProfile, prefs: Preferences) -> dict:
    my_skills = {s.lower(): s for s in profile.skills.all()}
    jd_skills = [s for g in extract_skills(f"{j['title']} {j['description']}").values() for s in g]
    matched = [s for s in jd_skills if s.lower() in my_skills]
    missing = [s for s in jd_skills if s.lower() not in my_skills][:8]
    skill_part = 50 * (len(matched) / max(1, min(len(jd_skills), 10))) if jd_skills else 20
    skill_part = min(50, skill_part)

    title = j["title"].lower()
    role_terms = {w for r in prefs.target_roles for w in re.findall(r"[a-z]{3,}", r.lower())} - {"intern", "internship", "coop"}
    role_part = 25 * (len([w for w in role_terms if w in title]) / max(1, len(role_terms))) if role_terms else 12
    if prefs.industry and prefs.industry.lower() in f"{title} {j['description'][:2000].lower()}":
        role_part = min(25, role_part + 8)

    loc_part = 10 if prefs.locations and location_ok(j, Preferences(**{**prefs.model_dump(), "remote_ok": False})) else (6 if j["remote"] else 3)
    jt = detect_job_type(j["title"], j["description"])
    type_part = 10 if prefs.job_type in ("either", jt) else 2
    uc_part = 5 if re.search(r"cincinnati|ohio|\boh\b", j["location"].lower()) else 0
    score = round(min(100, skill_part + role_part + loc_part + type_part + uc_part))
    why = []
    if matched:
        why.append(f"You list {', '.join(matched[:5])}, which this posting asks for")
    if role_terms and role_part >= 12:
        why.append("the title lines up with your target role")
    if uc_part:
        why.append("it's in the Cincinnati/Ohio area")
    if jt == "co-op":
        why.append("it's explicitly a co-op")
    rationale = "; ".join(why) + "." if why else "General fit based on your profile."
    rationale = rationale[0].upper() + rationale[1:]
    if missing:
        rationale += f" Gaps: {', '.join(missing[:4])}."
    return {"fit_score": score, "rationale": rationale, "matched_skills": matched, "missing_skills": missing, "job_type": jt}


RANK_SYSTEM = """You are a university career advisor scoring internship fit for one student.
Score each job 0-100 on: required skills the student actually has, role alignment with their goals, seniority
(internship/co-op appropriate for their graduation term), location preference, and industry interest.
Use ONLY skills/experience present in the student profile. Rationale: 1-2 sentences, specific, second person.
Return JSON: {"scores":[{"index":int,"fit_score":int,"rationale":str,"matched_skills":[str],"missing_skills":[str]}]}"""


async def llm_rerank(jobs: list[dict], profile: StudentProfile, prefs: Preferences, emit: Emit) -> None:
    llm = get_llm()
    if not llm.available or not jobs:
        return
    brief = {
        "skills": profile.skills.all()[:60],
        "experience": [f"{e.title} @ {e.org}" for e in profile.experience][:8],
        "projects": [f"{p.name}: {p.description[:120]}" for p in profile.projects][:8],
        "education": [f"{e.degree} {e.major} {e.school} grad {e.grad_term}" for e in profile.education][:2],
        "preferences": prefs.model_dump(),
    }
    payload = [{"index": i, "title": j["title"], "company": j["company"], "location": j["location"],
                "description": j["description"][:1500]} for i, j in enumerate(jobs)]
    try:
        data = await llm.complete_json(RANK_SYSTEM, f"STUDENT:\n{dumps(brief)}\n\nJOBS:\n{dumps(payload)}", max_tokens=6000)
        for s in data.get("scores", []):
            i = s.get("index")
            if isinstance(i, int) and 0 <= i < len(jobs):
                j = jobs[i]
                j["fit_score"] = max(0, min(100, int(s.get("fit_score", j["fit_score"]))))
                j["rationale"] = s.get("rationale") or j["rationale"]
                mine = {x.lower() for x in profile.skills.all()}
                # Guard: "matched" may only contain skills the student really has.
                j["matched_skills"] = [x for x in s.get("matched_skills", []) if x.lower() in mine] or j["matched_skills"]
                j["missing_skills"] = s.get("missing_skills", j["missing_skills"])[:8]
        await emit("info", f"LLM ({llm.name}) re-ranked the top {len(jobs)} postings.")
    except Exception as e:
        await emit("warning", f"LLM ranking failed ({e}); using heuristic scores.")


async def discover_jobs(profile: StudentProfile, prefs: Preferences, *, limit: int | None, emit: Emit) -> list[dict]:
    settings = get_settings()
    all_jobs: list[dict] = []
    async with httpx.AsyncClient(timeout=httpx.Timeout(45, connect=15), headers=UA, follow_redirects=True) as client:
        tasks, labels = [], []
        if settings.serpapi_key:
            locs = prefs.locations[:2] or [""]
            for q in build_queries(prefs, profile):
                for loc in locs:
                    tasks.append(fetch_serpapi(client, q, loc))
                    labels.append(f"Google Jobs '{q}'{' in ' + loc if loc else ''}")
        else:
            await emit("warning", "SERPAPI_KEY not set — Google Jobs skipped; searching public ATS boards only.")
        boards = load_boards()
        for kind in ("greenhouse", "lever", "ashby"):
            for b in boards.get(kind) or []:
                tasks.append(fetch_ats(client, kind, str(b["token"]), b.get("company") or b["token"]))
                labels.append(f"{kind}:{b['token']}")
        await emit("info", f"Querying {len(tasks)} job sources…")
        results = await asyncio.gather(*tasks, return_exceptions=True)
    failed = []
    for label, res in zip(labels, results):
        if isinstance(res, Exception):
            failed.append(label)
            log.info("job source %s failed: %r", label, res)
        else:
            all_jobs.extend(res)
    if failed:
        await emit("warning", f"{len(failed)} source(s) failed: {', '.join(failed[:6])}{'…' if len(failed) > 6 else ''}")
    await emit("info", f"Fetched {len(all_jobs):,} postings in total.")

    seen, filtered = set(), []
    for j in all_jobs:
        if not j["title"] or not is_student_role(j["title"], prefs.job_type):
            continue
        if not location_ok(j, prefs):
            continue
        key = (j["company"].lower(), normalize_title(j["title"]), j["location"].lower()[:20])
        if key in seen:
            continue
        seen.add(key)
        filtered.append(j)
    await emit("info", f"{len(filtered)} internship/co-op postings match your type and location filters.")
    if not filtered:
        return []

    for j in filtered:
        j.update(heuristic_score(j, profile, prefs))
    filtered.sort(key=lambda j: j["fit_score"], reverse=True)
    top = filtered[:25]
    await llm_rerank(top, profile, prefs, emit)
    ranked = sorted(top, key=lambda j: j["fit_score"], reverse=True) + filtered[25:]
    if limit is None:
        return ranked
    # For short lists, keep variety: at most 2 postings per company, then backfill.
    picked, per_co = [], {}
    for j in ranked:
        c = j["company"].lower()
        if per_co.get(c, 0) < 2:
            picked.append(j)
            per_co[c] = per_co.get(c, 0) + 1
        if len(picked) == limit:
            break
    for j in ranked:
        if len(picked) >= limit:
            break
        if j not in picked:
            picked.append(j)
    return sorted(picked, key=lambda j: j["fit_score"], reverse=True)


__all__ = ["discover_jobs", "parse_greenhouse", "parse_lever", "parse_ashby", "parse_serpapi", "ALL_SKILLS"]
