import csv
import io

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import get_current_user, require_advisor, resolve_student
from ..models import AuditFlag, JobMatch, StudentProfileRow, TailoredResume, User
from ..queries import latest_data_run_id, latest_run, visible_students
from ..services.plans import require_feature

router = APIRouter(prefix="/api", tags=["advisor"])


def _score(m: JobMatch) -> float:
    return m.fit_score if m.advisor_score_override is None else m.advisor_score_override


def _row(db: Session, s: User) -> dict:
    rid = latest_data_run_id(db, s.id)
    prow = db.scalar(select(StudentProfileRow).where(StudentProfileRow.user_id == s.id))
    run = latest_run(db, s.id)
    flags = list(db.scalars(select(AuditFlag).where(AuditFlag.run_id == rid, AuditFlag.dismissed.is_(False)))) if rid else []
    matches = list(db.scalars(select(JobMatch).where(JobMatch.run_id == rid))) if rid else []
    top = max(matches, key=_score, default=None)
    return {
        "id": s.id, "name": s.name, "email": s.email, "plan": s.plan, "advisor_id": s.advisor_id,
        "readiness_score": prow.readiness_score if prow else None,
        "high_flags": sum(1 for f in flags if f.severity == "HIGH"),
        "medium_flags": sum(1 for f in flags if f.severity == "MEDIUM"),
        "low_flags": sum(1 for f in flags if f.severity == "LOW"),
        "match_count": len(matches),
        "top_match": {"title": top.title, "company": top.company, "fit_score": _score(top)} if top else None,
        "resumes": db.scalar(select(func.count(TailoredResume.id)).where(TailoredResume.user_id == s.id)) or 0,
        "last_run": {"id": run.id, "status": run.status, "progress": run.progress, "started_at": run.started_at} if run else None,
    }


@router.get("/advisor/students")
def list_students(advisor: User = Depends(require_advisor), db: Session = Depends(get_db)):
    visible, total = visible_students(db, advisor)
    return {"students": [_row(db, s) for s in visible], "total": total, "hidden": total - len(visible),
            "limit": None if advisor.plan == "pro" else 5}


@router.post("/advisor/students/{student_id}/assign")
def assign(student_id: int, advisor: User = Depends(require_advisor), db: Session = Depends(get_db)):
    student = resolve_student(student_id, advisor, db)
    student.advisor_id = advisor.id
    db.commit()
    return {"ok": True}


@router.get("/advisor/export.csv")
def export_csv(advisor: User = Depends(require_advisor), db: Session = Depends(get_db)):
    require_feature(advisor, "advisor_csv_export")
    visible, _ = visible_students(db, advisor)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["student_id", "name", "email", "plan", "readiness_score", "high_flags", "medium_flags", "low_flags",
                "matches", "top_match", "top_match_score", "resumes_generated", "last_run_status"])
    for s in visible:
        r = _row(db, s)
        tm = r["top_match"] or {}
        w.writerow([r["id"], r["name"], r["email"], r["plan"], r["readiness_score"], r["high_flags"], r["medium_flags"],
                    r["low_flags"], r["match_count"], f"{tm.get('title', '')} @ {tm.get('company', '')}" if tm else "",
                    tm.get("fit_score", ""), r["resumes"], (r["last_run"] or {}).get("status", "")])
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=bearcat_students.csv"})


class OverrideIn(BaseModel):
    score: float | None = None
    note: str | None = None


@router.patch("/matches/{match_id}/override")
def override_match(match_id: int, body: OverrideIn, advisor: User = Depends(require_advisor), db: Session = Depends(get_db)):
    m = db.get(JobMatch, match_id)
    if not m:
        raise HTTPException(404, detail={"error": "not_found"})
    resolve_student(m.user_id, advisor, db)
    if body.score is not None and not 0 <= body.score <= 100:
        raise HTTPException(422, detail={"error": "bad_score", "message": "Score must be 0–100."})
    m.advisor_score_override = body.score
    m.advisor_note = (body.note or "").strip() or None
    db.commit()
    return {"ok": True}


class DismissIn(BaseModel):
    dismissed: bool = True


@router.patch("/flags/{flag_id}/dismiss")
def dismiss_flag(flag_id: int, body: DismissIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    f = db.get(AuditFlag, flag_id)
    if not f:
        raise HTTPException(404, detail={"error": "not_found"})
    if user.role != "advisor":
        raise HTTPException(403, detail={"error": "forbidden", "message": "Only advisors can dismiss flags."})
    resolve_student(f.user_id, user, db)
    f.dismissed = body.dismissed
    f.dismissed_by_id = user.id if body.dismissed else None
    db.commit()
    return {"ok": True}
