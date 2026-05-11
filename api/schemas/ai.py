"""Pydantic v2 schemas for AI endpoints."""

from typing import Any

from pydantic import BaseModel, Field


class AIMessageParseRequest(BaseModel):
    """Request schema for parsing a natural-language financial message."""

    text: str = Field(..., min_length=1, max_length=5000)


class AIMessageParseResponse(BaseModel):
    """Response schema with parsed transaction data from AI."""

    parsed: dict[str, Any] = Field(
        default_factory=dict,
        description="Parsed transaction fields: type, amount, category, counterparty, date, comment",
    )


class AIReportRequest(BaseModel):
    """Request schema for generating an AI financial report."""

    data: dict[str, Any] = Field(
        ...,
        description="Report summary data to base the AI commentary on",
    )


class AIReportResponse(BaseModel):
    """Response schema with AI-generated financial commentary."""

    commentary: str = Field(
        ...,
        min_length=1,
        description="AI-generated natural-language financial commentary",
    )
