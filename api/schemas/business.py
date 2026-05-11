"""Pydantic v2 schemas for Business."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class BusinessCreate(BaseModel):
    """Schema for creating a new business."""

    name: str = Field(..., min_length=1, max_length=255)
    currency: str = Field(default="RUB", min_length=1, max_length=10)
    timezone: str = Field(default="Europe/Moscow", max_length=50)


class BusinessResponse(BaseModel):
    """Schema for business API responses."""

    id: UUID
    name: str
    currency: str
    timezone: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
