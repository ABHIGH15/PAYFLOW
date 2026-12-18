import logging
import uuid
from datetime import datetime, timezone

import httpx

from app.config import settings
from app.models import Payment

logger = logging.getLogger(__name__)


def send_payment_webhook(payment: Payment) -> None:
    """
    Send a minimal payment event to an n8n webhook URL if configured.

    Limitations (intentional for this starter version):
    - No automatic retries if n8n is down.
    - No durable background queue (delivery happens inline during the request).
    - No cryptographic HMAC signature verification (uses a simple shared header).
    - No idempotency keys to deduplicate repeated deliveries.
    """
    if not settings.n8n_webhook_url:
        return

    payload = {
        "event_id": f"evt_{uuid.uuid4().hex[:12]}",
        "event_type": f"payment.{payment.status}",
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
        },
    }

    headers = {"Content-Type": "application/json"}
    if settings.n8n_webhook_secret:
        headers["X-PayFlow-Secret"] = settings.n8n_webhook_secret

    try:
        response = httpx.post(
            settings.n8n_webhook_url,
            json=payload,
            headers=headers,
            timeout=5.0,
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        logger.warning(
            "Webhook delivery failed for payment %s (API response unaffected): %s",
            payment.id,
            exc,
        )
