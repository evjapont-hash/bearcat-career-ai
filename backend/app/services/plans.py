"""Free vs Pro limits — the single source of truth, enforced server-side."""

from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..models import User

UNLIMITED = None

PLAN_LIMITS: dict[str, dict[str, Any]] = {
    "free": {
        "job_matches_per_run": 5,
        "resumes_per_month": 2,
        "contacts_per_company": 3,
        "deep_footprint_audit": False,
        "apollo_enrichment": False,
        "advisor_max_students": 5,
        "advisor_csv_export": False,
    },
    "pro": {
        "job_matches_per_run": UNLIMITED,
        "resumes_per_month": UNLIMITED,
        "contacts_per_company": 5,
        "deep_footprint_audit": True,
        "apollo_enrichment": True,
        "advisor_max_students": UNLIMITED,
        "advisor_csv_export": True,
    },
}

FEATURE_LABELS = {
    "resumes_per_month": "tailored PDF resumes this month",
    "deep_footprint_audit": "the deep digital-footprint background audit",
    "advisor_csv_export": "CSV export of the advisor dashboard",
    "advisor_max_students": "more than 5 students in the Advisor View",
}


def limits_for(plan: str) -> dict[str, Any]:
    return PLAN_LIMITS.get(plan, PLAN_LIMITS["free"])


def current_period(now: datetime | None = None) -> str:
    return (now or datetime.now(timezone.utc)).strftime("%Y-%m")


def roll_usage_period(user: User, db: Session | None = None, now: datetime | None = None) -> None:
    """Lazily reset monthly counters when a new calendar month starts."""
    period = current_period(now)
    if user.usage_period != period:
        user.usage_period = period
        user.resumes_generated = 0
        user.runs_this_month = 0
        if db is not None:
            db.commit()


def upgrade_payload(user: User, feature: str, limit: Any = None, used: Any = None) -> dict:
    label = FEATURE_LABELS.get(feature, feature)
    if isinstance(limit, int):
        msg = f"The Free plan includes {limit} {label}. Upgrade to Pro for unlimited access."
    else:
        msg = f"Upgrade to Pro to unlock {label}."
    return {
        "error": "upgrade_required",
        "feature": feature,
        "limit": limit,
        "used": used,
        "plan": user.plan,
        "message": msg,
        "upgrade_url": "/pricing",
    }


def require_quota(user: User, feature: str, db: Session | None = None) -> None:
    """Raise 402 when a metered counter is exhausted."""
    roll_usage_period(user, db)
    limit = limits_for(user.plan).get(feature)
    if limit is UNLIMITED:
        return
    used = {"resumes_per_month": user.resumes_generated}.get(feature, 0)
    if used >= limit:
        raise HTTPException(status_code=402, detail=upgrade_payload(user, feature, limit, used))


def require_feature(user: User, feature: str) -> None:
    """Raise 403 when a boolean Pro-only feature is requested on Free."""
    if not limits_for(user.plan).get(feature):
        raise HTTPException(status_code=403, detail=upgrade_payload(user, feature))
