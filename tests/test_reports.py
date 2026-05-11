"""Tests for financial reports and calculations."""

import uuid
from datetime import date, datetime
from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from core.models import Business, Category, Debt, Transaction, User
from core.reports import (
    calculate_summary,
    export_transactions_xlsx,
    get_period_dates,
    get_recent_transactions,
)


class TestPeriodDates:
    """Test period date calculation."""

    @pytest.mark.anyio
    async def test_day_period(self):
        start, end = await get_period_dates("day", date(2026, 5, 11))
        assert start == date(2026, 5, 11)
        assert end == date(2026, 5, 11)

    @pytest.mark.anyio
    async def test_week_period(self):
        # May 11, 2026 is Monday
        start, end = await get_period_dates("week", date(2026, 5, 11))
        assert start == date(2026, 5, 11)  # Monday
        assert end == date(2026, 5, 17)  # Sunday

    @pytest.mark.anyio
    async def test_month_period(self):
        start, end = await get_period_dates("month", date(2026, 5, 11))
        assert start == date(2026, 5, 1)
        assert end == date(2026, 5, 31)

    @pytest.mark.anyio
    async def test_invalid_period(self):
        with pytest.raises(ValueError):
            await get_period_dates("year", date(2026, 5, 11))


class TestCalculateSummary:
    """Test financial summary calculations."""

    @pytest.mark.anyio
    async def test_empty_summary(
        self, db_session: AsyncSession, test_business: Business
    ):
        """Summary with no transactions returns zeros."""
        summary = await calculate_summary(db_session, test_business.id, "month")
        assert summary["income_total"] == 0.0
        assert summary["expense_total"] == 0.0
        assert summary["profit"] == 0.0
        assert summary["open_debts"] == 0.0

    @pytest.mark.anyio
    async def test_basic_summary(
        self,
        db_session: AsyncSession,
        test_business: Business,
        test_user: User,
        test_categories: dict,
    ):
        """Summary with income and expense transactions."""
        # Add income
        tx1 = Transaction(
            id=uuid.uuid4(),
            business_id=test_business.id,
            created_by_user_id=test_user.id,
            type="income",
            amount=Decimal("15000"),
            category_id=test_categories["income_sales"].id,
            transaction_date=date(2026, 5, 11),
            status="confirmed",
        )
        # Add expense
        tx2 = Transaction(
            id=uuid.uuid4(),
            business_id=test_business.id,
            created_by_user_id=test_user.id,
            type="expense",
            amount=Decimal("5000"),
            category_id=test_categories["expense_advertising"].id,
            transaction_date=date(2026, 5, 11),
            status="confirmed",
        )
        db_session.add_all([tx1, tx2])
        await db_session.flush()

        summary = await calculate_summary(db_session, test_business.id, "month")
        assert summary["income_total"] == 15000.0
        assert summary["expense_total"] == 5000.0
        assert summary["profit"] == 10000.0

    @pytest.mark.anyio
    async def test_ignores_pending_rejected(
        self,
        db_session: AsyncSession,
        test_business: Business,
        test_user: User,
        test_categories: dict,
    ):
        """Summary ignores pending and rejected transactions."""
        tx_confirmed = Transaction(
            id=uuid.uuid4(),
            business_id=test_business.id,
            created_by_user_id=test_user.id,
            type="income",
            amount=Decimal("10000"),
            category_id=test_categories["income_sales"].id,
            transaction_date=date(2026, 5, 11),
            status="confirmed",
        )
        tx_pending = Transaction(
            id=uuid.uuid4(),
            business_id=test_business.id,
            created_by_user_id=test_user.id,
            type="income",
            amount=Decimal("50000"),
            transaction_date=date(2026, 5, 11),
            status="pending",
        )
        tx_rejected = Transaction(
            id=uuid.uuid4(),
            business_id=test_business.id,
            created_by_user_id=test_user.id,
            type="income",
            amount=Decimal("100000"),
            transaction_date=date(2026, 5, 11),
            status="rejected",
        )
        db_session.add_all([tx_confirmed, tx_pending, tx_rejected])
        await db_session.flush()

        summary = await calculate_summary(db_session, test_business.id, "month")
        assert summary["income_total"] == 10000.0

    @pytest.mark.anyio
    async def test_expenses_by_category(
        self,
        db_session: AsyncSession,
        test_business: Business,
        test_user: User,
        test_categories: dict,
    ):
        """Expenses grouped by category."""
        transactions = [
            Transaction(
                id=uuid.uuid4(),
                business_id=test_business.id,
                created_by_user_id=test_user.id,
                type="expense",
                amount=Decimal("3000"),
                category_id=test_categories["expense_advertising"].id,
                transaction_date=date(2026, 5, 11),
                status="confirmed",
            ),
            Transaction(
                id=uuid.uuid4(),
                business_id=test_business.id,
                created_by_user_id=test_user.id,
                type="expense",
                amount=Decimal("5000"),
                category_id=test_categories["expense_rent"].id,
                transaction_date=date(2026, 5, 11),
                status="confirmed",
            ),
        ]
        db_session.add_all(transactions)
        await db_session.flush()

        summary = await calculate_summary(db_session, test_business.id, "month")
        cats = summary["expenses_by_category"]
        # Should be sorted by amount descending
        assert len(cats) == 2
        # Rent (5000) should be first
        assert cats[0]["category"] == "Аренда"
        assert cats[0]["amount"] == 5000.0

    @pytest.mark.anyio
    async def test_open_debts(
        self,
        db_session: AsyncSession,
        test_business: Business,
    ):
        """Open debts are counted correctly."""
        debt1 = Debt(
            id=uuid.uuid4(),
            business_id=test_business.id,
            direction="client_owes_us",
            amount=Decimal("15000"),
            status="open",
        )
        debt2 = Debt(
            id=uuid.uuid4(),
            business_id=test_business.id,
            direction="client_owes_us",
            amount=Decimal("7000"),
            status="paid",
        )
        db_session.add_all([debt1, debt2])
        await db_session.flush()

        summary = await calculate_summary(db_session, test_business.id, "month")
        assert summary["open_debts"] == 15000.0
        assert summary["debts_count"] == 1


class TestExportXlsx:
    """Test XLSX export."""

    @pytest.mark.anyio
    async def test_export_empty(
        self, db_session: AsyncSession, test_business: Business
    ):
        """Export works with no transactions."""
        data = await export_transactions_xlsx(db_session, test_business.id)
        assert len(data) > 0
        # Check magic bytes for XLSX (ZIP file)
        assert data[:2] == b"PK"

    @pytest.mark.anyio
    async def test_export_with_data(
        self,
        db_session: AsyncSession,
        test_business: Business,
        test_user: User,
        test_categories: dict,
    ):
        """Export with transactions produces valid XLSX."""
        tx = Transaction(
            id=uuid.uuid4(),
            business_id=test_business.id,
            created_by_user_id=test_user.id,
            type="income",
            amount=Decimal("12345.67"),
            category_id=test_categories["income_sales"].id,
            transaction_date=date(2026, 5, 11),
            status="confirmed",
            comment="Test income",
        )
        db_session.add(tx)
        await db_session.flush()

        data = await export_transactions_xlsx(db_session, test_business.id)
        assert len(data) > 0
        assert data[:2] == b"PK"  # Valid XLSX


class TestRecentTransactions:
    """Test recent transactions retrieval."""

    @pytest.mark.anyio
    async def test_recent_empty(
        self, db_session: AsyncSession, test_business: Business
    ):
        """Empty result for no transactions."""
        result = await get_recent_transactions(db_session, test_business.id)
        assert result == []

    @pytest.mark.anyio
    async def test_recent_returns_latest(
        self,
        db_session: AsyncSession,
        test_business: Business,
        test_user: User,
        test_categories: dict,
    ):
        """Recent transactions are returned in correct order."""
        tx1 = Transaction(
            id=uuid.uuid4(),
            business_id=test_business.id,
            created_by_user_id=test_user.id,
            type="income",
            amount=Decimal("100"),
            category_id=test_categories["income_sales"].id,
            transaction_date=date(2026, 5, 10),
            status="confirmed",
        )
        tx2 = Transaction(
            id=uuid.uuid4(),
            business_id=test_business.id,
            created_by_user_id=test_user.id,
            type="expense",
            amount=Decimal("200"),
            category_id=test_categories["expense_advertising"].id,
            transaction_date=date(2026, 5, 11),
            status="confirmed",
        )
        db_session.add_all([tx1, tx2])
        await db_session.flush()

        result = await get_recent_transactions(db_session, test_business.id, limit=10)
        assert len(result) == 2
        # Most recent first
        assert result[0]["date"] == "2026-05-11"
        assert result[1]["date"] == "2026-05-10"
