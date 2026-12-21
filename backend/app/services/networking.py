"""Networking & Outreach — X-ray search for real people at matched companies and
draft <300-char LinkedIn connection notes."""

import asyncio
import logging
import re
from collections.abc import Awaitable, Callable

import httpx

from ..config import get_settings
from ..schemas.profile import Preferences, StudentProfile
from .llm import dumps, get_llm
from .search import SearchError, web_search

log = logging.getLogger(__name__)
Emit = Callable[[str, str], Awaitable[None]]
LINKEDIN_LIMIT = 300
PROFILE_URL_RE = re.compile(r"https?://(?:[a-z]{2,3}\.)?linkedin\.com/in/[A-Za-z0-9\-_%]+/?", re.I)


def build_xray_queries(company: str, role: str) -> list[tuple[str, str]]:
    c = company.replace('"', "")
    role = role.replace('"', "") or "engineering"
    return [
        ("uc_alumni", f'site:linkedin.com/in "{c}" "University of Cincinnati"'),
        ("recruiter", f'site:linkedin.com/in "{c}" ("university recruiter" OR "campus recruiter" OR "talent acquisition" OR recruiter)'),
        ("hiring_manager", f'site:linkedin.com/in "{c}" "{role}" (manager OR lead OR director)'),
    ]


def parse_linkedin_result(title: str, url: str, snippet: str, company: str) -> dict | None:
    """Parse titles like 'Jane Doe - Software Engineer - Acme | LinkedIn'."""
    m = PROFILE_URL_RE.search(url or "")
    if not m:
        return None
    clean = re.sub(r"\s*[|｜]\s*LinkedIn.*$", "", title or "").strip()
    parts = [p.strip() for p in re.split(r"\s+[-–—]\s+", clean) if p.strip()]
    if not parts:
        return None
    name = re.sub(r"[,(].*$", "", parts[0]).strip()
    # Reject non-person titles ("Jobs at X", "Top 10…").
    if not (1 <= len(name.split()) <= 4) or re.search(r"\b(jobs?|hiring|careers?|profiles?|top \d+)\b", name, re.I):
        return None
    # Search engines sometimes splice several profiles into one title ("…Jane Roe - Talent").
    headline = re.split(r"\s*(?:\.\.\.|…)\s*", " - ".join(parts[1:]))[0].strip(" -|")
    blob = f"{headline} {snippet}".lower()
    co = company.lower()
    co_short = co.split()[0] if co else ""
    if co and co not in blob and co_short not in blob:
        return None  # result is not clearly tied to this company
    return {"name": name, "headline": headline[:300] or snippet[:200], "linkedin_url": m.group(0).split("?")[0], "snippet": snippet[:500]}


def classify(contact: dict, hinted: str) -> str:
    blob = f"{contact['headline']} {contact.get('snippet', '')}".lower()
    if "university of cincinnati" in blob or re.search(r"\buc\b|bearcat", blob):
        return "uc_alumni"
    if re.search(r"recruit|talent|university relations|campus", blob):
        return "recruiter"
    if re.search(r"manager|director|lead|head of|vp\b", blob):
        return "hiring_manager"
    return hinted if hinted != "uc_alumni" else "other"


PRIORITY = {"uc_alumni": 0, "recruiter": 1, "hiring_manager": 2, "other": 3}


def trim_message(msg: str, limit: int = LINKEDIN_LIMIT) -> str:
    msg = " ".join(msg.split()).strip().strip('"')
    if len(msg) <= limit:
        return msg
    cut = msg[: limit - 1]
    cut = cut[: cut.rfind(" ")] if " " in cut else cut
    return cut.rstrip(",;:-") + "…"


def _student_hooks(profile: StudentProfile) -> dict:
    proj = next((p for p in profile.projects if p.source != "github" or p.description), None)
    edu = profile.education[0] if profile.education else None
    return {
        "first_name": (profile.identity.name.split() or [""])[0],
        "major": edu.major if edu else "",
        "project": proj.name if proj else "",
        "project_desc": (proj.description or (proj.bullets[0] if proj and proj.bullets else ""))[:140] if proj else "",
        "recent_role": f"{profile.experience[0].title} at {profile.experience[0].org}" if profile.experience else "",
    }


def template_message(contact: dict, company: str, job_title: str, profile: StudentProfile) -> str:
    h = _student_hooks(profile)
    first = contact["name"].split()[0]
    major = h["major"] if h["major"] and len(h["major"]) < 40 and not re.search(r"bachelor|master", h["major"], re.I) else ""
    me = f"I'm {h['first_name']}, a UC {major + ' ' if major else ''}student".replace("I'm , ", "I'm ")
    if contact["contact_type"] == "uc_alumni":
        opener = f"Hi {first}, fellow Bearcat here! {me}."
    elif contact["contact_type"] == "recruiter":
        opener = f"Hi {first}, {me} applying to {company}'s {job_title}."
    else:
        opener = f"Hi {first}, {me} interested in {company}'s {job_title}."
    hook = f" I built {h['project']}" if h["project"] else (f" I've worked as {h['recent_role']}" if h["recent_role"] else "")
    ask = " and would love to hear about your path at " + company + "." if contact["contact_type"] == "uc_alumni" else \
          " and would value a quick connect to learn about the team."
    return trim_message(f"{opener}{hook}{ask if hook else ' Would love to connect and learn about the team.'}")


MSG_SYSTEM = f"""You write LinkedIn connection-request notes for a University of Cincinnati student.
Hard rules: under {LINKEDIN_LIMIT} characters each; warm, specific, no flattery clichés, no emojis, no asking for a job.
Reference a shared UC tie when the contact is UC alumni, and one REAL project or role from the student data
(never invent anything). Return JSON: {{"messages":[{{"index":int,"message":str}}]}}"""


async def write_messages(contacts: list[dict], company: str, job_title: str, profile: StudentProfile) -> None:
    for c in contacts:
        c["message"] = template_message(c, company, job_title, profile)
    llm = get_llm()
    if not llm.available or not contacts:
        return
    student = {
        "name": profile.identity.name,
        "education": [f"{e.degree} {e.major} @ {e.school}" for e in profile.education][:1],
        "projects": [f"{p.name}: {p.description[:150]}" for p in profile.projects][:4],
        "experience": [f"{e.title} @ {e.org}" for e in profile.experience][:3],
    }
    people = [{"index": i, "name": c["name"], "headline": c["headline"], "type": c["contact_type"]} for i, c in enumerate(contacts)]
    try:
        data = await llm.complete_json(MSG_SYSTEM, f"Company: {company}\nTarget role: {job_title}\nStudent: {dumps(student)}\nContacts: {dumps(people)}")
        for m in data.get("messages", []):
            i = m.get("index")
            if isinstance(i, int) and 0 <= i < len(contacts) and m.get("message"):
                contacts[i]["message"] = trim_message(m["message"])
    except Exception as e:
        log.info("LLM outreach failed for %s: %s", company, e)


async def apollo_enrich(contact: dict, company: str) -> None:
    key = get_settings().apollo_api_key
    if not key:
        return
    parts = contact["name"].split()
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.post(
                "https://api.apollo.io/api/v1/people/match",
                headers={"x-api-key": key, "Content-Type": "application/json", "Cache-Control": "no-cache"},
                json={"first_name": parts[0], "last_name": parts[-1], "organization_name": company,
                      "linkedin_url": contact["linkedin_url"], "reveal_personal_emails": False},
            )
        if r.status_code < 400:
            person = (r.json() or {}).get("person") or {}
            if person.get("email") and person.get("email_status") == "verified":
                contact["email"], contact["email_verified"] = person["email"], True
    except Exception as e:
        log.info("Apollo enrichment failed: %s", e)


async def find_contacts(
    company: str, job_title: str, prefs: Preferences, profile: StudentProfile,
    *, per_company: int, enrich: bool, emit: Emit,
) -> list[dict]:
    role = (prefs.target_roles[0] if prefs.target_roles else re.sub(r"(?i)\b(intern(ship)?|co-?op)\b.*", "", job_title)).strip()
    found: dict[str, dict] = {}
    for hint, q in build_xray_queries(company, role):
        try:
            results = await web_search(q, max_results=10)
        except SearchError as e:
            await emit("warning", str(e))
            break
        for r in results:
            p = parse_linkedin_result(r.title, r.url, r.snippet, company)
            if p and p["linkedin_url"] not in found:
                p["contact_type"] = classify(p, hint)
                p["source_query"] = q
                found[p["linkedin_url"]] = p
        if len(found) >= per_company * 2:
            break
        await asyncio.sleep(0.4)
    contacts = sorted(found.values(), key=lambda c: PRIORITY.get(c["contact_type"], 9))[:per_company]
    for c in contacts:
        c.setdefault("email", None)
        c.setdefault("email_verified", False)
    if enrich:
        await asyncio.gather(*(apollo_enrich(c, company) for c in contacts))
    await write_messages(contacts, company, job_title, profile)
    return contacts
