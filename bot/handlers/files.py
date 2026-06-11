"""/upload handler and CSV/XLSX file import."""

from pathlib import Path

from aiogram import F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from loguru import logger

from bot.keyboards.inline import import_confirm_kb
from bot.states.transaction import ImportFlow
from bot.utils import fmt_amount, get_client

router = Router(name="files")

ALLOWED_EXTENSIONS = {".csv", ".xlsx", ".xls"}
MAX_FILE_SIZE = 10 * 1024 * 1024


@router.message(StateFilter(None), Command("upload"))
async def cmd_upload(message: Message, state: FSMContext, **_kw):
    fsm_data = await state.get_data()
    business_id = fsm_data.get("business_id")
    if not business_id:
        await message.answer("❌ Сначала создайте бизнес через /start.")
        return

    await state.set_state(ImportFlow.waiting_for_file)
    await message.answer(
        "📎 Отправьте файл выписки в формате CSV или XLSX.\n"
        "Бот распознает доходы и расходы автоматически.\n\n"
        "Формат файла: таблица с колонками даты, описания и сумм.\n"
        "Максимальный размер: 10 МБ.\n/cancel — отменить"
    )


@router.message(ImportFlow.waiting_for_file, F.document)
async def handle_file_upload(message: Message, state: FSMContext, **_kw):
    client = get_client()
    fsm_data = await state.get_data()
    business_id = fsm_data.get("business_id")
    user_id = fsm_data.get("user_id")

    if not business_id or not user_id:
        await message.answer("❌ Бизнес или пользователь не найден. /start")
        await state.clear()
        return

    document = message.document

    ext = Path(document.file_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        await message.answer("❌ Неподдерживаемый формат. Разрешены только CSV и XLSX.")
        await state.clear()
        return

    if document.file_size and document.file_size > MAX_FILE_SIZE:
        await message.answer(
            f"❌ Файл слишком большой ({document.file_size / 1024 / 1024:.1f} МБ). "
            f"Максимум: 10 МБ."
        )
        await state.clear()
        return

    await message.answer("📥 Скачиваю файл...")

    try:
        bot = message.bot
        file = await bot.get_file(document.file_id)
        file_bytes = await bot.download_file(file.file_path)
        content = file_bytes.read()

        files = {"file": (document.file_name, content, document.mime_type or "application/octet-stream")}
        resp = await client.post(
            "/files/upload",
            files=files,
            params={"business_id": business_id, "user_id": user_id},
        )

        if resp.status_code == 413:
            await message.answer("❌ Файл слишком большой (лимит 10 МБ).")
            await state.clear()
            return

        if resp.status_code == 400:
            detail = resp.json().get("detail", "Неизвестная ошибка")
            await message.answer(f"❌ {detail}")
            await state.clear()
            return

        resp.raise_for_status()
        api_data = resp.json()

        operations = api_data.get("rows_preview", [])
        total_rows = api_data.get("rows_total", 0)

        preview_lines = []
        total_income = 0.0
        total_expense = 0.0

        for op in operations[:10]:
            emoji = "💰" if op.get("type") == "income" else "💸"
            preview_lines.append(
                f"{emoji} {op.get('date', '—')} | {op.get('amount', 0):,.0f} ₽ | {op.get('description', '—')[:40]}"
            )

        for op in operations:
            if op.get("type") == "income":
                total_income += float(op.get("amount", 0))
            else:
                total_expense += float(op.get("amount", 0))

        if total_rows > 20:
            preview_lines.append(f"\n... и ещё {total_rows - 20} операций")

        preview_text = "\n".join(preview_lines) if preview_lines else "Нет операций для импорта"

        msg = (
            f"📋 Предпросмотр импорта ({total_rows} операций):\n\n"
            f"{preview_text}\n\n"
            f"📈 Доходы: {fmt_amount(total_income)}\n"
            f"📉 Расходы: {fmt_amount(total_expense)}\n"
            f"💰 Итого: {fmt_amount(total_income - total_expense)}\n\n"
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


@router.callback_query(StateFilter(None), F.data.startswith("import_confirm_"))
async def confirm_import(callback: CallbackQuery, state: FSMContext, **_kw):
    client = get_client()
    fsm_data = await state.get_data()
    user_id = fsm_data.get("user_id")
    file_id = callback.data.replace("import_confirm_", "")

    if not file_id:
        await callback.message.edit_text("❌ Ошибка: нет ID файла для импорта.")
        await callback.answer()
        return

    try:
        params = {}
        if user_id:
            params["user_id"] = user_id
        resp = await client.post(f"/files/{file_id}/import", params=params)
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


@router.callback_query(StateFilter(None), F.data == "import_cancel")
async def cancel_import(callback: CallbackQuery):
    await callback.message.edit_text("❌ Импорт отменён.")
    await callback.answer()
