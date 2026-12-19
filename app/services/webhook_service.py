import logging
from datetime import datetime, timezone

import httpx
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Customer, Merchant, Payment, WebhookEvent, generate_id

logger = logging.getLogger(__name__)


def send_payment_webhook(payment: Payment, db: Session) -> WebhookEvent:
    """
    Send an enriched payment event to the configured n8n webhook URL and record the attempt.

    Delivery statuses:
    - not_configured: N8N_WEBHOOK_URL is not set.
    - accepted: n8n returned a 2xx HTTP status (confirms receipt, not full workflow completion).
    - failed: HTTP error status or connection/timeout failure.
    """
    event_id = generate_id("evt")
    event_type = f"payment.{payment.status}"

    if not settings.n8n_webhook_url:
        event = WebhookEvent(
            id=event_id,
            payment_id=payment.id,
            event_type=event_type,
            delivery_status="not_configured",
            http_status_code=None,
            error_message="N8N_WEBHOOK_URL is not configured.",
        )
        db.add(event)
        db.commit()
        db.refresh(event)
        return event

    merchant = db.get(Merchant, payment.merchant_id)
    customer = db.get(Customer, payment.customer_id)

    payload = {
        "event_id": event_id,
        "event_type": event_type,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "data": {
            "payment_id": payment.id,
            "merchant_id": payment.merchant_id,
            "customer_id": payment.customer_id,
            "amount": payment.amount,
            "currency": payment.currency,
            "status": payment.status,
            "description": payment.description,
            "failure_reason": payment.failure_reason,
            "created_at": payment.created_at.isoformat() if payment.created_at else None,
            "merchant": (
                {
                    "id": merchant.id,
                    "name": merchant.name,
                    "email": merchant.email,
                }
                if merchant
                else None
            ),
            "customer": (
                {
                    "id": customer.id,
                    "name": customer.name,
                    "email": customer.email,
                }
                if customer
                else None
            ),
        },
    }

    headers = {"Content-Type": "application/json"}
    if settings.n8n_webhook_secret:
        headers["X-PayFlow-Secret"] = settings.n8n_webhook_secret

    delivery_status = "failed"
    http_status_code: int | None = None
    error_message: str | None = None

    try:
        response = httpx.post(
            settings.n8n_webhook_url,
            json=payload,
            headers=headers,
            timeout=5.0,
        )
        http_status_code = response.status_code
        if response.is_success:
            delivery_status = "accepted"
        else:
            error_message = f"HTTP {response.status_code}: {response.text[:300]}"
            logger.warning(
                "Webhook returned non-2xx for payment %s: %s",
                payment.id,
                error_message,
            )
    except httpx.HTTPError as exc:
        error_message = str(exc)[:500]
        logger.warning(
            "Webhook delivery failed for payment %s (API response unaffected): %s",
            payment.id,
            exc,
        )

    event = WebhookEvent(
        id=event_id,
        payment_id=payment.id,
        event_type=event_type,
        delivery_status=delivery_status,
        http_status_code=http_status_code,
        error_message=error_message,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event
