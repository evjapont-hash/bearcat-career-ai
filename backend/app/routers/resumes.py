import re

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import get_current_user, resolve_student
from ..models import JobMatch, StudentProfileRow, TailoredResume, User
from ..schemas.profile import StudentProfile
from ..serializers import resume_out
from ..services.plans import require_quota
from ..services.resume_tailor import render_pdf, tailor
from .runs import effective_plan

router = APIRouter(prefix="/api", tags=["resumes"])


def _owner_for(db: Session, user: User, owner_id: int) -> User:
    return resolve_student(owner_id if owner_id != user.id else None, user, db)


@router.post("/matches/{match_id}/resume")
async def create_resume(match_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    match = db.get(JobMatch, match_id)
    if not match:
        raise HTTPException(404, detail={"error": "not_found", "message": "Match not found."})
    student = _owner_for(db, user, match.user_id)
    if effective_plan(user, student) != "pro":
        require_quota(student, "resumes_per_month", db)
    prow = db.scalar(select(StudentProfileRow).where(StudentProfileRow.user_id == student.id))
    if not prow or not prow.profile_json:
        raise HTTPException(422, detail={"error": "no_profile", "message": "Run the AI agent first to build your profile."})
    profile = StudentProfile(**prow.profile_json)
    job = {"id": match.id, "title": match.title, "company": match.company, "description": match.description}
    content = await tailor(profile, job)
    slug = re.sub(r"[^a-z0-9]+", "-", f"{match.company}-{match.title}".lower()).strip("-")[:60]
    filename = f"{student.id}-{match.id}-{slug}.pdf"
    try:
        path, info = await render_pdf(content, filename)
    except Exception as e:
        raise HTTPException(500, detail={"error": "pdf_failed", "message": f"PDF rendering failed: {e}"}) from e
    content["render"] = info
    row = TailoredResume(user_id=student.id, job_match_id=match.id, content_json=content, pdf_path=str(path), created_by_id=user.id)
    student.resumes_generated += 1
    db.add(row)
    db.commit()
    db.refresh(row)
    return resume_out(row)


@router.get("/resumes/{resume_id}")
def get_resume(resume_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.get(TailoredResume, resume_id)
    if not row:
        raise HTTPException(404, detail={"error": "not_found"})
    _owner_for(db, user, row.user_id)
    return {**resume_out(row), "content": row.content_json}


@router.get("/resumes/{resume_id}/pdf")
def download_pdf(resume_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.get(TailoredResume, resume_id)
    if not row:
        raise HTTPException(404, detail={"error": "not_found"})
    student = _owner_for(db, user, row.user_id)
    job = (row.content_json or {}).get("job") or {}
    name = re.sub(r"[^A-Za-z0-9]+", "_", f"{student.name}_Resume_{job.get('company', '')}").strip("_")
    return FileResponse(row.pdf_path, media_type="application/pdf", filename=f"{name}.pdf")
