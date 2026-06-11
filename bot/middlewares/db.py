import os
from contextvars import ContextVar
from typing import Any, Awaitable, Callable

import httpx
from aiogram import BaseMiddleware
from aiogram.types import TelegramObject
from loguru import logger

api_client_var: ContextVar[httpx.AsyncClient | None] = ContextVar(
    "api_client", default=None
)


def get_api_client() -> httpx.AsyncClient | None:
    return api_client_var.get()


class DatabaseMiddleware(BaseMiddleware):
    def __init__(self) -> None:
        super().__init__()
        self._api_base_url: str = os.getenv(
            "API_BASE_URL", "http://api:8000"
        ).rstrip("/")
        self._client: httpx.AsyncClient | None = None

    @property
    def client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self._api_base_url, timeout=30.0
            )
            logger.info("Created shared httpx.AsyncClient for {}", self._api_base_url)
        return self._client

    async def shutdown(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None
            logger.info("Closed shared httpx.AsyncClient")

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        client = self.client
        token = api_client_var.set(client)
        try:
            return await handler(event, data)
        finally:
            api_client_var.reset(token)


_db_middleware: DatabaseMiddleware | None = None


def get_db_middleware() -> DatabaseMiddleware:
    global _db_middleware
    if _db_middleware is None:
        _db_middleware = DatabaseMiddleware()
    return _db_middleware
