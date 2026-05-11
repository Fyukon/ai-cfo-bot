"""Debt CRUD routes."""

from datetime import date
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_business, get_db
from core.models import Counterparty, Debt

router = APIRouter()


# ── Schemas ────────────────────────────────────


class DebtCreateRequest(BaseModel):
    """Request body for creating a debt."""

    counterparty_id: UUID | None = None
    counterparty_name: str | None = Field(None, max_length=255)
    direction: str = Field(..., pattern="^(client_owes_us|we_owe_client)$")
    amount: Decimal = Field(..., gt=0, max_digits=14, decimal_places=2)
    currency: str = Field(default="RUB", max_length=10)
    due_date: date | None = None
    comment: str | None = Field(None, max_length=2000)


class DebtUpdateRequest(BaseModel):
    """Request body for updating a debt."""

    status: str | None = Field(None, pattern="^(open|paid|cancelled)$")
    amount: Decimal | None = Field(None, gt=0, max_digits=14, decimal_places=2)
    due_date: date | None = None
    comment: str | None = Field(None, max_length=2000)


class DebtResponse(BaseModel):
    """Response schema for a debt."""

    id: str
    business_id: str
    counterparty_id: str | None = None
    counterparty_name: str | None = None
    direction: str
    amount: float
    currency: str
    due_date: str | None = None
    status: str
    comment: str | None = None
    created_at: str | None = None

    model_config = {"from_attributes": True}


class DebtListResponse(BaseModel):
    """Response schema for debt list."""

    items: list[DebtResponse]
    total: int


def _debt_to_response(debt: Debt, cp_name: str | None = None) -> DebtResponse:
    """Convert a Debt ORM object to a response."""
    return DebtResponse(
        id=str(debt.id),
        business_id=str(debt.business_id),
        counterparty_id=str(debt.counterparty_id) if debt.counterparty_id else None,
        counterparty_name=cp_name,
        direction=debt.direction,
        amount=float(debt.amount),
        currency=debt.currency,
        due_date=debt.due_date.isoformat() if debt.due_date else None,
        status=debt.status,
        comment=debt.comment,
        created_at=debt.created_at.isoformat() if debt.created_at else None,
    )


# ── Routes ─────────────────────────────────────


@router.post("/debts", response_model=DebtResponse, status_code=status.HTTP_201_CREATED)
async def create_debt(
    body: DebtCreateRequest,
    business_id: UUID = Query(..., description="Business ID"),
    db: AsyncSession = Depends(get_db),
):
    """Create a new debt record."""
    business = await get_current_business(business_id, db)

    # Resolve counterparty
    counterparty_id = body.counterparty_id
    counterparty_name = body.counterparty_name
    if counterparty_name and not counterparty_id:
        result = await db.execute(
            select(Counterparty).where(
                Counterparty.business_id == business.id,
                Counterparty.name == counterparty_name,
            )
        )
        cp = result.scalar_one_or_none()
        if cp is None:
            cp = Counterparty(business_id=business.id, name=counterparty_name)
            db.add(cp)
            await db.flush()
            await db.refresh(cp)
        counterparty_id = cp.id

    debt = Debt(
        business_id=business.id,
        counterparty_id=counterparty_id,
        direction=body.direction,
        amount=body.amount,
        currency=body.currency,
        due_date=body.due_date,
        comment=body.comment,
    )
    db.add(debt)
    await db.flush()
    await db.refresh(debt)

    return _debt_to_response(debt, counterparty_name)


@router.get("/debts", response_model=DebtListResponse)
async def list_debts(
    business_id: UUID = Query(..., description="Business ID"),
    status: str | None = Query(default=None, pattern="^(open|paid|cancelled)$"),
    db: AsyncSession = Depends(get_db),
):
    """List debts for a business with optional status filter."""
    await get_current_business(business_id, db)

    base_query = select(Debt).where(Debt.business_id == business_id)
    count_query = select(func.count(Debt.id)).where(Debt.business_id == business_id)

    if status:
        base_query = base_query.where(Debt.status == status)
        count_query = count_query.where(Debt.status == status)

    base_query = base_query.order_by(Debt.created_at.desc())

    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    result = await db.execute(base_query)
    debts = result.scalars().all()

    # Fetch counterparty names
    cp_ids = {d.counterparty_id for d in debts if d.counterparty_id}
    cp_map: dict[UUID, str] = {}
    if cp_ids:
        cp_result = await db.execute(
            select(Counterparty.id, Counterparty.name).where(Counterparty.id.in_(cp_ids))
        )
        cp_map = {row.id: row.name for row in cp_result}

    items = [_debt_to_response(d, cp_map.get(d.counterparty_id)) for d in debts]

    return DebtListResponse(items=items, total=total)


@router.patch("/debts/{debt_id}", response_model=DebtResponse)
async def update_debt(
    debt_id: UUID,
    body: DebtUpdateRequest,
    db: AsyncSession = Depends(get_db),
):
    """Update debt status, amount, due_date, or comment."""
    result = await db.execute(select(Debt).where(Debt.id == debt_id))
    debt = result.scalar_one_or_none()
    if debt is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Debt '{debt_id}' not found",
        )

    if body.status is not None:
        debt.status = body.status
    if body.amount is not None:
        debt.amount = body.amount
    if body.due_date is not None:
        debt.due_date = body.due_date
    if body.comment is not None:
        debt.comment = body.comment

    await db.flush()
    await db.refresh(debt)

    cp_name = None
    if debt.counterparty_id:
        cp_result = await db.execute(
            select(Counterparty.name).where(Counterparty.id == debt.counterparty_id)
        )
        cp_name = cp_result.scalar_one_or_none()

    return _debt_to_response(debt, cp_name)
