"""Async agent pipeline: ingestion → background audit → job discovery → networking.

Each run persists progress + an event log on its `pipeline_runs` row; the SSE
endpoint streams that row to the UI. Step failures are logged as warnings and
the run continues wherever possible.
"""

import asyncio
import logging
import traceback
from datetime import datetime, timezone

from sqlalchemy import select

from ..db import SessionLocal
from ..models import AuditFlag, Contact, JobMatch, PipelineRun, StudentInputs, StudentProfileRow, User
from ..schemas.profile import Preferences
from .background_audit import run_audit
from .ingestion import ingest
from .job_search import discover_jobs
from .llm import get_llm
from .networking import find_contacts
from .plans import limits_for
from .readiness import readiness_score
from .search import provider_name

log = logging.getLogger(__name__)
_tasks: set[asyncio.Task] = set()

STEPS = [
    ("ingestion", "Profile ingestion", 0, 25),
    ("audit", "Background check", 25, 45),
    ("jobs", "Internship discovery", 45, 75),
    ("networking", "Networking & outreach", 75, 97),
    ("finalize", "Readiness score", 97, 100),
]


def start_pipeline(run_id: int) -> None:
    task = asyncio.create_task(_run(run_id))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


async def _run(run_id: int) -> None:
    db = SessionLocal()
    run = db.get(PipelineRun, run_id)
    lock = asyncio.Lock()

    async def emit(level: str, message: str, *, step: str | None = None, progress: int | None = None):
        async with lock:
            ev = {"ts": datetime.now(timezone.utc).isoformat(), "step": step or run.current_step, "level": level, "message": message}
            run.events = [*run.events, ev]
            if step:
                run.current_step = step
            if progress is not None:
                run.progress = progress
            db.commit()

    try:
        student = db.get(User, run.user_id)
        inputs = db.scalar(select(StudentInputs).where(StudentInputs.user_id == student.id))
        limits = limits_for(run.plan_at_run)
        prefs = Preferences(**(inputs.preferences or {}))
        run.status = "running"
        db.commit()
        llm = get_llm()
        await emit("info", f"Agent started (plan: {run.plan_at_run.upper()}, LLM: {llm.name}, search: {provider_name()}).",
                   step="ingestion", progress=2)
        if not llm.available:
            await emit("warning", llm.reason)

        # 1 ─ Ingestion
        profile, source_summary, gh = await ingest(inputs, lambda lvl, msg: emit(lvl, msg))
        prow = db.scalar(select(StudentProfileRow).where(StudentProfileRow.user_id == student.id))
        if not prow:
            prow = StudentProfileRow(user_id=student.id)
            db.add(prow)
        prow.profile_json = profile.model_dump()
        prow.source_summary = source_summary
        if profile.identity.name and student.name in ("", student.email):
            student.name = profile.identity.name
        db.commit()
        await emit("info", f"Profile built: {len(profile.experience)} roles, {len(profile.projects)} projects, "
                           f"{len(profile.skills.all())} skills.", step="audit", progress=25)

        # 2 ─ Background audit
        flags = await run_audit(profile, gh, deep=limits["deep_footprint_audit"], emit=lambda l, m: emit(l, m))
        # Carry advisor dismissals forward from earlier runs.
        dismissed = {(f.title, f.evidence): f.dismissed_by_id for f in db.scalars(
            select(AuditFlag).where(AuditFlag.user_id == student.id, AuditFlag.dismissed.is_(True)))}
        for f in flags:
            key = (f["title"], f["evidence"])
            db.add(AuditFlag(run_id=run.id, user_id=student.id, dismissed=key in dismissed,
                             dismissed_by_id=dismissed.get(key), **f))
        db.commit()
        highs = sum(1 for f in flags if f["severity"] == "HIGH")
        await emit("error" if highs else "info",
                   f"Background check: {len(flags)} flag(s), {highs} HIGH severity.", step="jobs", progress=45)

        # 3 ─ Job discovery
        jobs: list[dict] = []
        try:
            jobs = await discover_jobs(profile, prefs, limit=limits["job_matches_per_run"], emit=lambda l, m: emit(l, m))
        except Exception as e:
            await emit("warning", f"Job discovery failed: {e}")
        match_rows: list[JobMatch] = []
        for j in jobs:
            row = JobMatch(
                run_id=run.id, user_id=student.id, source=j["source"], external_id=j["external_id"], title=j["title"][:500],
                company=j["company"][:250], location=j["location"][:250], url=j["url"][:1000], description=j["description"],
                job_type=j.get("job_type", "internship"), posted_at=j.get("posted_at"), fit_score=j["fit_score"],
                rationale=j["rationale"], matched_skills=j["matched_skills"], missing_skills=j["missing_skills"],
            )
            db.add(row)
            match_rows.append(row)
        db.commit()
        cap = "" if limits["job_matches_per_run"] is None else f" (Free plan shows top {limits['job_matches_per_run']})"
        await emit("info", f"Saved {len(match_rows)} ranked matches{cap}.", step="networking", progress=75)

        # 4 ─ Networking (one entry per distinct company among top matches)
        companies: dict[str, JobMatch] = {}
        for m in match_rows:
            companies.setdefault(m.company.lower(), m)
        top_companies = list(companies.values())[: 5 if run.plan_at_run == "free" else 8]
        enrich = bool(limits["apollo_enrichment"])
        total = 0
        for idx, m in enumerate(top_companies):
            try:
                contacts = await find_contacts(m.company, m.title, prefs, profile, per_company=limits["contacts_per_company"],
                                               enrich=enrich, emit=lambda l, msg: emit(l, msg))
            except Exception as e:
                await emit("warning", f"Networking for {m.company} failed: {e}")
                continue
            for c in contacts:
                db.add(Contact(user_id=student.id, run_id=run.id, job_match_id=m.id, company=m.company, name=c["name"][:250],
                               headline=c["headline"][:500], linkedin_url=c["linkedin_url"], contact_type=c["contact_type"],
                               email=c.get("email"), email_verified=c.get("email_verified", False),
                               message=c.get("message", ""), source_query=c.get("source_query", "")))
            db.commit()
            total += len(contacts)
            await emit("info", f"{m.company}: {len(contacts)} contact(s) found.",
                       progress=75 + int(22 * (idx + 1) / max(1, len(top_companies))))
        if top_companies and total == 0:
            await emit("warning", "No public LinkedIn profiles surfaced from search for these companies. "
                                  "Try again later (search rate limits) or add TAVILY_API_KEY.")

        # 5 ─ Readiness
        prow.readiness_score = readiness_score(profile, flags, [m.fit_score for m in match_rows], bool(inputs.resume_path))
        run.status = "completed"
        run.finished_at = datetime.now(timezone.utc)
        db.commit()
        await emit("success", f"Done. Readiness score: {prow.readiness_score}/100.", step="finalize", progress=100)
    except Exception as e:
        log.error("Pipeline run %s failed: %s\n%s", run_id, e, traceback.format_exc())
        db.rollback()
        run = db.get(PipelineRun, run_id)
        run.status = "failed"
        run.error = str(e)
        run.finished_at = datetime.now(timezone.utc)
        run.events = [*run.events, {"ts": datetime.now(timezone.utc).isoformat(), "step": run.current_step,
                                    "level": "error", "message": f"Run failed: {e}"}]
        db.commit()
    finally:
        db.close()
