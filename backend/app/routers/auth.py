import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import get_current_user
from ..models import User
from ..serializers import user_out
from ..services.plans import current_period

router = APIRouter(prefix="/api", tags=["auth"])
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class LoginIn(BaseModel):
    email: str
    name: str = ""
    role: str | None = None


@router.post("/auth/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    """MVP local sign-in: no password. Existing email → that user; new email → create."""
    email = body.email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(422, detail={"error": "bad_email", "message": "Enter a valid email address."})
    user = db.scalar(select(User).where(User.email == email))
    if not user:
        if body.role not in ("student", "advisor"):
            raise HTTPException(422, detail={"error": "role_required", "message": "Choose Student or Advisor."})
        user = User(email=email, name=body.name.strip() or email.split("@")[0], role=body.role, usage_period=current_period())
        db.add(user)
        db.commit()
        db.refresh(user)
    return user_out(user)


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return user_out(user)


@router.get("/users")
def list_users(role: str | None = None, db: Session = Depends(get_db)):
    """Local accounts for the navbar role switcher (MVP only — no auth on this list)."""
    q = select(User).order_by(User.role, User.name)
    if role:
        q = q.where(User.role == role)
    return [{"id": u.id, "name": u.name, "email": u.email, "role": u.role, "plan": u.plan} for u in db.scalars(q)]
