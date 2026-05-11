"""AI-powered endpoints: message parsing and report commentary."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field

from core.llm import llm_client

router = APIRouter()


class ParseMessageRequest(BaseModel):
    """Request body for parsing a free-text financial message."""

    text: str = Field(..., min_length=1, max_length=4000, description="Free-text financial message")


class GenerateReportRequest(BaseModel):
    """Request body for generating AI report commentary."""

    business_id: str | None = Field(None, description="Business ID")
    period: str = Field(default="month", pattern="^(day|week|month)$")
    income_total: float = Field(default=0.0)
    expense_total: float = Field(default=0.0)
    profit: float = Field(default=0.0)
    expenses_by_category: list[dict] = Field(default_factory=list)
    open_debts: float = Field(default=0.0)
    debts_count: int = Field(default=0)


@router.post("/ai/parse-message")
async def parse_message(body: ParseMessageRequest):
    """Parse a free-text financial message into structured data using LLM."""
    try:
        result = await llm_client.parse_message(body.text)
        return result
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"LLM parsing failed: {str(e)}",
        )


@router.post("/ai/generate-report")
async def generate_report(body: GenerateReportRequest):
    """Generate an AI commentary for a financial report. All financial calculations
    must be done client-side using /reports/summary — this endpoint only produces text."""
    try:
        data = body.model_dump(exclude_none=True)
        commentary = await llm_client.generate_report_commentary(data)
        return {"commentary": commentary}
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"LLM report generation failed: {str(e)}",
        )
