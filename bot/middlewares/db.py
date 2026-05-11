"""Database middleware — injects httpx API client into each update."""

import os
from typing import Any, Awaitable, Callable

import httpx
from aiogram import BaseMiddleware
from aiogram.types import TelegramObject
from loguru import logger


class DatabaseMiddleware(BaseMiddleware):
    """Middleware that creates an httpx.AsyncClient for API calls.

    The client is attached to ``data['api_client']`` before each update
    and closed after the update is processed.

    No direct DB access — the bot talks to the API service for all business logic.
    API_BASE_URL is read from the environment (default: http://api:8000).
    """

    def __init__(self) -> None:
        super().__init__()
        self._api_base_url: str = os.getenv(
            "API_BASE_URL", "http://api:8000"
        ).rstrip("/")

    @property
    def api_base_url(self) -> str:
        return self._api_base_url

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        async with httpx.AsyncClient(base_url=self._api_base_url, timeout=30.0) as client:
            data["api_client"] = client
            logger.debug(
                "API client created for update, base_url={}", self._api_base_url
            )
            return await handler(event, data)
