"""Pydantic v2 schemas for Debt."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class DebtCreate(BaseModel):
    """Schema for creating a new debt record."""

    direction: Literal["client_owes_us", "we_owe_client"]
    amount: Decimal = Field(..., gt=0, max_digits=14, decimal_places=2)
    currency: str = Field(default="RUB", min_length=1, max_length=10)
    counterparty_id: Optional[UUID] = None
    due_date: Optional[date] = None
    comment: Optional[str] = Field(default=None, max_length=2000)


class DebtUpdate(BaseModel):
    """Schema for updating an existing debt. All fields optional."""

    direction: Optional[Literal["client_owes_us", "we_owe_client"]] = None
    amount: Optional[Decimal] = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    currency: Optional[str] = Field(default=None, min_length=1, max_length=10)
    counterparty_id: Optional[UUID] = None
    due_date: Optional[date] = None
    status: Optional[Literal["open", "paid", "cancelled"]] = None
    comment: Optional[str] = Field(default=None, max_length=2000)


class DebtResponse(BaseModel):
    """Schema for debt API responses."""

    id: UUID
    business_id: UUID
    direction: Literal["client_owes_us", "we_owe_client"]
    amount: Decimal
    currency: str
    counterparty_id: Optional[UUID] = None
    due_date: Optional[date] = None
    status: Literal["open", "paid", "cancelled"]
    comment: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
