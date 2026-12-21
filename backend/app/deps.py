from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from .db import get_db
from .models import User
from .services.plans import roll_usage_period


def get_current_user(
    x_user_id: int | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    if x_user_id is None:
        raise HTTPException(401, detail={"error": "not_signed_in", "message": "Sign in first."})
    user = db.get(User, x_user_id)
    if not user:
        raise HTTPException(401, detail={"error": "unknown_user", "message": "Unknown user — sign in again."})
    roll_usage_period(user, db)
    return user


def require_advisor(user: User = Depends(get_current_user)) -> User:
    if user.role != "advisor":
        raise HTTPException(403, detail={"error": "forbidden", "message": "Advisor access only."})
    return user


def resolve_student(student_id: int | None, user: User, db: Session) -> User:
    """Students act on themselves; advisors may act on any student by id."""
    if student_id is None or student_id == user.id:
        if user.role != "student":
            raise HTTPException(400, detail={"error": "student_required", "message": "Pick a student."})
        return user
    if user.role != "advisor":
        raise HTTPException(403, detail={"error": "forbidden", "message": "You can only access your own data."})
    student = db.get(User, student_id)
    if not student or student.role != "student":
        raise HTTPException(404, detail={"error": "not_found", "message": "Student not found."})
    from .queries import ensure_advisor_can_see

    ensure_advisor_can_see(db, user, student)
    return student
