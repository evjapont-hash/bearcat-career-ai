"""Profile Ingestion — merge Resume, LinkedIn PDF, Handshake, GitHub and Portfolio
into one structured StudentProfile."""

import asyncio
import logging
from collections.abc import Awaitable, Callable

from ..models import StudentInputs
from ..schemas.profile import (
    Education, Experience, GitHubInfo, GitHubRepo, HandshakeInfo, Identity, PortfolioInfo, Project,
    Skills, StudentProfile,
)
from .llm import LLMError, dumps, get_llm
from .parsers.github import GitHubError, fetch_github
from .parsers.heuristic import extract_skills, parse_handshake_text, parse_linkedin_text, parse_resume_text
from .parsers.pdf_text import extract_pdf_text
from .parsers.portfolio import scrape_portfolio

log = logging.getLogger(__name__)
Emit = Callable[[str, str], Awaitable[None]]  # (level, message)

STRUCTURE_SYSTEM = """You convert raw career documents into JSON. Extract ONLY facts that appear in the text.
Never invent employers, titles, dates, metrics, GPAs or skills. Keep bullet text verbatim (fix only broken line wraps).
Return JSON with keys:
identity{name,emails[],phone,location,links[]}, summary, education[{school,degree,major,gpa,grad_term,start,end}],
experience[{title,org,location,start,end,bullets[]}], projects[{name,description,bullets[],tech[],url}],
skills{languages[],frameworks[],tools[],other[]}, certifications[].
Use "" or [] for anything missing. Dates as written in the source (e.g. "Aug 2023", "Present")."""


async def _structure(text: str, source: str, fallback: dict) -> tuple[dict, str]:
    """LLM-structure a document; fall back to the heuristic parse on any failure."""
    llm = get_llm()
    if not llm.available or not text.strip():
        return fallback, "heuristic"
    try:
        data = await llm.complete_json(STRUCTURE_SYSTEM, f"SOURCE: {source}\n\n{text[:24000]}")
        if not isinstance(data, dict):
            raise LLMError("not an object")
        # Ensure stable ids for guardrail references.
        for i, e in enumerate(data.get("experience") or []):
            e["id"], e["source"] = f"{source[:2]}exp{i}", source
        for i, p in enumerate(data.get("projects") or []):
            p["id"], p["source"] = f"{source[:2]}proj{i}", source
        # Union LLM skills with vocabulary hits so nothing parseable is lost.
        sk = data.get("skills") or {}
        for k, v in fallback.get("skills", {}).items():
            sk[k] = sorted(set(sk.get(k) or []) | set(v))
        data["skills"] = sk
        return data, llm.name
    except Exception as e:
        log.warning("LLM structuring failed for %s: %s", source, e)
        return fallback, "heuristic"


def _uniq(items):
    seen, out = set(), []
    for x in items:
        k = str(x).strip().lower()
        if k and k not in seen:
            seen.add(k)
            out.append(x)
    return out


def merge_sources(parts: dict[str, dict]) -> StudentProfile:
    """Resume is the primary content source; LinkedIn fills gaps. All parses are kept in by_source."""
    resume, linkedin = parts.get("resume") or {}, parts.get("linkedin") or {}
    primary = resume or linkedin
    ident_r, ident_l = resume.get("identity", {}), linkedin.get("identity", {})
    identity = Identity(
        name=ident_r.get("name") or ident_l.get("name") or "",
        emails=_uniq([*ident_r.get("emails", []), *ident_l.get("emails", [])]),
        phone=ident_r.get("phone") or "",
        location=ident_r.get("location") or ident_l.get("location") or "",
        links=_uniq([*ident_r.get("links", []), *ident_l.get("links", [])]),
    )

    def mk(model, rows):
        out = []
        for r in rows or []:
            try:
                out.append(model(**{k: v for k, v in r.items() if k in model.model_fields}))
            except Exception:
                continue
        return out

    experience = mk(Experience, primary.get("experience"))
    if resume and linkedin:
        # Add LinkedIn roles absent from the resume (matched by org name).
        have = {e.org.lower()[:12] for e in experience if e.org}
        for e in mk(Experience, linkedin.get("experience")):
            if e.org and e.org.lower()[:12] not in have:
                experience.append(e)
    education = mk(Education, primary.get("education")) or mk(Education, linkedin.get("education"))
    projects = mk(Project, resume.get("projects")) + mk(Project, linkedin.get("projects"))

    skills = Skills()
    for src in parts.values():
        sk = src.get("skills") or {}
        for k in ("languages", "frameworks", "tools", "other"):
            setattr(skills, k, _uniq([*getattr(skills, k), *(sk.get(k) or [])]))

    return StudentProfile(
        identity=identity,
        summary=resume.get("summary") or linkedin.get("summary") or "",
        education=education,
        experience=experience,
        projects=projects,
        skills=skills,
        certifications=_uniq([*resume.get("certifications", []), *linkedin.get("certifications", [])]),
        by_source={k: v for k, v in parts.items() if k in ("resume", "linkedin")},
    )


async def ingest(inputs: StudentInputs, emit: Emit) -> tuple[StudentProfile, dict, dict]:
    """Returns (profile, source_summary, raw_github) — raw GitHub data feeds the audit."""
    summary: dict[str, dict] = {}
    parts: dict[str, dict] = {}
    raw: dict[str, str] = {}

    async def do_pdf(key: str, path: str | None, columns: bool):
        if not path:
            return
        try:
            text = await asyncio.to_thread(extract_pdf_text, path, detect_columns=columns)
            if not text.strip():
                summary[key] = {"ok": False, "message": "No text found — is the PDF a scanned image?"}
                return
            raw[key] = text
            fallback = parse_linkedin_text(text) if key == "linkedin" else parse_resume_text(text)
            parsed, method = await _structure(text, key, fallback)
            if key == "linkedin":
                parsed.setdefault("headline", fallback.get("headline", ""))
            parts[key] = parsed
            summary[key] = {"ok": True, "method": method, "chars": len(text)}
            await emit("info", f"Parsed {key} PDF ({len(text):,} chars, {method}).")
        except Exception as e:
            summary[key] = {"ok": False, "message": str(e)}
            await emit("warning", f"Could not parse {key} PDF: {e}")

    await do_pdf("resume", inputs.resume_path, False)
    await do_pdf("linkedin", inputs.linkedin_pdf_path, True)

    # Handshake: pasted text and/or PDF export.
    hs_text = inputs.handshake_text or ""
    if inputs.handshake_pdf_path:
        try:
            hs_text += "\n" + await asyncio.to_thread(extract_pdf_text, inputs.handshake_pdf_path)
        except Exception as e:
            await emit("warning", f"Could not read Handshake PDF: {e}")
    handshake = None
    if hs_text.strip():
        hs = parse_handshake_text(hs_text)
        raw["handshake"] = hs_text[:20000]
        parts["handshake"] = {"skills": hs["skills"]}
        handshake = HandshakeInfo(saved_jobs=hs["saved_jobs"], interests=hs["interests"])
        summary["handshake"] = {"ok": True, "saved_jobs": len(hs["saved_jobs"])}
        await emit("info", f"Read Handshake text ({len(hs['saved_jobs'])} job lines).")

    async def do_github():
        if not inputs.github_url:
            return None
        try:
            gh = await fetch_github(inputs.github_url)
            summary["github"] = {"ok": True, "repos": len(gh["repos"])}
            await emit("info", f"Fetched GitHub @{gh['username']} ({len(gh['repos'])} repos scanned).")
            return gh
        except (GitHubError, Exception) as e:
            summary["github"] = {"ok": False, "message": str(e)}
            await emit("warning", f"GitHub: {e}")
            return None

    async def do_portfolio():
        if not inputs.portfolio_url:
            return None
        try:
            pf = await scrape_portfolio(inputs.portfolio_url)
            summary["portfolio"] = {"ok": pf["reachable"], "broken_links": len(pf["links_broken"])}
            await emit("info" if pf["reachable"] else "warning",
                       f"Portfolio {'scraped' if pf['reachable'] else 'unreachable'}: {pf['url']}")
            return pf
        except Exception as e:
            summary["portfolio"] = {"ok": False, "message": str(e)}
            await emit("warning", f"Portfolio: {e}")
            return None

    gh, pf = await asyncio.gather(do_github(), do_portfolio())

    if gh:
        # Repo languages/topics/READMEs are real evidence of skills.
        corpus = " ".join([r["language"] for r in gh["repos"]] + [" ".join(r["topics"]) for r in gh["repos"]]
                          + [r["description"] for r in gh["repos"]] + [r["readme"][:3000] for r in gh["repos"]])
        parts["github"] = {"skills": extract_skills(corpus)}
        raw["github"] = "\n".join(f"{r['name']}: {r['description']}\n{r['readme'][:2000]}" for r in gh["repos"])
    if pf and pf.get("text"):
        parts["portfolio"] = {"skills": extract_skills(pf["text"])}
        raw["portfolio"] = pf["text"]

    if not parts.get("resume") and not parts.get("linkedin"):
        await emit("warning", "No resume or LinkedIn PDF parsed — matching quality will be limited.")

    profile = merge_sources(parts)
    profile.raw_sources = raw
    profile.handshake = handshake

    if gh:
        profile.github = GitHubInfo(
            username=gh["username"], name=gh["name"], bio=gh["bio"], url=gh["url"], public_repos=gh["public_repos"],
            repos=[GitHubRepo(name=r["name"], description=r["description"], language=r["language"], stars=r["stars"],
                              fork=r["fork"], size=r["size"], url=r["url"], topics=r["topics"], pinned=r["pinned"],
                              readme_excerpt=r["readme"][:600]) for r in gh["repos"]],
        )
        # GitHub repos with READMEs count as projects if the resume has none listed for them.
        known = {p.name.lower() for p in profile.projects}
        for r in gh["repos"]:
            if not r["fork"] and r["size"] > 0 and r["name"].lower() not in known and (r["description"] or r["readme"]):
                profile.projects.append(Project(
                    id=f"gh-{r['name']}", name=r["name"], description=r["description"],
                    tech=[t for t in [r["language"], *r["topics"]] if t], url=r["url"], source="github",
                ))
    if pf:
        profile.portfolio = PortfolioInfo(
            url=pf["url"], title=pf.get("title", ""), text_excerpt=pf.get("text", "")[:1500],
            links_ok=pf.get("links_ok", []), links_broken=pf.get("links_broken", []), reachable=pf.get("reachable", False),
        )
    return profile, summary, gh or {}


__all__ = ["ingest", "merge_sources", "dumps"]
