"""AI routes — parsing, classification, question answering, report generation."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_current_business, get_db
from core.llm import llm_client
from core.reports import (
    calculate_summary,
    compare_periods,
    detect_anomalies,
)

router = APIRouter()


# ── Schemas ────────────────────────────────────


class ParseMessageRequest(BaseModel):
    """Request body for parsing a free-text message."""
    text: str = Field(..., min_length=1, max_length=2000)


class ParseMessageResponse(BaseModel):
    """Structured JSON result of message parsing."""
    intent: str
    type: str | None = None
    amount: float | None = None
    currency: str = "RUB"
    category_hint: str | None = None
    counterparty_name: str | None = None
    date: str | None = None
    comment: str | None = None
    confidence: float = 0.0
    needs_confirmation: bool = True
    direction: str | None = None
    due_date: str | None = None
    question: str | None = None
    category_filter: str | None = None
    period_hint: str | None = None


class GenerateReportRequest(BaseModel):
    """Request body for generating an AI report commentary."""
    business_id: UUID
    period: str = Field(default="month", pattern="^(day|week|month)$")


class AskQuestionRequest(BaseModel):
    """Request body for asking a free-form question."""
    business_id: UUID
    question: str = Field(..., min_length=1, max_length=2000)


class SuggestCategoryRequest(BaseModel):
    """Request body for category suggestion."""
    business_id: UUID
    description: str
    amount: float


# ── Routes ─────────────────────────────────────


@router.post("/ai/parse-message", response_model=ParseMessageResponse)
async def parse_message(body: ParseMessageRequest) -> dict:
    """Parse a free-text message into structured JSON via LLM."""
    result = await llm_client.parse_message(body.text)
    return ParseMessageResponse(**result).model_dump()


@router.post("/ai/generate-report")
async def generate_report(body: GenerateReportRequest, db: AsyncSession = Depends(get_db)) -> dict:
    """Generate an AI commentary for a financial report."""
    await get_current_business(body.business_id, db)

    summary = await calculate_summary(db, body.business_id, body.period)
    ai_text = await llm_client.generate_report_commentary(summary)

    return {
        "business_id": str(body.business_id),
        "period": body.period,
        "summary": summary,
        "ai_commentary": ai_text,
    }


@router.post("/ai/ask-question")
async def ask_question(body: AskQuestionRequest, db: AsyncSession = Depends(get_db)) -> dict:
    """Answer a free-form question about business finances."""
    await get_current_business(body.business_id, db)

    # Gather context: summary, recent transactions, debts, categories
    summary = await calculate_summary(db, body.business_id, "month")
    comparison = await compare_periods(db, body.business_id, "month")
    anomalies = await detect_anomalies(db, body.business_id)
    from core.reports import get_recent_transactions
    recent = await get_recent_transactions(db, body.business_id, 10)

    context = {
        "summary": summary,
        "comparison": comparison,
        "anomalies": anomalies["anomalies"][:5],
        "recent_transactions": recent,
    }

    answer = await llm_client.ask_question(body.question, context)

    return {
        "business_id": str(body.business_id),
        "question": body.question,
        "answer": answer,
        "context": context,
    }


@router.post("/ai/suggest-category")
async def suggest_category(body: SuggestCategoryRequest, db: AsyncSession = Depends(get_db)) -> dict:
    """Suggest a category for a transaction."""
    from core.models import Category
    from sqlalchemy import select

    # Get existing categories
    result = await db.execute(
        select(Category.name).where(Category.business_id == body.business_id)
    )
    existing = [row.name for row in result]

    suggestion = await llm_client.suggest_category(
        body.description, body.amount, existing
    )

    return {
        "business_id": str(body.business_id),
        "description": body.description,
        "amount": body.amount,
        "suggestion": suggestion,
    }


@router.get("/ai/anomalies")
async def get_anomalies(
    business_id: UUID = Query(..., description="Business ID"),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Detect financial anomalies for a business."""
    await get_current_business(business_id, db)
    return await detect_anomalies(db, business_id)


@router.get("/ai/compare")
async def compare_months(
    business_id: UUID = Query(..., description="Business ID"),
    period: str = Query(default="month", pattern="^(day|week|month)$"),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Compare current period with previous period."""
    await get_current_business(business_id, db)
    return await compare_periods(db, business_id, period)
