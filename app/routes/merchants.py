from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.auth import require_api_auth
from app.database import get_db
from app.models import Merchant
from app.schemas import MerchantCreate, MerchantResponse
from app.services.webhook_service import send_merchant_webhook

router = APIRouter(
    prefix="/merchants",
    tags=["Merchants"],
    dependencies=[Depends(require_api_auth)],
)


@router.post("", response_model=MerchantResponse, status_code=status.HTTP_201_CREATED)
def create_merchant(payload: MerchantCreate, db: Session = Depends(get_db)) -> Merchant:
    existing = db.scalar(select(Merchant).where(Merchant.email == payload.email))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A merchant with this email already exists.",
        )

    merchant = Merchant(name=payload.name, email=payload.email)
    db.add(merchant)
    db.commit()
    db.refresh(merchant)
    send_merchant_webhook(merchant, db)
    return merchant


@router.get("", response_model=list[MerchantResponse])
def list_merchants(
    q: str | None = Query(default=None, description="Search by merchant name, email, or ID"),
    db: Session = Depends(get_db),
) -> list[Merchant]:
    stmt = select(Merchant).order_by(Merchant.created_at.desc())
    if q and q.strip():
        term = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Merchant.name.ilike(term),
                Merchant.email.ilike(term),
                Merchant.id.ilike(term),
            )
        )
    return list(db.scalars(stmt))
