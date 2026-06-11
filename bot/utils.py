"""Shared utilities for bot handlers."""

import re

import httpx
from loguru import logger

from bot.middlewares.db import get_api_client


def fmt_amount(amount: float) -> str:
    return f"{amount:,.0f} ₽".replace(",", " ")


def fmt_delta(delta: dict) -> str:
    amt = delta["amount"]
    pct = delta["percent"]
    if amt > 0:
        return f"📈 +{fmt_amount(amt)} (+{pct}%)"
    elif amt < 0:
        return f"📉 {fmt_amount(amt)} ({pct}%)"
    return "0 (без изменений)"


def md_escape(text: str) -> str:
    escape_chars = r"_*[]()~`>#+-=|{}.!"
    return re.sub(f"([{re.escape(escape_chars)}])", r"\\\1", text)


def get_client() -> httpx.AsyncClient:
    client = get_api_client()
    if client is None:
        logger.error("API client is None — middleware not applied?")
        raise RuntimeError("API client not available. Middleware not applied.")
    return client
