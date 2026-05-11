"""Database middleware — provides httpx API client to handlers via contextvars."""

import os
from contextvars import ContextVar
from typing import Any, Awaitable, Callable

import httpx
from aiogram import BaseMiddleware
from aiogram.types import TelegramObject
from loguru import logger

# Context variable for API client — accessible from any handler
api_client_var: ContextVar[httpx.AsyncClient | None] = ContextVar(
    "api_client", default=None
)


def get_api_client() -> httpx.AsyncClient | None:
    """Get the current API client from context. Returns None if outside middleware."""
    return api_client_var.get()


class DatabaseMiddleware(BaseMiddleware):
    """Middleware that creates an httpx.AsyncClient for API calls.

    The client is stored in a ContextVar accessible via ``get_api_client()``
    from any handler. No ``data`` dict injection needed — handlers don't need
    to change their signatures.

    API_BASE_URL is read from the environment (default: http://api:8000).
    """

    def __init__(self) -> None:
        super().__init__()
        self._api_base_url: str = os.getenv(
            "API_BASE_URL", "http://api:8000"
        ).rstrip("/")

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        async with httpx.AsyncClient(base_url=self._api_base_url, timeout=30.0) as client:
            token = api_client_var.set(client)
            try:
                return await handler(event, data)
            finally:
                api_client_var.reset(token)
