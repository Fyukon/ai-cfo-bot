"""Tests for debt CRUD and ownership validation."""

import uuid
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select, text, inspect
from sqlalchemy.ext.asyncio import AsyncSession

from core.models import (
    Base,
    Business,
    BusinessMember,
    Category,
    Counterparty,
    Debt,
    Transaction,
    User,
)
from api.routes.debts import _debt_to_response


class TestDebtOwnership:
    @pytest.mark.asyncio
    async def test_debt_belongs_to_correct_business(self, db_session: AsyncSession, test_business: Business):
        debt = Debt(
            id=uuid.uuid4(),
            business_id=test_business.id,
            direction="client_owes_us",
            amount=Decimal("5000.00"),
            currency="RUB",
            status="open",
        )
        db_session.add(debt)
        await db_session.flush()

        result = await db_session.execute(
            select(Debt).where(
                Debt.id == debt.id,
                Debt.business_id == test_business.id,
            )
        )
        found = result.scalar_one_or_none()
        assert found is not None
        assert found.amount == Decimal("5000.00")

    @pytest.mark.asyncio
    async def test_debt_not_found_in_wrong_business(self, db_session: AsyncSession, test_business: Business):
        debt = Debt(
            id=uuid.uuid4(),
            business_id=test_business.id,
            direction="client_owes_us",
            amount=Decimal("5000.00"),
            currency="RUB",
        )
        db_session.add(debt)
        await db_session.flush()

        result = await db_session.execute(
            select(Debt).where(
                Debt.id == debt.id,
                Debt.business_id == uuid.uuid4(),
            )
        )
        found = result.scalar_one_or_none()
        assert found is None


class TestDebtToResponse:
    def test_basic_conversion(self):
        debt = Debt(
            id=uuid.uuid4(),
            business_id=uuid.uuid4(),
            direction="client_owes_us",
            amount=Decimal("10000.00"),
            currency="RUB",
            status="open",
        )
        resp = _debt_to_response(debt, "ИП Иванов")
        assert resp.id == str(debt.id)
        assert resp.amount == 10000.0
        assert resp.counterparty_name == "ИП Иванов"
        assert resp.status == "open"

    def test_due_date(self):
        debt = Debt(
            id=uuid.uuid4(),
            business_id=uuid.uuid4(),
            direction="we_owe_client",
            amount=Decimal("5000.00"),
            due_date=date(2026, 6, 1),
            currency="RUB",
            status="open",
        )
        resp = _debt_to_response(debt)
        assert resp.due_date == "2026-06-01"


class TestCategoryUniqueness:
    @pytest.mark.asyncio
    async def test_duplicate_category_name_prevented(self, db_session: AsyncSession, test_business: Business):
        cat1 = Category(
            id=uuid.uuid4(),
            business_id=test_business.id,
            type="expense",
            code="test",
            name="Тестовая категория",
        )
        db_session.add(cat1)
        await db_session.flush()

        cat2 = Category(
            id=uuid.uuid4(),
            business_id=test_business.id,
            type="expense",
            code="test2",
            name="Тестовая категория",
        )
        db_session.add(cat2)
        with pytest.raises(Exception):
            await db_session.flush()


class TestModelIndexes:
    @pytest.mark.asyncio
    async def test_transactions_indexes_exist(self, db_session: AsyncSession):
        engine = db_session.get_bind()
        def _check():
            inspector = inspect(engine.sync_engine)
            indexes = inspector.get_indexes("transactions")
            index_names = {idx["name"] for idx in indexes}
            return "ix_transactions_biz_date" in index_names or "ix_transactions_status" in index_names
        assert _check()

    @pytest.mark.asyncio
    async def test_debts_indexes_exist(self, db_session: AsyncSession):
        engine = db_session.get_bind()
        def _check():
            inspector = inspect(engine.sync_engine)
            indexes = inspector.get_indexes("debts")
            return len(indexes) > 0
        assert _check()

    @pytest.mark.asyncio
    async def test_categories_unique_constraint(self, db_session: AsyncSession):
        engine = db_session.get_bind()
        def _check():
            inspector = inspect(engine.sync_engine)
            constraints = inspector.get_unique_constraints("categories")
            constraint_names = {c["name"] for c in constraints}
            return "uq_category_name" in constraint_names
        assert _check()


class TestTransactionSearch:
    @pytest.mark.asyncio
    async def test_search_transactions_by_comment(self, db_session: AsyncSession, test_business: Business, test_user: User):
        tx = Transaction(
            id=uuid.uuid4(),
            business_id=test_business.id,
            created_by_user_id=test_user.id,
            type="expense",
            amount=Decimal("1500.00"),
            transaction_date=date(2026, 5, 10),
            comment="Реклама в Instagram",
            status="confirmed",
        )
        db_session.add(tx)
        await db_session.flush()

        result = await db_session.execute(
            select(Transaction).where(
                Transaction.business_id == test_business.id,
                Transaction.comment.ilike("%instagram%"),
            )
        )
        found = result.scalars().all()
        assert len(found) == 1

    @pytest.mark.asyncio
    async def test_filter_by_type(self, db_session: AsyncSession, test_business: Business, test_user: User):
        tx_income = Transaction(
            id=uuid.uuid4(),
            business_id=test_business.id,
            created_by_user_id=test_user.id,
            type="income",
            amount=Decimal("5000.00"),
            transaction_date=date(2026, 5, 10),
            status="confirmed",
        )
        tx_expense = Transaction(
            id=uuid.uuid4(),
            business_id=test_business.id,
            created_by_user_id=test_user.id,
            type="expense",
            amount=Decimal("1500.00"),
            transaction_date=date(2026, 5, 10),
            status="confirmed",
        )
        db_session.add_all([tx_income, tx_expense])
        await db_session.flush()

        result = await db_session.execute(
            select(Transaction).where(
                Transaction.business_id == test_business.id,
                Transaction.type == "income",
            )
        )
        incomes = result.scalars().all()
        assert len(incomes) == 1
        assert incomes[0].type == "income"

    @pytest.mark.asyncio
    async def test_filter_by_date_range(self, db_session: AsyncSession, test_business: Business, test_user: User):
        tx1 = Transaction(
            id=uuid.uuid4(),
            business_id=test_business.id,
            created_by_user_id=test_user.id,
            type="income",
            amount=Decimal("1000.00"),
            transaction_date=date(2026, 5, 1),
            status="confirmed",
        )
        tx2 = Transaction(
            id=uuid.uuid4(),
            business_id=test_business.id,
            created_by_user_id=test_user.id,
            type="income",
            amount=Decimal("2000.00"),
            transaction_date=date(2026, 5, 15),
            status="confirmed",
        )
        db_session.add_all([tx1, tx2])
        await db_session.flush()

        result = await db_session.execute(
            select(Transaction).where(
                Transaction.business_id == test_business.id,
                Transaction.transaction_date >= date(2026, 5, 10),
            )
        )
        found = result.scalars().all()
        assert len(found) == 1
        assert found[0].amount == Decimal("2000.00")
