"""Pydantic v2 schemas for financial reports."""

from datetime import date
from typing import Optional

from pydantic import BaseModel, Field


class ExpenseByCategory(BaseModel):
    """Expense breakdown for a single category."""

    category: str
    amount: float = Field(..., ge=0)


class ReportSummary(BaseModel):
    """Financial summary for a given period."""

    period: str = Field(..., pattern=r"^(day|week|month)$")
    period_start: date
    period_end: date
    income_total: float = Field(..., ge=0)
    expense_total: float = Field(..., ge=0)
    profit: float
    expenses_by_category: list[ExpenseByCategory] = Field(default_factory=list)
    top_expense_category: Optional[ExpenseByCategory] = None
    income_by_counterparty: list[dict] = Field(default_factory=list)
    open_debts: float = Field(..., ge=0)
    debts_count: int = Field(default=0, ge=0)
    cashflow_warning: bool = False


class ReportCategoriesResponse(BaseModel):
    """List of expense categories with totals for a period."""

    period: str = Field(..., pattern=r"^(day|week|month)$")
    period_start: date
    period_end: date
    expense_total: float = Field(..., ge=0)
    categories: list[ExpenseByCategory] = Field(default_factory=list)
