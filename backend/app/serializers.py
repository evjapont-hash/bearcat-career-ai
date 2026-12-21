from datetime import datetime, timezone

from .models import AuditFlag, Contact, JobMatch, PipelineRun, StudentInputs, TailoredResume, User
from .services.plans import limits_for


def utc_iso(dt: datetime | None) -> str | None:
    """SQLite drops the timezone; put UTC back so browsers show local time."""
    if dt is None:
        return None
    return (dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt).isoformat()


def user_out(u: User) -> dict:
    return {
        "id": u.id, "email": u.email, "name": u.name, "role": u.role, "plan": u.plan,
        "usage": {"resumes_generated": u.resumes_generated, "runs_this_month": u.runs_this_month, "period": u.usage_period},
        "limits": limits_for(u.plan),
        "advisor_id": u.advisor_id,
    }


def inputs_out(i: StudentInputs | None) -> dict:
    if not i:
        return {"resume_uploaded": False, "linkedin_uploaded": False, "handshake_pdf_uploaded": False, "linkedin_url": "",
                "handshake_text": "", "github_url": "", "portfolio_url": "", "preferences": {}}
    return {
        "resume_uploaded": bool(i.resume_path), "linkedin_uploaded": bool(i.linkedin_pdf_path),
        "handshake_pdf_uploaded": bool(i.handshake_pdf_path), "linkedin_url": i.linkedin_url or "",
        "handshake_text": i.handshake_text or "", "github_url": i.github_url or "", "portfolio_url": i.portfolio_url or "",
        "preferences": i.preferences or {}, "updated_at": i.updated_at,
    }


def run_out(r: PipelineRun | None) -> dict | None:
    if not r:
        return None
    return {"id": r.id, "user_id": r.user_id, "status": r.status, "current_step": r.current_step, "progress": r.progress,
            "events": r.events, "plan_at_run": r.plan_at_run, "error": r.error, "started_at": utc_iso(r.started_at),
            "finished_at": utc_iso(r.finished_at)}


def flag_out(f: AuditFlag) -> dict:
    return {"id": f.id, "category": f.category, "severity": f.severity, "title": f.title, "detail": f.detail,
            "evidence": f.evidence, "fix": f.fix, "dismissed": f.dismissed, "created_at": utc_iso(f.created_at)}


def match_out(m: JobMatch, resume: TailoredResume | None = None) -> dict:
    return {
        "id": m.id, "source": m.source, "title": m.title, "company": m.company, "location": m.location, "url": m.url,
        "description": m.description[:1500], "job_type": m.job_type, "posted_at": m.posted_at,
        "fit_score": m.advisor_score_override if m.advisor_score_override is not None else m.fit_score,
        "ai_fit_score": m.fit_score, "rationale": m.rationale, "matched_skills": m.matched_skills,
        "missing_skills": m.missing_skills, "advisor_score_override": m.advisor_score_override,
        "advisor_note": m.advisor_note, "resume_id": resume.id if resume else None,
    }


def contact_out(c: Contact) -> dict:
    return {"id": c.id, "job_match_id": c.job_match_id, "company": c.company, "name": c.name, "headline": c.headline,
            "linkedin_url": c.linkedin_url, "contact_type": c.contact_type, "email": c.email,
            "email_verified": c.email_verified, "message": c.message, "message_length": len(c.message or "")}


def resume_out(t: TailoredResume) -> dict:
    c = t.content_json or {}
    return {"id": t.id, "job_match_id": t.job_match_id, "job": c.get("job"), "method": c.get("method"),
            "guardrail": c.get("guardrail"), "render": c.get("render"), "created_at": utc_iso(t.created_at),
            "pdf_url": f"/api/resumes/{t.id}/pdf"}
