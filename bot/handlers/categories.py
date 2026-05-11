"""/categories handler — list and edit categories."""

import httpx
from bot.middlewares.db import get_api_client
from aiogram import F, Router
from bot.middlewares.db import get_api_client
from aiogram.filters import Command
from bot.middlewares.db import get_api_client
from aiogram.types import CallbackQuery, Message
from loguru import logger

router = Router(name="categories")


@router.message(Command("categories"))
async def cmd_categories(message: Message, **_kw):
    client = get_api_client()
    """List all categories for the user's business."""
    try:
        resp = await api_client.get("/categories", params={"business_id": "current"})
        resp.raise_for_status()
        categories = resp.json()

        if not categories:
            await message.answer("📂 Нет категорий. Они создаются автоматически при добавлении операций.")
            return

        income_cats = [c for c in categories if c.get("type") == "income"]
        expense_cats = [c for c in categories if c.get("type") == "expense"]

        text = "📂 *Категории*\n\n"
        if income_cats:
            text += "*Доходы:*\n"
            for cat in income_cats[:10]:
                text += f"  • {cat['name']}\n"
        if expense_cats:
            text += "\n*Расходы:*\n"
            for cat in expense_cats[:20]:
                text += f"  • {cat['name']}\n"

        await message.answer(text, parse_mode="Markdown")
    except Exception as e:
        logger.error(f"Categories error: {e}")
        await message.answer("❌ Не удалось загрузить категории.")
