"""Pytest fixtures for AI CFO Bot tests."""

import asyncio
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from api.deps import get_db
from api.main import app
from core.models import Base, Business, Category, User


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="function")
async def db_engine():
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        echo=False,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session(db_engine) -> AsyncGenerator[AsyncSession, None]:
    session_factory = async_sessionmaker(
        db_engine, class_=AsyncSession, expire_on_commit=False
    )
    async with session_factory() as session:
        yield session


@pytest_asyncio.fixture
async def test_user(db_session: AsyncSession) -> User:
    user = User(
        id=uuid.uuid4(),
        telegram_id=123456789,
        username="testuser",
        full_name="Test User",
    )
    db_session.add(user)
    await db_session.flush()
    return user


@pytest_asyncio.fixture
async def test_business(db_session: AsyncSession, test_user: User) -> Business:
    business = Business(
        id=uuid.uuid4(),
        owner_user_id=test_user.id,
        name="Test Business",
        currency="RUB",
        timezone="Europe/Moscow",
    )
    db_session.add(business)
    await db_session.flush()
    return business


@pytest_asyncio.fixture
async def test_categories(db_session: AsyncSession, test_business: Business) -> dict:
    cats = [
        Category(id=uuid.uuid4(), business_id=test_business.id, type="income", code="sales", name="Продажи", is_default=True),
        Category(id=uuid.uuid4(), business_id=test_business.id, type="income", code="services", name="Услуги", is_default=True),
        Category(id=uuid.uuid4(), business_id=test_business.id, type="expense", code="advertising", name="Реклама", is_default=True),
        Category(id=uuid.uuid4(), business_id=test_business.id, type="expense", code="rent", name="Аренда", is_default=True),
        Category(id=uuid.uuid4(), business_id=test_business.id, type="expense", code="materials", name="Материалы", is_default=True),
        Category(id=uuid.uuid4(), business_id=test_business.id, type="expense", code="uncategorized", name="Без категории", is_default=True),
    ]
    for cat in cats:
        db_session.add(cat)
    await db_session.flush()

    return {
        "income_sales": cats[0],
        "income_services": cats[1],
        "expense_advertising": cats[2],
        "expense_rent": cats[3],
        "expense_materials": cats[4],
        "expense_uncategorized": cats[5],
    }


@pytest_asyncio.fixture
async def api_client_with_db(db_engine) -> AsyncGenerator:
    session_factory = async_sessionmaker(
        db_engine, class_=AsyncSession, expire_on_commit=False
    )

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

    from httpx import AsyncClient as HttpxAsyncClient
    async with HttpxAsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield client

    app.dependency_overrides.clear()
