"""Stripe Checkout (TEST MODE) — optional. Without keys, the dev Free/Pro toggle is used instead."""

from fastapi import HTTPException

from ..config import get_settings
from ..models import User


def stripe_ready() -> bool:
    s = get_settings()
    return bool(s.stripe_secret_key)


def _stripe():
    import stripe

    s = get_settings()
    if not s.stripe_secret_key:
        raise HTTPException(503, detail={
            "error": "stripe_not_configured",
            "message": "Stripe isn't configured. Add STRIPE_SECRET_KEY (sk_test_…) to backend/.env, "
                       "or use the Dev Free/Pro toggle in the navbar to test Pro features.",
        })
    if s.stripe_secret_key.startswith("sk_live_"):
        raise HTTPException(503, detail={"error": "stripe_live_key", "message": "Use a TEST mode key (sk_test_…) for this MVP."})
    stripe.api_key = s.stripe_secret_key
    return stripe


def create_checkout_session(user: User) -> str:
    stripe = _stripe()
    s = get_settings()
    line_item = (
        {"price": s.stripe_price_id, "quantity": 1}
        if s.stripe_price_id
        else {
            "quantity": 1,
            "price_data": {
                "currency": "usd",
                "unit_amount": 900,
                "recurring": {"interval": "month"},
                "product_data": {"name": "Bearcat Career AI Pro"},
            },
        }
    )
    session = stripe.checkout.Session.create(
        mode="subscription",
        line_items=[line_item],
        customer=user.stripe_customer_id or None,
        customer_email=None if user.stripe_customer_id else user.email,
        client_reference_id=str(user.id),
        metadata={"user_id": str(user.id)},
        subscription_data={"metadata": {"user_id": str(user.id)}},
        success_url=f"{s.frontend_url}/pricing/success?session_id={{CHECKOUT_SESSION_ID}}",
        cancel_url=f"{s.frontend_url}/pricing?canceled=1",
    )
    return session.url


def construct_event(payload: bytes, sig_header: str):
    stripe = _stripe()
    secret = get_settings().stripe_webhook_secret
    if not secret:
        raise HTTPException(503, detail={"error": "webhook_not_configured", "message": "Set STRIPE_WEBHOOK_SECRET."})
    try:
        return stripe.Webhook.construct_event(payload, sig_header, secret)
    except Exception as e:
        raise HTTPException(400, detail={"error": "bad_signature", "message": str(e)}) from e


def retrieve_session(session_id: str):
    return _stripe().checkout.Session.retrieve(session_id)
