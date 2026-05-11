"""XLSX export route."""

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_business, get_db
from core.reports import export_transactions_xlsx

router = APIRouter()


@router.get("/export/xlsx")
async def export_xlsx(
    business_id: UUID = Query(..., description="Business ID"),
    period_start: date | None = Query(default=None, description="Start date (YYYY-MM-DD)"),
    period_end: date | None = Query(default=None, description="End date (YYYY-MM-DD)"),
    db: AsyncSession = Depends(get_db),
):
    """Export transactions as an XLSX file for a given period."""
    await get_current_business(business_id, db)

    xlsx_bytes = await export_transactions_xlsx(
        db,
        business_id,
        start_date=period_start,
        end_date=period_end,
    )

    start_str = period_start.isoformat() if period_start else "all"
    end_str = period_end.isoformat() if period_end else "all"
    filename = f"transactions_{business_id}_{start_str}_to_{end_str}.xlsx"

    return StreamingResponse(
        content=iter([xlsx_bytes]),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
