"""Pydantic v2 schemas for Transaction."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class TransactionCreate(BaseModel):
    """Schema for creating a new transaction."""

    type: Literal["income", "expense"]
    amount: Decimal = Field(..., gt=0, max_digits=14, decimal_places=2)
    currency: str = Field(default="RUB", min_length=1, max_length=10)
    category_id: Optional[UUID] = None
    counterparty_id: Optional[UUID] = None
    transaction_date: date = Field(default_factory=date.today)
    comment: Optional[str] = Field(default=None, max_length=2000)
    source: Literal["manual_text", "file_import", "admin"] = "manual_text"
    raw_text: Optional[str] = Field(default=None, max_length=5000)


class TransactionUpdate(BaseModel):
    """Schema for updating an existing transaction. All fields optional."""

    type: Optional[Literal["income", "expense"]] = None
    amount: Optional[Decimal] = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    currency: Optional[str] = Field(default=None, min_length=1, max_length=10)
    category_id: Optional[UUID] = None
    counterparty_id: Optional[UUID] = None
    transaction_date: Optional[date] = None
    comment: Optional[str] = Field(default=None, max_length=2000)
    source: Optional[Literal["manual_text", "file_import", "admin"]] = None
    raw_text: Optional[str] = Field(default=None, max_length=5000)
    status: Optional[Literal["pending", "confirmed", "rejected"]] = None
    ai_confidence: Optional[Decimal] = Field(default=None, ge=0, le=1, max_digits=4, decimal_places=3)


class TransactionResponse(BaseModel):
    """Schema for transaction API responses."""

    id: UUID
    business_id: UUID
    created_by_user_id: UUID
    type: Literal["income", "expense"]
    amount: Decimal
    currency: str
    category_id: Optional[UUID] = None
    counterparty_id: Optional[UUID] = None
    transaction_date: date
    comment: Optional[str] = None
    source: Literal["manual_text", "file_import", "admin"]
    raw_text: Optional[str] = None
    ai_confidence: Optional[Decimal] = None
    status: Literal["pending", "confirmed", "rejected"]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class TransactionList(BaseModel):
    """Paginated list of transactions."""

    items: list[TransactionResponse]
    total: int = Field(..., ge=0)
    page: int = Field(..., ge=1)
    page_size: int = Field(..., ge=1, le=100)
