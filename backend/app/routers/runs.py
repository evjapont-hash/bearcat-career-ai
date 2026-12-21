import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import SessionLocal, get_db
from ..deps import get_current_user, resolve_student
from ..models import PipelineRun, StudentInputs, User
from ..serializers import run_out
from ..services.pipeline import start_pipeline

router = APIRouter(prefix="/api/runs", tags=["runs"])


def effective_plan(actor: User, student: User) -> str:
    """A Pro advisor (institutional seat) unlocks Pro features for runs/resumes they trigger."""
    return "pro" if "pro" in (actor.plan, student.plan) else "free"


class RunIn(BaseModel):
    student_id: int | None = None


@router.post("")
async def create_run(body: RunIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    student = resolve_student(body.student_id, user, db)
    inputs = db.scalar(select(StudentInputs).where(StudentInputs.user_id == student.id))
    if not inputs or not any([inputs.resume_path, inputs.linkedin_pdf_path, inputs.github_url, inputs.handshake_text]):
        raise HTTPException(422, detail={"error": "no_inputs",
                                         "message": "Upload a resume (or LinkedIn PDF / GitHub / Handshake text) first."})
    active = db.scalar(select(PipelineRun).where(PipelineRun.user_id == student.id, PipelineRun.status.in_(("queued", "running"))))
    if active:
        raise HTTPException(409, detail={"error": "run_in_progress", "message": "A run is already in progress.", "run_id": active.id})
    run = PipelineRun(user_id=student.id, triggered_by_id=user.id, plan_at_run=effective_plan(user, student), events=[])
    student.runs_this_month += 1
    db.add(run)
    db.commit()
    db.refresh(run)
    start_pipeline(run.id)
    return run_out(run)


def _authorized_run(db: Session, run_id: int, user: User) -> PipelineRun:
    run = db.get(PipelineRun, run_id)
    if not run:
        raise HTTPException(404, detail={"error": "not_found", "message": "Run not found."})
    if run.user_id != user.id:
        if user.role != "advisor":
            raise HTTPException(403, detail={"error": "forbidden", "message": "Not your run."})
        resolve_student(run.user_id, user, db)
    return run


@router.get("/{run_id}")
def get_run(run_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return run_out(_authorized_run(db, run_id, user))


@router.get("/{run_id}/events")
async def run_events(run_id: int, request: Request, user_id: int):
    """Server-Sent Events. EventSource can't send headers, so the user id comes as a query param (MVP)."""
    db = SessionLocal()
    try:
        user = db.get(User, user_id)
        if not user:
            raise HTTPException(401, detail={"error": "unknown_user"})
        _authorized_run(db, run_id, user)
    finally:
        db.close()

    async def stream():
        sent = 0
        while True:
            if await request.is_disconnected():
                break
            s = SessionLocal()
            try:
                run = s.get(PipelineRun, run_id)
                events = run.events or []
                for ev in events[sent:]:
                    yield f"event: log\ndata: {json.dumps(ev)}\n\n"
                sent = len(events)
                state = {"status": run.status, "progress": run.progress, "current_step": run.current_step, "error": run.error}
                yield f"event: state\ndata: {json.dumps(state)}\n\n"
                if run.status in ("completed", "failed"):
                    yield "event: done\ndata: {}\n\n"
                    break
            finally:
                s.close()
            await asyncio.sleep(0.8)

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
