"""Transaction CRUD routes."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select, func, or_
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_business, get_db
from core.models import Counterparty, Transaction

router = APIRouter()


class TransactionCreateRequest(BaseModel):
    type: str = Field(..., pattern="^(income|expense)$")
    amount: Decimal = Field(..., gt=0, max_digits=14, decimal_places=2)
    currency: str = Field(default="RUB", max_length=10)
    category_id: UUID | None = None
    counterparty_name: str | None = Field(None, max_length=255)
    transaction_date: date = Field(...)
    comment: str | None = Field(None, max_length=2000)
    source: str = Field(default="manual_text", pattern="^(manual_text|file_import|admin)$")
    raw_text: str | None = None
    ai_confidence: Decimal | None = Field(None, ge=0, le=1, max_digits=4, decimal_places=3)


class TransactionUpdateRequest(BaseModel):
    category_id: UUID | None = None
    comment: str | None = Field(None, max_length=2000)
    status: str | None = Field(None, pattern="^(pending|confirmed|rejected)$")


class TransactionResponse(BaseModel):
    id: str
    business_id: str
    created_by_user_id: str
    type: str
    amount: float
    currency: str
    category_id: str | None = None
    counterparty_id: str | None = None
    counterparty_name: str | None = None
    transaction_date: str
    comment: str | None = None
    source: str
    status: str
    created_at: str | None = None

    model_config = {"from_attributes": True}


class TransactionListResponse(BaseModel):
    items: list[TransactionResponse]
    total: int
    limit: int
    offset: int


async def _get_or_create_counterparty(
    db: AsyncSession,
    business_id: UUID,
    name: str,
) -> Counterparty:
    result = await db.execute(
        select(Counterparty).where(
            Counterparty.business_id == business_id,
            Counterparty.name == name,
        )
    )
    counterparty = result.scalar_one_or_none()
    if counterparty is None:
        counterparty = Counterparty(
            business_id=business_id,
            name=name,
        )
        db.add(counterparty)
        await db.flush()
        await db.refresh(counterparty)
    return counterparty


def _tx_to_response(tx: Transaction, cp_name: str | None = None) -> TransactionResponse:
    return TransactionResponse(
        id=str(tx.id),
        business_id=str(tx.business_id),
        created_by_user_id=str(tx.created_by_user_id),
        type=tx.type,
        amount=float(tx.amount),
        currency=tx.currency,
        category_id=str(tx.category_id) if tx.category_id else None,
        counterparty_id=str(tx.counterparty_id) if tx.counterparty_id else None,
        counterparty_name=cp_name,
        transaction_date=tx.transaction_date.isoformat(),
        comment=tx.comment,
        source=tx.source,
        status=tx.status,
        created_at=tx.created_at.isoformat() if tx.created_at else None,
    )


@router.post("/transactions", response_model=TransactionResponse, status_code=status.HTTP_201_CREATED)
async def create_transaction(
    body: TransactionCreateRequest,
    business_id: UUID = Query(..., description="Business ID"),
    user_id: UUID = Query(..., description="User ID creating the transaction"),
    db: AsyncSession = Depends(get_db),
):
    business = await get_current_business(business_id, db)

    counterparty_id = None
    counterparty_name = body.counterparty_name
    if counterparty_name:
        counterparty = await _get_or_create_counterparty(db, business.id, counterparty_name)
        counterparty_id = counterparty.id

    tx = Transaction(
        business_id=business.id,
        created_by_user_id=user_id,
        type=body.type,
        amount=body.amount,
        currency=body.currency,
        category_id=body.category_id,
        counterparty_id=counterparty_id,
        transaction_date=body.transaction_date,
        comment=body.comment,
        source=body.source,
        raw_text=body.raw_text,
        ai_confidence=body.ai_confidence,
    )
    db.add(tx)
    await db.flush()
    await db.refresh(tx)

    return _tx_to_response(tx, counterparty_name)


@router.get("/transactions", response_model=TransactionListResponse)
async def list_transactions(
    business_id: UUID = Query(..., description="Business ID"),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    status: str | None = Query(default=None, pattern="^(pending|confirmed|rejected)$"),
    type: str | None = Query(default=None, pattern="^(income|expense)$"),
    date_from: date | None = Query(default=None, description="Start date filter (YYYY-MM-DD)"),
    date_to: date | None = Query(default=None, description="End date filter (YYYY-MM-DD)"),
    search: str | None = Query(default=None, description="Search in comment and counterparty name"),
    db: AsyncSession = Depends(get_db),
):
    await get_current_business(business_id, db)

    base_query = select(Transaction).where(Transaction.business_id == business_id)
    count_query = select(func.count(Transaction.id)).where(Transaction.business_id == business_id)

    if status:
        base_query = base_query.where(Transaction.status == status)
        count_query = count_query.where(Transaction.status == status)

    if type:
        base_query = base_query.where(Transaction.type == type)
        count_query = count_query.where(Transaction.type == type)

    if date_from:
        base_query = base_query.where(Transaction.transaction_date >= date_from)
        count_query = count_query.where(Transaction.transaction_date >= date_from)

    if date_to:
        base_query = base_query.where(Transaction.transaction_date <= date_to)
        count_query = count_query.where(Transaction.transaction_date <= date_to)

    if search:
        counterparty_ids = []
        cp_result = await db.execute(
            select(Counterparty.id).where(
                Counterparty.business_id == business_id,
                Counterparty.name.ilike(f"%{search}%"),
            )
        )
        counterparty_ids = [row.id for row in cp_result]

        search_filter = Transaction.comment.ilike(f"%{search}%")
        if counterparty_ids:
            search_filter = or_(search_filter, Transaction.counterparty_id.in_(counterparty_ids))

        base_query = base_query.where(search_filter)
        count_query = count_query.where(search_filter)

    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    base_query = (
        base_query
        .order_by(Transaction.transaction_date.desc(), Transaction.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    result = await db.execute(base_query)
    transactions = result.scalars().all()

    cp_ids = {tx.counterparty_id for tx in transactions if tx.counterparty_id}
    cp_map: dict[UUID, str] = {}
    if cp_ids:
        cp_result = await db.execute(
            select(Counterparty.id, Counterparty.name).where(Counterparty.id.in_(cp_ids))
        )
        cp_map = {row.id: row.name for row in cp_result}

    items = [_tx_to_response(tx, cp_map.get(tx.counterparty_id)) for tx in transactions]

    return TransactionListResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/transactions/{transaction_id}", response_model=TransactionResponse)
async def get_transaction(
    transaction_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Transaction).where(Transaction.id == transaction_id)
    )
    tx = result.scalar_one_or_none()
    if tx is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Transaction '{transaction_id}' not found",
        )

    cp_name = None
    if tx.counterparty_id:
        cp_result = await db.execute(
            select(Counterparty.name).where(Counterparty.id == tx.counterparty_id)
        )
        cp_name = cp_result.scalar_one_or_none()

    return _tx_to_response(tx, cp_name)


@router.patch("/transactions/{transaction_id}", response_model=TransactionResponse)
async def update_transaction(
    transaction_id: UUID,
    body: TransactionUpdateRequest,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Transaction).where(Transaction.id == transaction_id)
    )
    tx = result.scalar_one_or_none()
    if tx is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Transaction '{transaction_id}' not found",
        )

    if body.category_id is not None:
        tx.category_id = body.category_id
    if body.comment is not None:
        tx.comment = body.comment
    if body.status is not None:
        tx.status = body.status

    await db.flush()
    await db.refresh(tx)

    cp_name = None
    if tx.counterparty_id:
        cp_result = await db.execute(
            select(Counterparty.name).where(Counterparty.id == tx.counterparty_id)
        )
        cp_name = cp_result.scalar_one_or_none()

    return _tx_to_response(tx, cp_name)


@router.delete("/transactions/{transaction_id}", status_code=status.HTTP_200_OK)
async def delete_transaction(
    transaction_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Transaction).where(Transaction.id == transaction_id)
    )
    tx = result.scalar_one_or_none()
    if tx is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Transaction '{transaction_id}' not found",
        )

    tx.status = "rejected"
    await db.flush()

    return {"detail": "Transaction soft-deleted (status set to rejected)", "id": str(transaction_id)}
