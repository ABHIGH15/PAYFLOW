from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import require_api_auth
from app.database import get_db
from app.models import Merchant
from app.schemas import MerchantCreate, MerchantResponse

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
    return merchant


@router.get("", response_model=list[MerchantResponse])
def list_merchants(db: Session = Depends(get_db)) -> list[Merchant]:
    return list(db.scalars(select(Merchant).order_by(Merchant.created_at.desc())))
