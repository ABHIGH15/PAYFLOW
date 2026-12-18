from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class MerchantCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    email: str = Field(..., min_length=3, max_length=255)


class MerchantResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    email: str
    created_at: datetime


class CustomerCreate(BaseModel):
    merchant_id: str
    name: str = Field(..., min_length=1, max_length=120)
    email: str = Field(..., min_length=3, max_length=255)


class CustomerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    merchant_id: str
    name: str
    email: str
    created_at: datetime


class PaymentCreate(BaseModel):
    merchant_id: str
    customer_id: str
    amount: int = Field(
        ...,
        gt=0,
        description="Amount in smallest currency unit (for example, 2500 = $25.00).",
    )
    currency: str = Field(default="USD", min_length=3, max_length=3)
    outcome: Literal["succeeded", "failed"] = "succeeded"
    description: str | None = Field(default=None, max_length=255)
    failure_reason: str | None = Field(default=None, max_length=255)


class PaymentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    merchant_id: str
    customer_id: str
    amount: int
    currency: str
    status: str
    description: str | None
    failure_reason: str | None
    created_at: datetime
