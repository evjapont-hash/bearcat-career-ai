from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .models import AuditFlag, Contact, JobMatch, PipelineRun, StudentInputs, StudentProfileRow, TailoredResume, User
from .serializers import contact_out, flag_out, inputs_out, match_out, resume_out, run_out, user_out
from .services.plans import limits_for, upgrade_payload


def latest_run(db: Session, user_id: int) -> PipelineRun | None:
    return db.scalar(select(PipelineRun).where(PipelineRun.user_id == user_id).order_by(PipelineRun.id.desc()).limit(1))


def latest_data_run_id(db: Session, user_id: int) -> int | None:
    """The most recent finished run — its matches/flags/contacts are what we show."""
    return db.scalar(
        select(PipelineRun.id).where(PipelineRun.user_id == user_id, PipelineRun.status.in_(("completed", "failed")))
        .order_by(PipelineRun.id.desc()).limit(1)
    )


def student_data(db: Session, student: User) -> dict:
    rid = latest_data_run_id(db, student.id)
    prow = db.scalar(select(StudentProfileRow).where(StudentProfileRow.user_id == student.id))
    inputs = db.scalar(select(StudentInputs).where(StudentInputs.user_id == student.id))
    flags, matches, contacts = [], [], []
    resumes = list(db.scalars(select(TailoredResume).where(TailoredResume.user_id == student.id).order_by(TailoredResume.id.desc())))
    by_match = {}
    for t in resumes:
        by_match.setdefault(t.job_match_id, t)
    if rid:
        flags = list(db.scalars(select(AuditFlag).where(AuditFlag.run_id == rid)))
        order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
        flags.sort(key=lambda f: (f.dismissed, order.get(f.severity, 3)))
        matches = list(db.scalars(select(JobMatch).where(JobMatch.run_id == rid)))
        matches.sort(key=lambda m: m.advisor_score_override if m.advisor_score_override is not None else m.fit_score, reverse=True)
        contacts = list(db.scalars(select(Contact).where(Contact.run_id == rid)))
    profile = dict(prow.profile_json) if prow else None
    if profile:
        profile.pop("raw_sources", None)
        profile.pop("by_source", None)
    return {
        "student": user_out(student),
        "inputs": inputs_out(inputs),
        "profile": profile,
        "source_summary": prow.source_summary if prow else {},
        "readiness_score": prow.readiness_score if prow else None,
        "latest_run": run_out(latest_run(db, student.id)),
        "flags": [flag_out(f) for f in flags],
        "high_flag_count": sum(1 for f in flags if f.severity == "HIGH" and not f.dismissed),
        "matches": [match_out(m, by_match.get(m.id)) for m in matches],
        "contacts": [contact_out(c) for c in contacts],
        "resumes": [resume_out(t) for t in resumes],
    }


def advisor_students_query(advisor: User):
    """Students this advisor can see: those assigned to them plus unassigned students."""
    return (
        select(User).where(User.role == "student", or_(User.advisor_id == advisor.id, User.advisor_id.is_(None)))
        .order_by(User.id)
    )


def visible_students(db: Session, advisor: User) -> tuple[list[User], int]:
    all_students = list(db.scalars(advisor_students_query(advisor)))
    cap = limits_for(advisor.plan)["advisor_max_students"]
    return (all_students if cap is None else all_students[:cap]), len(all_students)


def ensure_advisor_can_see(db: Session, advisor: User, student: User) -> None:
    visible, total = visible_students(db, advisor)
    if student.id in {s.id for s in visible}:
        return
    if student.advisor_id not in (None, advisor.id):
        raise HTTPException(403, detail={"error": "forbidden", "message": "This student is assigned to another advisor."})
    raise HTTPException(402, detail=upgrade_payload(advisor, "advisor_max_students", limits_for(advisor.plan)["advisor_max_students"], total))
