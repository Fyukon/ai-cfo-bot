"""/categories handler — list categories."""

from aiogram import Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from loguru import logger

from bot.middlewares.db import get_api_client

router = Router(name="categories")


@router.message(Command("categories"))
async def cmd_categories(message: Message, state: FSMContext, **_kw):
    """List all categories for the user's business."""
    client = get_api_client()
    fsm_data = await state.get_data()
    business_id = fsm_data.get("business_id")

    if not business_id:
        await message.answer("❌ Сначала создайте бизнес через /start.")
        return

    try:
        resp = await client.get("/categories", params={"business_id": business_id})
        resp.raise_for_status()
        categories = resp.json()
        cat_list = categories if isinstance(categories, list) else categories.get("items", [])

        if not cat_list:
            await message.answer("📂 Нет категорий. Они создаются автоматически при добавлении операций.")
            return

        income_cats = [c for c in cat_list if c.get("type") == "income"]
        expense_cats = [c for c in cat_list if c.get("type") == "expense"]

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
