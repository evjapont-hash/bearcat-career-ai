"""Employer Background Check & Red-Flag Audit.

Simulates what a recruiter checks before an interview and returns flags with
severity (HIGH / MEDIUM / LOW) and concrete fix instructions.
"""

import asyncio
import logging
import re
from collections.abc import Awaitable, Callable

from ..data.wordlists import PROFANITY, RISKY_CONTENT_TERMS, UNPROFESSIONAL_EMAIL_TERMS
from ..schemas.profile import StudentProfile
from .llm import dumps, get_llm
from .parsers.dates import months_apart, parse_point
from .search import SearchError, web_search

log = logging.getLogger(__name__)
Emit = Callable[[str, str], Awaitable[None]]

# ── Secret detection ─────────────────────────────────────────────────────────
SECRET_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("AWS access key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("GitHub token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36,}\b|\bgithub_pat_[A-Za-z0-9_]{60,}\b")),
    ("OpenAI-style API key", re.compile(r"\bsk-(?:proj-|ant-)?[A-Za-z0-9_\-]{20,}\b")),
    ("Stripe live secret key", re.compile(r"\b(?:sk|rk)_live_[A-Za-z0-9]{20,}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("Slack token", re.compile(r"\bxox[abposr]-[A-Za-z0-9\-]{10,}\b")),
    ("Private key block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY-----")),
    ("Generic credential assignment", re.compile(
        r"(?i)\b(?:api[_-]?key|secret[_-]?key|access[_-]?token|client[_-]?secret|password|passwd)\b\s*[:=]\s*['\"]([^'\"\s]{12,})['\"]")),
]
PLACEHOLDER_RE = re.compile(r"(?i)your|example|xxxx|placeholder|changeme|<|\$\{|process\.env|os\.environ|dummy|test", re.I)
SENSITIVE_FILES = re.compile(
    r"(?i)(^|/)(\.env(\.local|\.prod(uction)?)?|credentials\.json|service[-_]account.*\.json|id_rsa|id_ed25519|\.pem|secrets?\.(ya?ml|json)|\.npmrc|\.pypirc|\.aws/credentials)$"
)


def mask_secret(s: str) -> str:
    s = s.strip()
    if len(s) <= 8:
        return "****"
    return f"{s[:4]}…{'*' * 6}…{s[-2:]}"


def scan_secrets(text: str) -> list[tuple[str, str]]:
    """Return [(kind, masked_value)] for likely real secrets in text."""
    hits: list[tuple[str, str]] = []
    for kind, pat in SECRET_PATTERNS:
        for m in pat.finditer(text):
            val = m.group(1) if m.groups() and m.group(1) else m.group(0)
            if kind == "Generic credential assignment" and PLACEHOLDER_RE.search(val):
                continue
            hits.append((kind, mask_secret(val)))
    return hits


def find_profanity(text: str) -> list[str]:
    words = set(re.findall(r"[a-z]+", text.lower()))
    return sorted(w for w in PROFANITY if w in words)


def _flag(category, severity, title, detail="", evidence="", fix=""):
    return {"category": category, "severity": severity, "title": title, "detail": detail, "evidence": evidence, "fix": fix}


# ── Consistency & professionalism ───────────────────────────────────────────
def check_email(emails: list[str]) -> list[dict]:
    flags = []
    for e in emails:
        local = e.split("@")[0].lower()
        bad = [t for t in UNPROFESSIONAL_EMAIL_TERMS if t in local]
        if bad or find_profanity(local.replace(".", " ").replace("_", " ")):
            flags.append(_flag(
                "professionalism", "MEDIUM", "Unprofessional email address",
                f"'{e}' may read as unprofessional to recruiters.", e,
                "Use your UC email (…@mail.uc.edu) or a firstname.lastname address on every application.",
            ))
        elif re.search(r"\d{4,}", local):
            flags.append(_flag(
                "professionalism", "LOW", "Email address contains long number string",
                f"'{e}' is harder to remember and can look auto-generated.", e,
                "Consider a firstname.lastname@ address or your @mail.uc.edu email.",
            ))
    return flags


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", (s or "").lower()).strip()


def _similar(a: str, b: str) -> bool:
    a, b = _norm(a), _norm(b)
    if not a or not b:
        return True
    if a in b or b in a:
        return True
    ta, tb = set(a.split()), set(b.split())
    return len(ta & tb) / max(1, min(len(ta), len(tb))) >= 0.5


def check_consistency(profile: StudentProfile) -> list[dict]:
    flags: list[dict] = []
    res, li = profile.by_source.get("resume"), profile.by_source.get("linkedin")
    if res and li:
        li_exp = li.get("experience") or []
        for r in res.get("experience") or []:
            org = r.get("org") or ""
            match = next((l for l in li_exp if org and _similar(org, l.get("org", ""))), None)
            if not match:
                if org:
                    flags.append(_flag(
                        "consistency", "LOW", f"'{org}' is on your resume but not LinkedIn",
                        "Recruiters often compare the two; missing roles raise questions.",
                        f"Resume: {r.get('title', '')} @ {org}",
                        f"Add the {org} role to your LinkedIn Experience section with matching dates.",
                    ))
                continue
            if not _similar(r.get("title", ""), match.get("title", "")):
                flags.append(_flag(
                    "consistency", "MEDIUM", f"Job title mismatch at {org}",
                    "Your resume and LinkedIn list different titles for the same role.",
                    f"Resume: '{r.get('title')}' vs LinkedIn: '{match.get('title')}'",
                    "Use the exact official title in both places (check your offer letter).",
                ))
            for field in ("start", "end"):
                a, b = r.get(field) or "", match.get(field) or ""
                if not a or not b:
                    continue
                if (parse_point(a) is None) != (parse_point(b) is None):
                    flags.append(_flag(
                        "consistency", "MEDIUM", f"Conflicting {field} date at {org}",
                        "One source says the role is current and the other says it ended.",
                        f"Resume: {a} vs LinkedIn: {b}", "Update whichever source is out of date.",
                    ))
                    continue
                gap = months_apart(a, b)
                if gap is not None and gap > 2:
                    flags.append(_flag(
                        "consistency", "MEDIUM" if gap <= 6 else "HIGH", f"Conflicting {field} date at {org}",
                        f"Dates differ by about {gap} months — this can look like embellishment.",
                        f"Resume: {a} vs LinkedIn: {b}", "Make the dates identical on your resume and LinkedIn.",
                    ))
        # GPA / graduation
        r_edu, l_edu = (res.get("education") or [{}])[0], (li.get("education") or [{}])[0]
        if r_edu.get("gpa") and l_edu.get("gpa") and r_edu["gpa"] != l_edu["gpa"]:
            flags.append(_flag(
                "consistency", "HIGH", "GPA differs between resume and LinkedIn",
                "GPA discrepancies are a common reason offers get rescinded after verification.",
                f"Resume: {r_edu['gpa']} vs LinkedIn: {l_edu['gpa']}",
                "Use your official GPA from Catalyst (rounded the same way) everywhere.",
            ))
        rg, lg = r_edu.get("grad_term") or r_edu.get("end"), l_edu.get("grad_term") or l_edu.get("end")
        if rg and lg:
            gap = months_apart(rg, lg)
            if gap is not None and gap >= 4:
                flags.append(_flag(
                    "consistency", "MEDIUM", "Graduation date differs between resume and LinkedIn",
                    "Employers screen co-op/internship eligibility by graduation date.",
                    f"Resume: {rg} vs LinkedIn: {lg}", "Use your expected graduation term consistently.",
                ))
        rn, ln_ = (res.get("identity") or {}).get("name"), (li.get("identity") or {}).get("name")
        if rn and ln_ and not _similar(rn, ln_):
            flags.append(_flag(
                "consistency", "LOW", "Name differs between resume and LinkedIn",
                "Recruiters may not connect the two profiles.", f"Resume: {rn} vs LinkedIn: {ln_}",
                "Use the same professional name (a preferred name is fine — just use it on both).",
            ))
    elif not li:
        flags.append(_flag(
            "consistency", "LOW", "No LinkedIn export provided",
            "Recruiters almost always look you up on LinkedIn; we couldn't cross-check it.", "",
            "On LinkedIn: Me → View profile → More → Save to PDF, then upload it here.",
        ))
    if not profile.raw_sources.get("resume"):
        flags.append(_flag("consistency", "MEDIUM", "No resume uploaded", "", "", "Upload a PDF resume to unlock matching and tailoring."))

    flags += check_email(profile.identity.emails)

    if not any(re.search(r"cincinnati|\buc\b", f"{e.school} {e.degree}", re.I) for e in profile.education) and profile.education:
        flags.append(_flag(
            "consistency", "LOW", "University of Cincinnati not found in Education",
            "UC co-op employers filter for UC students; make it obvious.", "",
            "List 'University of Cincinnati' with your college, degree and expected graduation.",
        ))
    if profile.portfolio:
        if not profile.portfolio.reachable:
            flags.append(_flag(
                "professionalism", "HIGH", "Portfolio website is down",
                "A dead portfolio link on a resume is one of the first things a recruiter notices.",
                profile.portfolio.url, "Fix hosting (GitHub Pages/Vercel/Netlify are free) or remove the link.",
            ))
        elif profile.portfolio.links_broken:
            flags.append(_flag(
                "professionalism", "MEDIUM", f"{len(profile.portfolio.links_broken)} broken link(s) on your portfolio",
                "Broken project or demo links suggest unmaintained work.", "\n".join(profile.portfolio.links_broken[:8]),
                "Update or remove each broken link.",
            ))
    return flags


# ── GitHub hygiene ──────────────────────────────────────────────────────────
def check_github(gh: dict) -> list[dict]:
    if not gh:
        return []
    flags: list[dict] = []
    user = gh.get("username", "")
    if find_profanity(re.sub(r"[_\-\d]", " ", user)) or any(t in user.lower() for t in UNPROFESSIONAL_EMAIL_TERMS[:12]):
        flags.append(_flag("github", "MEDIUM", "Unprofessional GitHub username", "", user,
                           "Rename your account (Settings → Account → Change username); GitHub redirects old links."))
    if gh.get("bio") and find_profanity(gh["bio"]):
        flags.append(_flag("github", "MEDIUM", "Profanity in GitHub bio", "", gh["bio"][:200],
                           "Rewrite your bio: school, major, interests and what you're building."))
    if not gh.get("bio"):
        flags.append(_flag("github", "LOW", "Empty GitHub bio", "Recruiters skim your bio first.", "",
                           "Add a one-line bio, e.g. 'CS @ University of Cincinnati · building X'."))

    for repo in gh.get("repos", []):
        name = repo["name"]
        for kind, masked in scan_secrets(repo.get("readme", "")):
            flags.append(_flag("github", "HIGH", f"Possible {kind} exposed in {name}/README",
                               "Committed secrets are a serious security red flag and can be abused within minutes.",
                               f"{repo['url']} — {masked}",
                               "Revoke/rotate the key NOW at the provider, then remove it from history "
                               "(git filter-repo or BFG) and add the file to .gitignore."))
        for msg in repo.get("commit_messages", []):
            for kind, masked in scan_secrets(msg):
                flags.append(_flag("github", "HIGH", f"Possible {kind} in a commit message in {name}", "",
                                   f"{repo['url']}/commits — {masked}", "Rotate the credential and rewrite that commit message."))
        sensitive = [p for p in repo.get("paths", []) if SENSITIVE_FILES.search(p) and not p.endswith((".example", ".sample", ".template"))]
        if sensitive:
            flags.append(_flag("github", "HIGH", f"Sensitive file(s) committed to {name}",
                               "Files like .env or private keys usually contain credentials.",
                               f"{repo['url']} — " + ", ".join(sensitive[:6]),
                               "Rotate any credentials inside, delete the file from git history, and add it to .gitignore."))
        prof_msgs = [m for m in repo.get("commit_messages", []) if find_profanity(m)]
        if prof_msgs:
            flags.append(_flag("github", "MEDIUM", f"Profanity in commit messages in {name}",
                               f"{len(prof_msgs)} recent commit message(s) contain profanity.",
                               prof_msgs[0][:140].split("\n")[0],
                               "Rewrite with `git rebase -i` + force-push, or make the repo private."))
        if repo.get("readme") and find_profanity(repo["readme"]):
            flags.append(_flag("github", "MEDIUM", f"Profanity in {name} README", "",
                               ", ".join(find_profanity(repo["readme"])[:5]), "Clean up the README wording."))
        if repo.get("pinned") or gh.get("pinned_source") == "top_repos":
            if repo.get("size", 0) == 0:
                flags.append(_flag("github", "MEDIUM" if repo.get("pinned") else "LOW",
                                   f"{'Pinned' if repo.get('pinned') else 'Visible'} repo '{name}' is empty", "",
                                   repo["url"], "Unpin/delete empty repos; pin 3–6 finished projects instead."))
            elif repo.get("pinned") and not repo.get("readme"):
                flags.append(_flag("github", "LOW", f"Pinned repo '{name}' has no README", "",
                                   repo["url"], "Add a README: what it does, screenshot, tech stack, how to run."))
    if gh.get("repos") and all(r.get("fork") for r in gh["repos"]):
        flags.append(_flag("github", "LOW", "Only forked repositories", "Recruiters look for original work.", "",
                           "Publish at least one original project with a clear README."))
    return flags


# ── Deep digital footprint (Pro) ────────────────────────────────────────────
FOOTPRINT_SYSTEM = """You are a careful recruiter doing a pre-interview online background check on a university student.
For each search result decide: is it plausibly about THIS student (same name AND a matching signal like
University of Cincinnati, their GitHub handle, or their city)? If so, is it something a recruiter would see as a risk?
Only flag genuinely concerning content (unprofessional posts, controversies, misconduct, offensive content, leaked
personal data). Do not flag neutral or positive content. Return JSON: {"flags":[{"index":int,"severity":"HIGH|MEDIUM|LOW",
"title":str,"reason":str,"fix":str}]}"""


async def check_digital_footprint(profile: StudentProfile, gh: dict, emit: Emit) -> list[dict]:
    name = profile.identity.name.strip()
    queries = []
    if name:
        queries.append(f'"{name}" "University of Cincinnati"')
        queries.append(f'"{name}" Cincinnati')
    if gh.get("username"):
        queries.append(f'"{gh["username"]}" -site:github.com')
    for e in profile.identity.emails[:2]:
        local = e.split("@")[0]
        if len(local) >= 5:
            queries.append(f'"{local}"')
    if not queries:
        await emit("warning", "Footprint audit skipped: no name, GitHub handle or email to search.")
        return []

    results = []
    for q in queries:
        try:
            for r in await web_search(q, max_results=8):
                if r.url and r.url not in {x["url"] for x in results}:
                    results.append({"query": q, "title": r.title, "url": r.url, "snippet": r.snippet[:400]})
        except SearchError as e:
            await emit("warning", str(e))
            break
        await asyncio.sleep(0.5)
    await emit("info", f"Footprint audit reviewed {len(results)} public search results.")
    if not results:
        return []

    flags: list[dict] = []
    llm = get_llm()
    if llm.available:
        try:
            data = await llm.complete_json(
                FOOTPRINT_SYSTEM,
                f"Student: {name}; GitHub: {gh.get('username', '')}; emails: {profile.identity.emails}\n"
                f"Results:\n{dumps([{**r, 'index': i} for i, r in enumerate(results)])}",
            )
            for f in data.get("flags", []):
                i = f.get("index")
                if isinstance(i, int) and 0 <= i < len(results):
                    sev = f.get("severity", "LOW").upper()
                    flags.append(_flag("digital_footprint", sev if sev in ("HIGH", "MEDIUM", "LOW") else "LOW",
                                       f.get("title") or "Public content worth reviewing", f.get("reason", ""),
                                       results[i]["url"], f.get("fix") or "Review the content; remove or privatize it if you can."))
            return flags
        except Exception as e:
            await emit("warning", f"LLM footprint triage failed ({e}); using keyword triage.")
    last = name.split()[-1].lower() if name else ""
    for r in results:
        blob = f"{r['title']} {r['snippet']}".lower()
        hits = [t for t in RISKY_CONTENT_TERMS if re.search(rf"\b{re.escape(t)}\b", blob)] + find_profanity(blob)
        if hits and (not last or last in blob):
            flags.append(_flag("digital_footprint", "MEDIUM", "Public search result needs a human review",
                               f"Contains: {', '.join(sorted(set(hits))[:5])}. It may not be about you — check it.",
                               r["url"], "If it's you, remove/privatize the content or prepare a brief, honest explanation."))
    return flags


async def run_audit(profile: StudentProfile, gh: dict, *, deep: bool, emit: Emit) -> list[dict]:
    flags = check_consistency(profile)
    await emit("info", f"Consistency & professionalism checks: {len(flags)} finding(s).")
    gflags = check_github(gh)
    if gh:
        await emit("info", f"GitHub hygiene scan: {len(gflags)} finding(s).")
    flags += gflags
    if deep:
        flags += await check_digital_footprint(profile, gh, emit)
    else:
        await emit("info", "Deep digital-footprint audit is a Pro feature — skipped on Free.")
    order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    # De-duplicate identical titles.
    seen, out = set(), []
    for f in sorted(flags, key=lambda f: order.get(f["severity"], 3)):
        k = (f["title"], f["evidence"])
        if k not in seen:
            seen.add(k)
            out.append(f)
    return out
