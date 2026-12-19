from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import require_api_auth
from app.database import get_db
from app.models import Customer, Merchant
from app.schemas import CustomerCreate, CustomerResponse
from app.services.webhook_service import send_customer_webhook

router = APIRouter(
    prefix="/customers",
    tags=["Customers"],
    dependencies=[Depends(require_api_auth)],
)


@router.post("", response_model=CustomerResponse, status_code=status.HTTP_201_CREATED)
def create_customer(payload: CustomerCreate, db: Session = Depends(get_db)) -> Customer:
    merchant = db.get(Merchant, payload.merchant_id)
    if not merchant:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Merchant '{payload.merchant_id}' not found.",
        )

    customer = Customer(
        merchant_id=payload.merchant_id,
        name=payload.name,
        email=payload.email,
    )
    db.add(customer)
    db.commit()
    db.refresh(customer)
    send_customer_webhook(customer, db)
    return customer


@router.get("", response_model=list[CustomerResponse])
def list_customers(
    merchant_id: str | None = Query(default=None, description="Filter customers by merchant ID"),
    db: Session = Depends(get_db),
) -> list[Customer]:
    stmt = select(Customer).order_by(Customer.created_at.desc())
    if merchant_id and merchant_id.strip():
        stmt = stmt.where(Customer.merchant_id == merchant_id.strip())
    return list(db.scalars(stmt))
