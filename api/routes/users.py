"""User CRUD routes — create, lookup, delete."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_db
from core.models import (
    User,
    Business,
    Transaction,
    Debt,
    UploadedFile,
    Counterparty,
    Report,
    AIProcessingLog,
)

router = APIRouter()


class UserCreateRequest(BaseModel):
    """Request body for creating a user."""
    telegram_id: int = Field(..., description="Telegram user ID")
    username: str | None = Field(default=None, max_length=255)
    full_name: str | None = Field(default=None, max_length=255)


class UserResponse(BaseModel):
    """Response schema for a user."""
    id: str
    telegram_id: int
    username: str | None = None
    full_name: str | None = None
    is_admin: bool = False
    is_active: bool = True
    created_at: str | None = None

    model_config = {"from_attributes": True}


@router.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_user(
    body: UserCreateRequest,
    db: AsyncSession = Depends(get_db),
):
    """Create a new user or return existing one by telegram_id."""
    result = await db.execute(
        select(User).where(User.telegram_id == body.telegram_id)
    )
    existing = result.scalar_one_or_none()
    if existing:
        # Update username/full_name if changed
        if body.username and body.username != existing.username:
            existing.username = body.username
        if body.full_name and body.full_name != existing.full_name:
            existing.full_name = body.full_name
        await db.flush()
        await db.refresh(existing)
        return _user_to_response(existing)

    user = User(
        telegram_id=body.telegram_id,
        username=body.username,
        full_name=body.full_name,
    )
    db.add(user)
    await db.flush()
    await db.refresh(user)
    return _user_to_response(user)


@router.get("/users/by-telegram/{telegram_id}", response_model=UserResponse)
async def get_user_by_telegram(
    telegram_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Get user by Telegram ID. Returns 404 if not found."""
    result = await db.execute(
        select(User).where(User.telegram_id == telegram_id)
    )
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User with telegram_id={telegram_id} not found",
        )
    return _user_to_response(user)


@router.delete("/users/{user_id}/data")
async def delete_user_data(
    user_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    """Delete all user data: transactions, debts, reports, files, business."""
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User '{user_id}' not found",
        )

    # Find user's businesses
    biz_result = await db.execute(
        select(Business).where(Business.owner_user_id == user_id)
    )
    businesses = biz_result.scalars().all()
    business_ids = [b.id for b in businesses]

    if business_ids:
        # Delete dependent records in order
        await db.execute(delete(AIProcessingLog).where(AIProcessingLog.business_id.in_(business_ids)))
        await db.execute(delete(Report).where(Report.business_id.in_(business_ids)))
        await db.execute(delete(UploadedFile).where(UploadedFile.business_id.in_(business_ids)))
        await db.execute(delete(Debt).where(Debt.business_id.in_(business_ids)))
        await db.execute(delete(Transaction).where(Transaction.business_id.in_(business_ids)))
        await db.execute(delete(Counterparty).where(Counterparty.business_id.in_(business_ids)))
        await db.execute(delete(Business).where(Business.id.in_(business_ids)))

    await db.execute(delete(User).where(User.id == user_id))
    await db.flush()

    return {"status": "deleted", "user_id": str(user_id)}


def _user_to_response(user: User) -> UserResponse:
    return UserResponse(
        id=str(user.id),
        telegram_id=user.telegram_id,
        username=user.username,
        full_name=user.full_name,
        is_admin=user.is_admin,
        is_active=user.is_active,
        created_at=user.created_at.isoformat() if user.created_at else None,
    )
