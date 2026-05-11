"""/export handler — XLSX export."""

import httpx
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import BufferedInputFile, CallbackQuery, Message
from loguru import logger

from bot.keyboards.inline import export_period_kb

router = Router(name="export")


@router.message(Command("export"))
async def cmd_export(message: Message, **_kw):
    """Prompt user to choose export period."""
    await message.answer(
        "📤 Выберите период для экспорта отчёта в Excel:",
        reply_markup=export_period_kb(),
    )


@router.callback_query(F.data.startswith("export_"))
async def handle_export(callback: CallbackQuery, api_client: httpx.AsyncClient):
    """Generate and send XLSX export."""
    period = callback.data.replace("export_", "")
    await callback.answer("⏳ Готовлю отчёт...")

    try:
        params = {"business_id": "current", "period": period}
        resp = await api_client.get("/export/xlsx", params=params, timeout=30.0)
        resp.raise_for_status()

        filename = f"отчёт_ai_cfo_{period}.xlsx"
        await callback.message.answer_document(
            BufferedInputFile(resp.content, filename=filename),
            caption=f"📊 Финансовый отчёт ({period})",
        )
    except Exception as e:
        logger.error(f"Export error: {e}")
        await callback.message.answer("❌ Не удалось сформировать отчёт. Попробуйте позже.")
