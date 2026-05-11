"""File upload and import routes for CSV/XLSX bank statements."""

import os
from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_business, get_db
from core.config import settings
from core.models import Transaction, UploadedFile
from core.parser import statement_parser

router = APIRouter()

UPLOAD_DIR = "/app/uploads"


def _ensure_upload_dir():
    """Ensure the upload directory exists."""
    os.makedirs(UPLOAD_DIR, exist_ok=True)


@router.post("/files/upload")
async def upload_file(
    file: UploadFile,
    business_id: UUID = Query(..., description="Business ID"),
    user_id: UUID = Query(..., description="User ID uploading the file"),
    db: AsyncSession = Depends(get_db),
):
    """Upload a CSV or XLSX file, parse it, and return an import preview."""
    business = await get_current_business(business_id, db)

    # Validate file extension
    filename = file.filename or "unnamed"
    fmt = statement_parser.detect_format(filename)
    if fmt == "unknown":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file format. Only CSV and XLSX are allowed.",
        )

    # Read file content
    content = await file.read()

    # Validate content
    is_valid, error_msg = statement_parser.validate_content(content, filename)
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=error_msg,
        )

    # Check file size
    max_size = settings.max_file_size_mb * 1024 * 1024
    if len(content) > max_size:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum size of {settings.max_file_size_mb} MB.",
        )

    # Save file to disk
    _ensure_upload_dir()
    storage_path = os.path.join(UPLOAD_DIR, f"{business.id}_{filename}")
    with open(storage_path, "wb") as f:
        f.write(content)

    # Parse the file
    if fmt == "csv":
        parsed_rows = statement_parser.parse_csv(content)
    else:
        parsed_rows = statement_parser.parse_xlsx(content)

    if not parsed_rows:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File parsed successfully but no valid rows found.",
        )

    # Create UploadedFile record
    uploaded = UploadedFile(
        business_id=business.id,
        uploaded_by_user_id=user_id,
        filename=filename,
        mime_type=file.content_type,
        storage_path=storage_path,
        status="uploaded",
        rows_total=len(parsed_rows),
        rows_imported=0,
    )
    db.add(uploaded)
    await db.flush()
    await db.refresh(uploaded)

    # Return preview (first 20 rows)
    preview = [
        {
            "type": row["type"],
            "amount": float(row["amount"]),
            "description": row.get("description", ""),
            "date": row["date"].isoformat() if isinstance(row["date"], date) else str(row["date"]),
        }
        for row in parsed_rows[:20]
    ]

    return {
        "file_id": str(uploaded.id),
        "filename": filename,
        "status": "uploaded",
        "rows_total": len(parsed_rows),
        "rows_preview": preview,
    }


@router.get("/files/{file_id}/status")
async def get_file_status(
    file_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    """Check the import status of an uploaded file."""
    result = await db.execute(
        select(UploadedFile).where(UploadedFile.id == file_id)
    )
    uploaded = result.scalar_one_or_none()
    if uploaded is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"File '{file_id}' not found",
        )

    return {
        "file_id": str(uploaded.id),
        "filename": uploaded.filename,
        "status": uploaded.status,
        "rows_total": uploaded.rows_total,
        "rows_imported": uploaded.rows_imported,
        "error_message": uploaded.error_message,
    }


@router.post("/files/{file_id}/import")
async def import_file(
    file_id: UUID,
    user_id: UUID = Query(..., description="User ID performing the import"),
    db: AsyncSession = Depends(get_db),
):
    """Import parsed rows from an uploaded file into transactions."""
    result = await db.execute(
        select(UploadedFile).where(UploadedFile.id == file_id)
    )
    uploaded = result.scalar_one_or_none()
    if uploaded is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"File '{file_id}' not found",
        )

    if uploaded.status not in ("uploaded", "failed"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"File is in '{uploaded.status}' state, cannot import.",
        )

    if not uploaded.storage_path or not os.path.exists(uploaded.storage_path):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file no longer exists on disk.",
        )

    # Mark as processing
    uploaded.status = "processing"
    await db.flush()

    try:
        # Re-parse the file
        with open(uploaded.storage_path, "rb") as f:
            content = f.read()

        fmt = statement_parser.detect_format(uploaded.filename or "")
        if fmt == "csv":
            parsed_rows = statement_parser.parse_csv(content)
        else:
            parsed_rows = statement_parser.parse_xlsx(content)

        imported_count = 0
        for row in parsed_rows:
            tx_date = row.get("date")
            if isinstance(tx_date, str):
                from datetime import datetime as dt
                try:
                    tx_date = dt.strptime(tx_date, "%Y-%m-%d").date()
                except ValueError:
                    tx_date = date.today()
            if not isinstance(tx_date, date):
                tx_date = date.today()

            tx = Transaction(
                business_id=uploaded.business_id,
                created_by_user_id=user_id,
                type=row.get("type", "expense"),
                amount=row.get("amount", 0),
                currency="RUB",
                transaction_date=tx_date,
                comment=row.get("description", ""),
                source="file_import",
                status="confirmed",
            )
            db.add(tx)
            imported_count += 1

        uploaded.status = "processed"
        uploaded.rows_imported = imported_count
        await db.flush()

        return {
            "file_id": str(uploaded.id),
            "status": "processed",
            "rows_total": uploaded.rows_total,
            "rows_imported": imported_count,
        }

    except Exception as e:
        uploaded.status = "failed"
        uploaded.error_message = str(e)
        await db.flush()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Import failed: {str(e)}",
        )
