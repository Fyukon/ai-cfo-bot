"""/settings handler — show business settings."""

import httpx
from bot.middlewares.db import get_api_client
from aiogram import Router
from bot.middlewares.db import get_api_client
from aiogram.filters import Command
from bot.middlewares.db import get_api_client
from aiogram.types import Message
from loguru import logger

router = Router(name="settings")


@router.message(Command("settings"))
async def cmd_settings(message: Message, **_kw):
    client = get_api_client()
    """Show current business settings."""
    try:
        resp = await api_client.get("/businesses/current", params={"user_id": message.from_user.id})
        resp.raise_for_status()
        business = resp.json()

        text = (
            f"⚙️ *Настройки бизнеса*\n\n"
            f"Название: {business.get('name', '—')}\n"
            f"Валюта: {business.get('currency', 'RUB')}\n"
            f"Часовой пояс: {business.get('timezone', 'Europe/Moscow')}\n"
            f"Создан: {business.get('created_at', '—')[:10]}\n"
        )
        await message.answer(text, parse_mode="Markdown")
    except Exception as e:
        logger.error(f"Settings error: {e}")
        await message.answer("❌ Не удалось загрузить настройки. Вы зарегистрированы? /start")
