import logging

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import get_current_user
from ..models import StripeEvent, User
from ..serializers import user_out
from ..services import billing

router = APIRouter(prefix="/api", tags=["billing"])
log = logging.getLogger(__name__)


@router.get("/billing/status")
def status(user: User = Depends(get_current_user)):
    s = get_settings()
    return {"plan": user.plan, "stripe_configured": billing.stripe_ready(),
            "webhook_configured": bool(s.stripe_webhook_secret), "dev_mode": s.dev_mode}


@router.post("/billing/checkout")
def checkout(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.plan == "pro":
        raise HTTPException(409, detail={"error": "already_pro", "message": "You're already on Pro."})
    try:
        return {"url": billing.create_checkout_session(user)}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(502, detail={"error": "stripe_error", "message": str(e)}) from e


def _set_plan(db: Session, user_id: int | None, plan: str, customer: str | None = None) -> None:
    if not user_id:
        return
    u = db.get(User, int(user_id))
    if u:
        u.plan = plan
        if customer:
            u.stripe_customer_id = customer
        db.commit()


class ConfirmIn(BaseModel):
    session_id: str


@router.post("/billing/confirm")
def confirm(body: ConfirmIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Lets local dev work even without `stripe listen`: verify the session server-side, then upgrade."""
    try:
        sess = billing.retrieve_session(body.session_id)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(400, detail={"error": "bad_session", "message": str(e)}) from e
    if str(sess.get("client_reference_id")) != str(user.id):
        raise HTTPException(403, detail={"error": "forbidden", "message": "This checkout belongs to another user."})
    if sess.get("status") == "complete" and sess.get("payment_status") in ("paid", "no_payment_required"):
        _set_plan(db, user.id, "pro", sess.get("customer"))
    db.refresh(user)
    return user_out(user)


@router.post("/billing/webhook")
async def webhook(request: Request, stripe_signature: str = Header(""), db: Session = Depends(get_db)):
    event = billing.construct_event(await request.body(), stripe_signature)
    if db.get(StripeEvent, event["id"]):
        return {"received": True, "duplicate": True}
    obj = event["data"]["object"]
    etype = event["type"]
    if etype == "checkout.session.completed":
        _set_plan(db, (obj.get("metadata") or {}).get("user_id") or obj.get("client_reference_id"), "pro", obj.get("customer"))
    elif etype in ("customer.subscription.deleted", "customer.subscription.paused"):
        uid = (obj.get("metadata") or {}).get("user_id")
        if not uid and obj.get("customer"):
            u = db.scalar(select(User).where(User.stripe_customer_id == obj["customer"]))
            uid = u.id if u else None
        _set_plan(db, uid, "free")
    db.add(StripeEvent(id=event["id"], type=etype))
    db.commit()
    return {"received": True}
