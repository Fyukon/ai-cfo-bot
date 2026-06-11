"""/settings handler — show business settings."""

from aiogram import Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from loguru import logger

from bot.utils import get_client, md_escape

router = Router(name="settings")


@router.message(StateFilter(None), Command("settings"))
async def cmd_settings(message: Message, state: FSMContext, **_kw):
    client = get_client()
    fsm_data = await state.get_data()
    business_id = fsm_data.get("business_id")

    if not business_id:
        await message.answer("❌ Сначала создайте бизнес через /start.")
        return

    try:
        resp = await client.get(f"/businesses/{business_id}")
        resp.raise_for_status()
        business = resp.json()

        created_at = business.get("created_at") or "—"
        created_short = created_at[:10] if created_at != "—" else "—"

        text = (
            f"⚙️ *Настройки бизнеса*\n\n"
            f"Название: {md_escape(business.get('name', '—'))}\n"
            f"Валюта: {business.get('currency', 'RUB')}\n"
            f"Часовой пояс: {business.get('timezone', 'Europe/Moscow')}\n"
            f"Создан: {created_short}\n"
        )
        await message.answer(text, parse_mode="Markdown")
    except Exception as e:
        logger.error(f"Settings error: {e}")
        await message.answer("❌ Не удалось загрузить настройки. Вы зарегистрированы? /start")
