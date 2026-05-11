"""/upload handler and CSV/XLSX file import."""

from pathlib import Path

import httpx
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from loguru import logger

from bot.middlewares.db import get_api_client
from bot.keyboards.inline import import_confirm_kb
from bot.states.transaction import ImportFlow

router = Router(name="files")

ALLOWED_EXTENSIONS = {".csv", ".xlsx", ".xls"}
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB


@router.message(Command("upload"))
async def cmd_upload(message: Message, state: FSMContext, **_kw):
    """Prompt user to send a CSV or XLSX file."""
    await state.set_state(ImportFlow.waiting_for_file)
    await message.answer(
        "📎 Отправьте файл выписки в формате CSV или XLSX.\n"
        "Бот распознает доходы и расходы автоматически.\n\n"
        "Формат файла: таблица с колонками даты, описания и сумм.\n"
        "Максимальный размер: 10 МБ."
    )


@router.message(ImportFlow.waiting_for_file, F.document)
async def handle_file_upload(message: Message, state: FSMContext, **_kw):
    client = get_api_client()
    """Receive and process uploaded CSV/XLSX file."""
    document = message.document

    # Validate extension
    ext = Path(document.file_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        await message.answer(
            "❌ Неподдерживаемый формат. Разрешены только CSV и XLSX."
        )
        await state.clear()
        return

    # Validate size
    if document.file_size and document.file_size > MAX_FILE_SIZE:
        await message.answer(
            f"❌ Файл слишком большой ({document.file_size / 1024 / 1024:.1f} МБ). "
            f"Максимум: 10 МБ."
        )
        await state.clear()
        return

    await message.answer("📥 Скачиваю файл...")

    try:
        # Download file from Telegram
        bot = message.bot
        file = await bot.get_file(document.file_id)
        file_bytes = await bot.download_file(file.file_path)
        content = file_bytes.read()

        # Upload to API
        files = {"file": (document.file_name, content, document.mime_type or "application/octet-stream")}
        resp = await client.post(
            "/files/upload",
            files=files,
            params={"business_id": "placeholder"},  # Will be set by middleware
        )

        if resp.status_code == 413:
            await message.answer("❌ Файл слишком большой (лимит 10 МБ).")
            await state.clear()
            return

        resp.raise_for_status()
        api_data = resp.json()

        # Show import preview
        preview_lines = []
        total_income = 0.0
        total_expense = 0.0

        for op in api_data.get("operations", [])[:10]:
            emoji = "💰" if op.get("type") == "income" else "💸"
            preview_lines.append(
                f"{emoji} {op.get('date', '—')} | {op.get('amount', 0):,.0f} ₽ | {op.get('description', '—')[:40]}"
            )
            if op.get("type") == "income":
                total_income += float(op.get("amount", 0))
            else:
                total_expense += float(op.get("amount", 0))

        preview_text = "\n".join(preview_lines) if preview_lines else "Нет операций для импорта"

        msg = (
            f"📋 Предпросмотр импорта ({api_data.get('total_rows', 0)} операций):\n\n"
            f"{preview_text}\n\n"
            f"Доходы: {total_income:,.0f} ₽\n"
            f"Расходы: {total_expense:,.0f} ₽\n\n"
            f"Импортировать все операции?"
        )

        await message.answer(
            msg,
            reply_markup=import_confirm_kb(api_data.get("file_id", "")),
        )
    except Exception as e:
        logger.error(f"File upload error: {e}")
        await message.answer("❌ Ошибка обработки файла. Попробуйте другой формат.")
    finally:
        await state.clear()


@router.callback_query(F.data.startswith("import_confirm_"))
async def confirm_import(callback: CallbackQuery, **_kw):
    client = get_api_client()
    """Confirm and execute the CSV/XLSX import."""
    file_id = callback.data.replace("import_confirm_", "")

    try:
        resp = await client.post(f"/files/{file_id}/import")
        resp.raise_for_status()
        api_data = resp.json()

        await callback.message.edit_text(
            f"✅ Импортировано {api_data.get('rows_imported', 0)} из "
            f"{api_data.get('rows_total', 0)} операций."
        )
    except Exception as e:
        logger.error(f"Import error: {e}")
        await callback.message.edit_text("❌ Ошибка импорта. Попробуйте ещё раз.")

    await callback.answer()


@router.callback_query(F.data == "import_cancel")
async def cancel_import(callback: CallbackQuery):
    """Cancel the file import."""
    await callback.message.edit_text("❌ Импорт отменён.")
    await callback.answer()
