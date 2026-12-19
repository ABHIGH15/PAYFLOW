import logging
from datetime import datetime, timezone

import httpx
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Customer, Merchant, Payment, WebhookEvent, generate_id

logger = logging.getLogger(__name__)


def _deliver_webhook(
    event_type: str,
    data: dict,
    db: Session,
    *,
    payment_id: str | None = None,
    entity_id: str | None = None,
) -> WebhookEvent:
    """Send a JSON event to N8N_WEBHOOK_URL (if set) and persist the delivery attempt."""
    event_id = generate_id("evt")

    if not settings.n8n_webhook_url:
        event = WebhookEvent(
            id=event_id,
            payment_id=payment_id,
            entity_id=entity_id or payment_id,
            event_type=event_type,
            delivery_status="not_configured",
            http_status_code=None,
            error_message="N8N_WEBHOOK_URL is not configured.",
        )
        db.add(event)
        db.commit()
        db.refresh(event)
        return event

    payload = {
        "event_id": event_id,
        "event_type": event_type,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "data": data,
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
                "Webhook returned non-2xx for %s (%s): %s",
                event_type,
                entity_id or payment_id,
                error_message,
            )
    except httpx.HTTPError as exc:
        error_message = str(exc)[:500]
        logger.warning(
            "Webhook delivery failed for %s (%s) (API response unaffected): %s",
            event_type,
            entity_id or payment_id,
            exc,
        )

    event = WebhookEvent(
        id=event_id,
        payment_id=payment_id,
        entity_id=entity_id or payment_id,
        event_type=event_type,
        delivery_status=delivery_status,
        http_status_code=http_status_code,
        error_message=error_message,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event


def send_merchant_webhook(merchant: Merchant, db: Session) -> WebhookEvent:
    """Emit merchant.created for new merchant onboarding automations."""
    return _deliver_webhook(
        event_type="merchant.created",
        data={
            "merchant_id": merchant.id,
            "merchant": {
                "id": merchant.id,
                "name": merchant.name,
                "email": merchant.email,
            },
            "created_at": merchant.created_at.isoformat() if merchant.created_at else None,
        },
        db=db,
        entity_id=merchant.id,
    )


def send_customer_webhook(customer: Customer, db: Session) -> WebhookEvent:
    """Emit customer.created for CRM contact sync and welcome emails."""
    merchant = db.get(Merchant, customer.merchant_id)
    return _deliver_webhook(
        event_type="customer.created",
        data={
            "customer_id": customer.id,
            "merchant_id": customer.merchant_id,
            "customer": {
                "id": customer.id,
                "name": customer.name,
                "email": customer.email,
            },
            "merchant": (
                {
                    "id": merchant.id,
                    "name": merchant.name,
                    "email": merchant.email,
                }
                if merchant
                else None
            ),
            "created_at": customer.created_at.isoformat() if customer.created_at else None,
        },
        db=db,
        entity_id=customer.id,
    )


def send_payment_webhook(payment: Payment, db: Session) -> WebhookEvent:
    """Emit payment.succeeded or payment.failed with enriched merchant & customer details."""
    merchant = db.get(Merchant, payment.merchant_id)
    customer = db.get(Customer, payment.customer_id)
    return _deliver_webhook(
        event_type=f"payment.{payment.status}",
        data={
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
        db=db,
        payment_id=payment.id,
        entity_id=payment.id,
    )
