"""Business CRUD routes."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_business, get_db
from core.models import Business, User

router = APIRouter()


class BusinessCreateRequest(BaseModel):
    """Request body for creating a business."""

    name: str = Field(..., min_length=1, max_length=255, description="Business name")
    currency: str = Field(default="RUB", max_length=10)
    timezone: str = Field(default="Europe/Moscow", max_length=50)


class BusinessResponse(BaseModel):
    """Response schema for a business."""

    id: str
    owner_user_id: str
    name: str
    currency: str
    timezone: str
    created_at: str | None = None

    model_config = {"from_attributes": True}


@router.post("/businesses", response_model=BusinessResponse, status_code=status.HTTP_201_CREATED)
async def create_business(
    body: BusinessCreateRequest,
    user_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    """Create a new business for a given user."""
    # Verify user exists
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User '{user_id}' not found",
        )

    business = Business(
        owner_user_id=user_id,
        name=body.name,
        currency=body.currency,
        timezone=body.timezone,
    )
    db.add(business)
    await db.flush()
    await db.refresh(business)

    return BusinessResponse(
        id=str(business.id),
        owner_user_id=str(business.owner_user_id),
        name=business.name,
        currency=business.currency,
        timezone=business.timezone,
        created_at=business.created_at.isoformat() if business.created_at else None,
    )


@router.get("/businesses/{business_id}", response_model=BusinessResponse)
async def get_business(
    business: Business = Depends(get_current_business),
):
    """Get business information by ID."""
    return BusinessResponse(
        id=str(business.id),
        owner_user_id=str(business.owner_user_id),
        name=business.name,
        currency=business.currency,
        timezone=business.timezone,
        created_at=business.created_at.isoformat() if business.created_at else None,
    )


@router.get("/businesses")
async def list_businesses(
    user_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    """List all businesses for a given user."""
    result = await db.execute(
        select(Business).where(Business.owner_user_id == user_id)
    )
    businesses = result.scalars().all()
    return [
        BusinessResponse(
            id=str(b.id),
            owner_user_id=str(b.owner_user_id),
            name=b.name,
            currency=b.currency,
            timezone=b.timezone,
            created_at=b.created_at.isoformat() if b.created_at else None,
        )
        for b in businesses
    ]
