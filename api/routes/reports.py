"""Financial report routes — all calculations use SQL via core.reports."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_business, get_db
from core.models import Category, Transaction
from core.reports import calculate_summary, get_period_dates, get_recent_transactions

router = APIRouter()


@router.get("/reports/summary")
async def report_summary(
    business_id: UUID = Query(..., description="Business ID"),
    period: str = Query(default="month", pattern="^(day|week|month)$"),
    db: AsyncSession = Depends(get_db),
):
    """Get financial summary: income, expense, profit, debts for a period."""
    await get_current_business(business_id, db)
    summary = await calculate_summary(db, business_id, period)
    return summary


@router.get("/reports/categories")
async def report_categories(
    business_id: UUID = Query(..., description="Business ID"),
    period: str = Query(default="month", pattern="^(day|week|month)$"),
    db: AsyncSession = Depends(get_db),
):
    """Get expenses grouped by category for a period."""
    await get_current_business(business_id, db)
    start_date, end_date = await get_period_dates(period)

    result = await db.execute(
        select(
            Category.name,
            func.coalesce(func.sum(Transaction.amount), 0).label("total"),
        )
        .join(Transaction, Transaction.category_id == Category.id)
        .where(
            Transaction.business_id == business_id,
            Transaction.type == "expense",
            Transaction.status == "confirmed",
            Transaction.transaction_date >= start_date,
            Transaction.transaction_date <= end_date,
        )
        .group_by(Category.name)
        .order_by(func.sum(Transaction.amount).desc())
    )

    categories = [
        {"category": row.name, "amount": float(row.total)}
        for row in result
    ]

    return {
        "period": period,
        "period_start": start_date.isoformat(),
        "period_end": end_date.isoformat(),
        "categories": categories,
    }


@router.get("/reports/cashflow")
async def report_cashflow(
    business_id: UUID = Query(..., description="Business ID"),
    period: str = Query(default="month", pattern="^(day|week|month)$"),
    db: AsyncSession = Depends(get_db),
):
    """Get income/expense by week or month for chart data."""
    await get_current_business(business_id, db)
    start_date, end_date = await get_period_dates(period)

    # Determine grouping: for month → weekly buckets, for week → daily buckets
    if period == "month":
        # Group by week (ISO week number)
        result = await db.execute(
            select(
                func.date_trunc("week", Transaction.transaction_date).label("week_start"),
                Transaction.type,
                func.coalesce(func.sum(Transaction.amount), 0).label("total"),
            )
            .where(
                Transaction.business_id == business_id,
                Transaction.status == "confirmed",
                Transaction.transaction_date >= start_date,
                Transaction.transaction_date <= end_date,
            )
            .group_by("week_start", Transaction.type)
            .order_by("week_start")
        )
    else:
        # Group by day
        result = await db.execute(
            select(
                Transaction.transaction_date.label("day"),
                Transaction.type,
                func.coalesce(func.sum(Transaction.amount), 0).label("total"),
            )
            .where(
                Transaction.business_id == business_id,
                Transaction.status == "confirmed",
                Transaction.transaction_date >= start_date,
                Transaction.transaction_date <= end_date,
            )
            .group_by("day", Transaction.type)
            .order_by("day")
        )

    # Build chart-friendly structure
    buckets: dict[str, dict[str, float]] = {}
    for row in result:
        if period == "month":
            key = row.week_start.isoformat() if row.week_start else "unknown"
        else:
            key = row.day.isoformat() if row.day else "unknown"

        if key not in buckets:
            buckets[key] = {"income": 0.0, "expense": 0.0}
        buckets[key][row.type] = float(row.total)

    chart_data = [
        {"date": k, "income": v["income"], "expense": v["expense"]}
        for k, v in sorted(buckets.items())
    ]

    return {
        "period": period,
        "period_start": start_date.isoformat(),
        "period_end": end_date.isoformat(),
        "data": chart_data,
    }


@router.get("/reports/recent")
async def report_recent(
    business_id: UUID = Query(..., description="Business ID"),
    limit: int = Query(default=10, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """Get recent confirmed transactions for a business."""
    await get_current_business(business_id, db)
    transactions = await get_recent_transactions(db, business_id, limit)
    return {"business_id": str(business_id), "transactions": transactions}
