"""Pydantic v2 schemas for AI CFO Bot API."""

from api.schemas.transaction import (
    TransactionCreate,
    TransactionUpdate,
    TransactionResponse,
    TransactionList,
)
from api.schemas.debt import (
    DebtCreate,
    DebtUpdate,
    DebtResponse,
)
from api.schemas.report import (
    ExpenseByCategory,
    ReportSummary,
    ReportCategoriesResponse,
)
from api.schemas.business import (
    BusinessCreate,
    BusinessResponse,
)
from api.schemas.ai import (
    AIMessageParseRequest,
    AIMessageParseResponse,
    AIReportRequest,
    AIReportResponse,
)

__all__ = [
    # Transaction
    "TransactionCreate",
    "TransactionUpdate",
    "TransactionResponse",
    "TransactionList",
    # Debt
    "DebtCreate",
    "DebtUpdate",
    "DebtResponse",
    # Report
    "ExpenseByCategory",
    "ReportSummary",
    "ReportCategoriesResponse",
    # Business
    "BusinessCreate",
    "BusinessResponse",
    # AI
    "AIMessageParseRequest",
    "AIMessageParseResponse",
    "AIReportRequest",
    "AIReportResponse",
]
