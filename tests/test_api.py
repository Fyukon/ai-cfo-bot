"""Integration tests for API routes."""

import uuid
from datetime import date

import pytest
from httpx import ASGITransport, AsyncClient

from api.main import app


@pytest.fixture
async def api_client():
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield client


class TestHealthCheck:
    @pytest.mark.asyncio
    async def test_health_returns_ok(self, api_client: AsyncClient):
        resp = await api_client.get("/api/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"


class TestExportRoute:
    @pytest.mark.asyncio
    async def test_export_missing_business_returns_422(self, api_client: AsyncClient):
        resp = await api_client.get("/export/xlsx")
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_export_period_validation(self, api_client: AsyncClient):
        resp = await api_client.get("/export/xlsx", params={
            "business_id": "00000000-0000-0000-0000-000000000001",
            "period": "invalid",
        })
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_export_with_valid_period(self, api_client: AsyncClient):
        resp = await api_client.get("/export/xlsx", params={
            "business_id": "00000000-0000-0000-0000-000000000001",
            "period": "month",
        })
        assert resp.status_code == 404


class TestDebtsRoute:
    @pytest.mark.asyncio
    async def test_patch_debt_requires_business_id(self, api_client: AsyncClient):
        resp = await api_client.patch(
            "/debts/00000000-0000-0000-0000-000000000001",
            json={"status": "paid"},
        )
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_patch_debt_with_business_id(self, api_client: AsyncClient):
        resp = await api_client.patch(
            "/debts/00000000-0000-0000-0000-000000000001",
            params={"business_id": "00000000-0000-0000-0000-000000000001"},
            json={"status": "paid"},
        )
        assert resp.status_code == 404


class TestTransactionsRoute:
    @pytest.mark.asyncio
    async def test_list_requires_business_id(self, api_client: AsyncClient):
        resp = await api_client.get("/transactions")
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_list_with_search_param(self, api_client: AsyncClient):
        resp = await api_client.get("/transactions", params={
            "business_id": "00000000-0000-0000-0000-000000000001",
            "search": "instagram",
        })
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_list_with_date_filters(self, api_client: AsyncClient):
        resp = await api_client.get("/transactions", params={
            "business_id": "00000000-0000-0000-0000-000000000001",
            "date_from": "2026-05-01",
            "date_to": "2026-05-15",
            "type": "income",
        })
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_create_requires_params(self, api_client: AsyncClient):
        resp = await api_client.post(
            "/transactions",
            json={
                "type": "income",
                "amount": "5000.00",
                "transaction_date": "2026-05-14",
            },
        )
        assert resp.status_code == 422


class TestTokensRoute:
    @pytest.mark.asyncio
    async def test_validate_token_requires_code(self, api_client: AsyncClient):
        resp = await api_client.post("/auth/validate-token", json={
            "telegram_id": 12345,
        })
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_validate_token_invalid(self, api_client: AsyncClient):
        resp = await api_client.post("/auth/validate-token", json={
            "code": "aicfo-DEADBEEF",
            "telegram_id": 12345,
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["valid"] is False
        assert "Неверный токен" in data["message"]


class TestFilesRoute:
    @pytest.mark.asyncio
    async def test_upload_no_file_returns_422(self, api_client: AsyncClient):
        resp = await api_client.post("/files/upload")
        assert resp.status_code == 422


class TestReportsRoute:
    @pytest.mark.asyncio
    async def test_summary_requires_business_id(self, api_client: AsyncClient):
        resp = await api_client.get("/reports/summary")
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_categories_requires_business_id(self, api_client: AsyncClient):
        resp = await api_client.get("/reports/categories")
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_cashflow_requires_business_id(self, api_client: AsyncClient):
        resp = await api_client.get("/reports/cashflow")
        assert resp.status_code == 422
