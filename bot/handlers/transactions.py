"""/add command and transaction creation/editing handlers, /transactions list."""

import httpx
from aiogram import F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from loguru import logger

from bot.keyboards.inline import category_choice_kb, confirm_operation_kb, transactions_list_kb
from bot.keyboards.reply import main_keyboard
from bot.states.transaction import TransactionFlow
from bot.utils import fmt_amount, get_client, md_escape

router = Router(name="transactions")

DEFAULT_LIMIT = 5


@router.message(StateFilter(None), Command("add"))
async def cmd_add(message: Message, state: FSMContext, **_kw) -> None:
    fsm_data = await state.get_data()
    business_id = fsm_data.get("business_id")
    if not business_id:
        await message.answer("❌ Сначала создайте бизнес через /start.")
        return

    await state.set_state(TransactionFlow.waiting_for_transaction_text)
    await message.answer(
        "✍️ *Напишите операцию:*\n\n"
        "Например:\n"
        "• «расход 2500 реклама»\n"
        "• «доход 15000 консультация ООО Ромашка»\n"
        "• «ИП Иванов должен 30000»\n\n"
        "/cancel — отменить",
        parse_mode="Markdown",
    )


@router.message(TransactionFlow.waiting_for_transaction_text, F.text)
async def process_transaction_text(message: Message, state: FSMContext, **_kw) -> None:
    client = get_client()
    fsm_data = await state.get_data()
    business_id: str | None = fsm_data.get("business_id")
    user_id: str | None = fsm_data.get("user_id")
    text = message.text.strip()

    if not business_id or not user_id:
        await message.answer("❌ Пользователь или бизнес не найден. Попробуйте /start.")
        await state.clear()
        return

    try:
        parse_resp = await client.post("/ai/parse-message", json={"text": text})
        if parse_resp.status_code != 200:
            await message.answer(
                "❌ Не удалось распознать операцию. Попробуйте другой формат, например:\n"
                "• «расход 1500 такси»\n• «доход 5000 продажа»"
            )
            return

        parse_result = parse_resp.json()
        parsed = parse_result if "intent" in parse_result else parse_result.get("parsed", {})
        intent = parsed.get("intent", "unknown")
        confidence = float(parsed.get("confidence", 0))

    except Exception as e:
        logger.error(f"AI parse error: {e}")
        await message.answer("❌ Ошибка при обработке. Попробуйте позже.")
        return

    if intent == "unknown" or not intent:
        await message.answer(
            "🤔 *Не понял операцию.* Попробуйте другой формат:\n"
            "• «расход 1500 такси»\n"
            "• «доход 5000 продажа»\n"
            "• «долг 10000 от ИП Иванов»",
            parse_mode="Markdown",
        )
        return

    await state.update_data(parsed=parsed, raw_text=text)

    if intent == "create_transaction":
        tx_type = parsed.get("type", "expense")
        amount = parsed.get("amount", 0)
        category = parsed.get("category", "")
        counterparty = parsed.get("counterparty", "")
        comment = parsed.get("comment", "")
        tx_date = parsed.get("date")

        type_label = "📈 Доход" if tx_type == "income" else "📉 Расход"
        summary_lines = [
            f"{type_label}: *{fmt_amount(float(amount))}*",
        ]
        if category:
            summary_lines.append(f"📂 Категория: {md_escape(category)}")
        if counterparty:
            summary_lines.append(f"🏢 Контрагент: {md_escape(counterparty)}")
        if comment:
            summary_lines.append(f"💬 Комментарий: {md_escape(comment)}")
        if tx_date:
            summary_lines.append(f"📅 Дата: {tx_date}")

        summary_text = "\n".join(summary_lines)

        if confidence >= 0.75:
            try:
                body = {
                    "type": tx_type,
                    "amount": str(amount),
                    "counterparty_name": counterparty or None,
                    "transaction_date": tx_date or message.date.strftime("%Y-%m-%d"),
                    "comment": comment or None,
                    "source": "manual_text",
                    "raw_text": text,
                    "ai_confidence": confidence,
                }
                body = {k: v for k, v in body.items() if v is not None or k in ("type", "amount", "source", "transaction_date")}

                save_resp = await client.post(
                    "/transactions",
                    params={"business_id": business_id, "user_id": user_id},
                    json=body,
                )
                if save_resp.status_code in (200, 201):
                    await state.clear()
                    await message.answer(
                        f"✅ *Сохранено:*\n{summary_text}",
                        parse_mode="Markdown",
                    )
                else:
                    await message.answer("❌ Не удалось сохранить операцию.")
            except Exception as e:
                logger.error(f"Save transaction error: {e}")
                await message.answer("❌ Ошибка при сохранении.")
        else:
            await state.update_data(tx_data={
                "type": tx_type,
                "amount": str(amount),
                "counterparty_name": counterparty or None,
                "transaction_date": tx_date or message.date.strftime("%Y-%m-%d"),
                "comment": comment or None,
                "ai_confidence": confidence,
            })
            await message.answer(
                f"🤔 *Распознано (уверенность {confidence:.0%}):*\n{summary_text}\n\nПодтвердить?",
                parse_mode="Markdown",
                reply_markup=confirm_operation_kb(),
            )
    else:
        await message.answer(
            "🤔 *Не понял операцию.* Попробуйте другой формат:\n"
            "• «расход 1500 такси»\n• «доход 5000 продажа»",
            parse_mode="Markdown",
        )


@router.callback_query(StateFilter(None), F.data == "confirm_op")
async def on_confirm_op(callback: CallbackQuery, state: FSMContext, **_kw) -> None:
    client = get_client()
    fsm_data = await state.get_data()
    business_id: str | None = fsm_data.get("business_id")
    user_id: str | None = fsm_data.get("user_id")
    tx_data = fsm_data.get("tx_data", {})
    raw_text = fsm_data.get("raw_text", "")

    if not tx_data or not business_id or not user_id:
        await callback.answer("Нет данных для сохранения", show_alert=True)
        return

    try:
        body = {
            **tx_data,
            "source": "manual_text",
            "raw_text": raw_text,
        }
        body = {k: v for k, v in body.items() if v is not None or k in ("type", "amount", "source", "transaction_date")}

        save_resp = await client.post(
            "/transactions",
            params={"business_id": business_id, "user_id": user_id},
            json=body,
        )
        if save_resp.status_code in (200, 201):
            await state.clear()
            await callback.message.edit_text("✅ *Сохранено*", parse_mode="Markdown")
        else:
            await callback.message.edit_text("❌ Не удалось сохранить.")
    except Exception as e:
        logger.error(f"Confirm save error: {e}")
        await callback.message.edit_text("❌ Ошибка при сохранении.")


@router.callback_query(StateFilter(None), F.data == "cancel_op")
async def on_cancel_op(callback: CallbackQuery, state: FSMContext, **_kw) -> None:
    await state.clear()
    await callback.message.edit_text("❌ *Отменено*", parse_mode="Markdown")


@router.callback_query(StateFilter(None), F.data == "edit_category")
async def on_edit_category(callback: CallbackQuery, state: FSMContext, **_kw) -> None:
    client = get_client()
    fsm_data = await state.get_data()
    business_id: str | None = fsm_data.get("business_id")

    if not business_id:
        await callback.answer("Бизнес не найден", show_alert=True)
        return

    try:
        resp = await client.get("/categories", params={"business_id": business_id})
        if resp.status_code != 200:
            await callback.answer("Не удалось загрузить категории", show_alert=True)
            return
        categories = resp.json()
        cat_list = categories if isinstance(categories, list) else categories.get("items", [])

        if not cat_list:
            await callback.answer("Нет доступных категорий", show_alert=True)
            return

        await state.set_state(TransactionFlow.choosing_category)
        await callback.message.edit_text(
            "📂 *Выберите категорию:*",
            parse_mode="Markdown",
            reply_markup=category_choice_kb(cat_list),
        )
    except Exception as e:
        logger.error(f"Load categories error: {e}")
        await callback.answer("Ошибка загрузки категорий", show_alert=True)


@router.callback_query(TransactionFlow.choosing_category, F.data.startswith("cat_"))
async def on_category_chosen(callback: CallbackQuery, state: FSMContext, **_kw) -> None:
    client = get_client()
    fsm_data = await state.get_data()
    business_id: str | None = fsm_data.get("business_id")
    user_id: str | None = fsm_data.get("user_id")
    category_id = callback.data.removeprefix("cat_")
    tx_data = fsm_data.get("tx_data", {})
    raw_text = fsm_data.get("raw_text", "")

    if not tx_data or not business_id or not user_id:
        await callback.answer("Нет данных для сохранения", show_alert=True)
        return

    try:
        body = {
            **tx_data,
            "category_id": category_id,
            "source": "manual_text",
            "raw_text": raw_text,
        }
        body = {k: v for k, v in body.items() if v is not None or k in ("type", "amount", "source", "transaction_date")}

        save_resp = await client.post(
            "/transactions",
            params={"business_id": business_id, "user_id": user_id},
            json=body,
        )
        if save_resp.status_code in (200, 201):
            await state.clear()
            await callback.message.edit_text("✅ *Категория обновлена и операция сохранена*", parse_mode="Markdown")
        else:
            await callback.message.edit_text("❌ Не удалось сохранить.")
    except Exception as e:
        logger.error(f"Save with category error: {e}")
        await callback.message.edit_text("❌ Ошибка при сохранении.")


@router.callback_query(StateFilter(None), F.data.startswith("edit_cat_"))
async def on_edit_last_tx_category(callback: CallbackQuery, state: FSMContext, **_kw) -> None:
    client = get_client()
    fsm_data = await state.get_data()
    business_id = fsm_data.get("business_id")
    tx_id = callback.data.removeprefix("edit_cat_")

    if not business_id:
        await callback.answer("Бизнес не найден", show_alert=True)
        return

    try:
        resp = await client.get("/categories", params={"business_id": business_id})
        if resp.status_code != 200:
            await callback.answer("Не удалось загрузить категории", show_alert=True)
            return
        categories = resp.json()
        cat_list = categories if isinstance(categories, list) else categories.get("items", [])

        if not cat_list:
            await callback.answer("Нет доступных категорий", show_alert=True)
            return

        await state.update_data(editing_tx_id=tx_id)
        await state.set_state(TransactionFlow.choosing_category)
        await callback.message.edit_text(
            "📂 *Выберите категорию для операции:*",
            parse_mode="Markdown",
            reply_markup=category_choice_kb(cat_list),
        )
    except Exception as e:
        logger.error(f"Load categories for edit error: {e}")
        await callback.answer("Ошибка загрузки категорий", show_alert=True)


@router.callback_query(StateFilter(None), F.data.startswith("delete_tx_"))
async def on_delete_tx(callback: CallbackQuery, **_kw) -> None:
    client = get_client()
    tx_id = callback.data.removeprefix("delete_tx_")

    try:
        resp = await client.delete(f"/transactions/{tx_id}")
        if resp.status_code == 200:
            await callback.message.edit_text("✅ *Операция удалена*", parse_mode="Markdown")
        else:
            await callback.answer("❌ Не удалось удалить операцию.", show_alert=True)
    except Exception as e:
        logger.error(f"Delete tx error: {e}")
        await callback.answer("Ошибка", show_alert=True)


@router.message(StateFilter(None), Command("ai"))
async def cmd_ai(message: Message, state: FSMContext, **_kw) -> None:
    client = get_client()
    fsm_data = await state.get_data()
    business_id = fsm_data.get("business_id")

    if not business_id:
        await message.answer("❌ Сначала создайте бизнес через /start.")
        return

    await message.answer("🤖 *Запускаю AI-анализ...*", parse_mode="Markdown")

    try:
        resp = await client.post("/ai/generate-report", json={
            "business_id": business_id, "period": "month"
        })
        if resp.status_code != 200:
            await message.answer("❌ Не удалось сгенерировать AI-отчёт.")
            return

        data = resp.json()
        summary = data.get("summary", {})
        ai_text = data.get("ai_commentary", "")

        inc = float(summary.get("income_total", 0))
        exp = float(summary.get("expense_total", 0))
        profit = float(summary.get("profit", 0))

        lines = [
            "🤖 *AI-анализ за месяц*",
            "",
            f"📈 Доход: *{fmt_amount(inc)}*",
            f"📉 Расход: *{fmt_amount(exp)}*",
            f"💰 Прибыль: *{fmt_amount(profit)}*",
            "",
        ]
        if ai_text:
            lines.append(f"💡 *Комментарий:*\n{ai_text}")
        else:
            lines.append("💡 Не удалось сгенерировать комментарий.")

        await message.answer("\n".join(lines), parse_mode="Markdown")

    except Exception as e:
        logger.error(f"/ai command error: {e}")
        await message.answer("❌ Ошибка AI-анализа.")


@router.message(StateFilter(None), Command("transactions"))
async def cmd_transactions(message: Message, state: FSMContext, **_kw) -> None:
    client = get_client()
    fsm_data = await state.get_data()
    business_id = fsm_data.get("business_id")

    if not business_id:
        await message.answer("❌ Сначала создайте бизнес через /start.")
        return

    await _show_transactions_page(message, client, business_id, 0)

    T_OFFSET = DEFAULT_LIMIT


@router.callback_query(StateFilter(None), F.data.startswith("tx_page_"))
async def on_tx_page(callback: CallbackQuery, state: FSMContext, **_kw) -> None:
    client = get_client()
    fsm_data = await state.get_data()
    business_id = fsm_data.get("business_id")

    if not business_id:
        await callback.answer("Бизнес не найден", show_alert=True)
        return

    offset = int(callback.data.removeprefix("tx_page_"))
    await _show_transactions_page(callback.message, client, business_id, offset, edit=True)


async def _show_transactions_page(
    target: Message, client: httpx.AsyncClient, business_id: str, offset: int, edit: bool = False
) -> None:
    try:
        resp = await client.get("/transactions", params={
            "business_id": business_id,
            "limit": DEFAULT_LIMIT,
            "offset": offset,
            "status": "confirmed",
        })
        if resp.status_code != 200:
            if edit:
                await target.edit_text("❌ Не удалось загрузить операции.")
            else:
                await target.answer("❌ Не удалось загрузить операции.")
            return

        data = resp.json()
        items = data.get("items", [])
        total = data.get("total", 0)

        if not items:
            if edit:
                await target.edit_text("📭 Операций пока нет.")
            else:
                await target.answer("📭 Операций пока нет.")
            return

        lines = ["📋 *Последние операции:*", ""]
        for tx in items:
            type_emoji = "📈" if tx.get("type") == "income" else "📉"
            lines.append(
                f"{type_emoji} {tx.get('transaction_date', '—')} | "
                f"{fmt_amount(float(tx.get('amount', 0)))} | "
                f"{md_escape(tx.get('counterparty_name') or tx.get('category_name') or '—')}"
            )

        lines.append("")
        lines.append(f"📌 *Всего:* {total}")

        text = "\n".join(lines)
        kb = transactions_list_kb(offset, total, DEFAULT_LIMIT)

        if edit:
            await target.edit_text(text, parse_mode="Markdown", reply_markup=kb)
        else:
            await target.answer(text, parse_mode="Markdown", reply_markup=kb)
    except Exception as e:
        logger.error(f"Transactions list error: {e}")
        if edit:
            await target.edit_text("❌ Ошибка загрузки операций.")
        else:
            await target.answer("❌ Ошибка загрузки операций.")
