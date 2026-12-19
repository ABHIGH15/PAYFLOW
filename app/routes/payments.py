from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import require_api_auth
from app.database import get_db
from app.models import Customer, Merchant, Payment
from app.schemas import PaymentCreate, PaymentResponse
from app.services.webhook_service import send_payment_webhook

router = APIRouter(
    prefix="/payments",
    tags=["Payments"],
    dependencies=[Depends(require_api_auth)],
)


@router.post("", response_model=PaymentResponse, status_code=status.HTTP_201_CREATED)
def create_payment(payload: PaymentCreate, db: Session = Depends(get_db)) -> Payment:
    merchant = db.get(Merchant, payload.merchant_id)
    if not merchant:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Merchant '{payload.merchant_id}' not found.",
        )

    customer = db.get(Customer, payload.customer_id)
    if not customer:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Customer '{payload.customer_id}' not found.",
        )

    if customer.merchant_id != merchant.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Customer does not belong to the specified merchant.",
        )

    payment = Payment(
        merchant_id=payload.merchant_id,
        customer_id=payload.customer_id,
        amount=payload.amount,
        currency=payload.currency.upper(),
        status=payload.outcome,
        description=payload.description,
        failure_reason=payload.failure_reason,
    )
    db.add(payment)
    db.commit()
    db.refresh(payment)

    send_payment_webhook(payment, db)
    return payment


@router.get("", response_model=list[PaymentResponse])
def list_payments(
    status_filter: Literal["succeeded", "failed"] | None = Query(
        default=None, alias="status", description="Filter payments by status"
    ),
    db: Session = Depends(get_db),
) -> list[Payment]:
    stmt = select(Payment).order_by(Payment.created_at.desc())
    if status_filter:
        stmt = stmt.where(Payment.status == status_filter)
    return list(db.scalars(stmt))


@router.get("/{payment_id}", response_model=PaymentResponse)
def get_payment(payment_id: str, db: Session = Depends(get_db)) -> Payment:
    payment = db.get(Payment, payment_id)
    if not payment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Payment '{payment_id}' not found.",
        )
    return payment
