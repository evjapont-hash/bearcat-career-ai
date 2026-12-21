from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import get_current_user
from ..models import User
from ..serializers import user_out
from ..services.llm import get_llm
from ..services.plans import PLAN_LIMITS

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
def health():
    return {"ok": True}


@router.get("/health/integrations")
def integrations():
    s = get_settings()
    llm = get_llm()
    return {
        "llm": {"configured": llm.available, "provider": llm.name, "message": llm.reason},
        "serpapi": {"configured": bool(s.serpapi_key), "message": "" if s.serpapi_key else "Google Jobs disabled — public ATS boards only."},
        "search": {"configured": True, "provider": "tavily" if s.tavily_api_key else "duckduckgo",
                   "message": "" if s.tavily_api_key else "Using DuckDuckGo fallback (may be rate-limited)."},
        "github": {"configured": bool(s.github_token), "message": "" if s.github_token else "Unauthenticated GitHub (60 req/hr)."},
        "apollo": {"configured": bool(s.apollo_api_key)},
        "stripe": {"configured": bool(s.stripe_secret_key), "webhook": bool(s.stripe_webhook_secret)},
        "dev_mode": s.dev_mode,
        "plans": PLAN_LIMITS,
    }


class PlanIn(BaseModel):
    plan: str


@router.post("/dev/plan")
def dev_plan(body: PlanIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not get_settings().dev_mode:
        raise HTTPException(404, detail={"error": "not_found"})
    if body.plan not in ("free", "pro"):
        raise HTTPException(422, detail={"error": "bad_plan"})
    user.plan = body.plan
    db.commit()
    return user_out(user)
