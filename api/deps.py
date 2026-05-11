"""Dependency injection for FastAPI routes."""

from uuid import UUID

from fastapi import Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_session
from core.models import Business


async def get_db() -> AsyncSession:
    """Yield an async database session (re-export from core)."""
    async for session in get_session():
        yield session


async def get_current_business(
    business_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> Business:
    """Fetch a business by ID or raise 404."""
    result = await db.execute(
        select(Business).where(Business.id == business_id)
    )
    business = result.scalar_one_or_none()
    if business is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Business '{business_id}' not found",
        )
    return business
