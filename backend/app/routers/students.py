import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import UPLOAD_DIR
from ..db import get_db
from ..deps import get_current_user, resolve_student
from ..models import StudentInputs, User
from ..queries import student_data
from ..schemas.profile import Preferences
from ..serializers import inputs_out

router = APIRouter(prefix="/api/students", tags=["students"])
MAX_PDF_BYTES = 10 * 1024 * 1024


async def _save_pdf(upload: UploadFile, user_id: int, kind: str) -> str:
    data = await upload.read()
    if not data:
        raise HTTPException(422, detail={"error": "empty_file", "message": f"{kind} file is empty."})
    if len(data) > MAX_PDF_BYTES:
        raise HTTPException(413, detail={"error": "too_large", "message": f"{kind} PDF must be under 10 MB."})
    if not data.startswith(b"%PDF"):
        raise HTTPException(422, detail={"error": "not_pdf", "message": f"{kind} must be a PDF file."})
    folder = UPLOAD_DIR / str(user_id)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{kind}.pdf"
    path.write_bytes(data)
    return str(path)


@router.get("/data")
def get_data(student_id: int | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    student = resolve_student(student_id, user, db)
    return student_data(db, student)


@router.get("/inputs")
def get_inputs(student_id: int | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    student = resolve_student(student_id, user, db)
    return inputs_out(db.scalar(select(StudentInputs).where(StudentInputs.user_id == student.id)))


@router.put("/inputs")
async def put_inputs(
    student_id: int | None = Form(None),
    linkedin_url: str = Form(""),
    handshake_text: str = Form(""),
    github_url: str = Form(""),
    portfolio_url: str = Form(""),
    preferences: str = Form("{}"),
    resume: UploadFile | None = File(None),
    linkedin_pdf: UploadFile | None = File(None),
    handshake_pdf: UploadFile | None = File(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    student = resolve_student(student_id, user, db)
    try:
        prefs = Preferences(**json.loads(preferences or "{}"))
    except (json.JSONDecodeError, ValidationError, TypeError) as e:
        raise HTTPException(422, detail={"error": "bad_preferences", "message": str(e)}) from e
    if len(handshake_text) > 50000:
        raise HTTPException(413, detail={"error": "too_large", "message": "Handshake text is too long (50k chars max)."})

    row = db.scalar(select(StudentInputs).where(StudentInputs.user_id == student.id))
    if not row:
        row = StudentInputs(user_id=student.id)
        db.add(row)
    if resume and resume.filename:
        row.resume_path = await _save_pdf(resume, student.id, "resume")
    if linkedin_pdf and linkedin_pdf.filename:
        row.linkedin_pdf_path = await _save_pdf(linkedin_pdf, student.id, "linkedin")
    if handshake_pdf and handshake_pdf.filename:
        row.handshake_pdf_path = await _save_pdf(handshake_pdf, student.id, "handshake")
    row.linkedin_url = linkedin_url.strip() or None
    row.handshake_text = handshake_text.strip() or None
    row.github_url = github_url.strip() or None
    row.portfolio_url = portfolio_url.strip() or None
    row.preferences = prefs.model_dump()
    db.commit()
    return inputs_out(row)
