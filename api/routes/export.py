"""XLSX export route."""

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_business, get_db
from core.reports import export_transactions_xlsx, get_period_dates

router = APIRouter()


@router.get("/export/xlsx")
async def export_xlsx(
    business_id: UUID = Query(..., description="Business ID"),
    period: str | None = Query(default=None, pattern="^(day|week|month|all)$", description="Predefined period"),
    period_start: date | None = Query(default=None, description="Start date (YYYY-MM-DD)"),
    period_end: date | None = Query(default=None, description="End date (YYYY-MM-DD)"),
    db: AsyncSession = Depends(get_db),
):
    await get_current_business(business_id, db)

    start_date = period_start
    end_date = period_end

    if period and period != "all":
        start_date, end_date = await get_period_dates(period)

    xlsx_bytes = await export_transactions_xlsx(
        db,
        business_id,
        start_date=start_date,
        end_date=end_date,
    )

    if start_date and end_date:
        start_str = start_date.isoformat()
        end_str = end_date.isoformat()
    else:
        start_str = "all"
        end_str = "all"
    filename = f"transactions_{business_id}_{start_str}_to_{end_str}.xlsx"

    return StreamingResponse(
        content=iter([xlsx_bytes]),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
