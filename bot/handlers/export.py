"""/export handler — XLSX export."""

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, Message
from loguru import logger

from bot.middlewares.db import get_api_client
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
async def handle_export(callback: CallbackQuery, state: FSMContext):
    """Generate and send XLSX export."""
    client = get_api_client()
    fsm_data = await state.get_data()
    business_id = fsm_data.get("business_id")

    if not business_id:
        await callback.answer("Сначала создайте бизнес через /start", show_alert=True)
        return

    period = callback.data.replace("export_", "")
    await callback.answer("⏳ Готовлю отчёт...")

    try:
        params = {"business_id": business_id, "period": period}
        resp = await client.get("/export/xlsx", params=params, timeout=30.0)
        resp.raise_for_status()

        filename = f"отчёт_ai_cfo_{period}.xlsx"
        await callback.message.answer_document(
            BufferedInputFile(resp.content, filename=filename),
            caption=f"📊 Финансовый отчёт ({period})",
        )
    except Exception as e:
        logger.error(f"Export error: {e}")
        await callback.message.answer("❌ Не удалось сформировать отчёт. Попробуйте позже.")
