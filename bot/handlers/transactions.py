"""/add command and transaction creation/editing handlers."""

import httpx
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from loguru import logger

from bot.middlewares.db import get_api_client
from bot.keyboards.inline import category_choice_kb, confirm_operation_kb
from bot.states.transaction import TransactionFlow

router = Router(name="transactions")


def _fmt_amount(amount: float) -> str:
    """Format amount with thousand separators and ₽ sign."""
    if amount >= 0:
        return f"{amount:,.0f} ₽".replace(",", " ")
    return f"{amount:,.0f} ₽".replace(",", " ")


@router.message(Command("add"))
async def cmd_add(message: Message, state: FSMContext, **_kw) -> None:
    """Prompt user to write a transaction in natural language."""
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
        "• «ИП Иванов должен 30000»",
        parse_mode="Markdown",
    )


@router.message(TransactionFlow.waiting_for_transaction_text, F.text)
async def process_transaction_text(message: Message, state: FSMContext, **_kw) -> None:
    """Parse free-text transaction via AI and handle the result."""
    client = get_api_client()
    fsm_data = await state.get_data()
    business_id: str | None = fsm_data.get("business_id")
    user_id: str | None = fsm_data.get("user_id")
    text = message.text.strip()

    if not business_id or not user_id:
        await message.answer("❌ Пользователь или бизнес не найден. Попробуйте /start.")
        await state.clear()
        return

    # Call AI parse endpoint
    try:
        parse_resp = await client.post("/ai/parse-message", json={"text": text})
        if parse_resp.status_code != 200:
            await message.answer(
                "❌ Не удалось распознать операцию. Попробуйте другой формат, например:\n"
                "• «расход 1500 такси»\n• «доход 5000 продажа»"
            )
            return

        parse_result = parse_resp.json()
        # API returns flat JSON, not wrapped in {"parsed": ...}
        parsed = parse_result if "intent" in parse_result else parse_result.get("parsed", {})
        intent = parsed.get("intent", "unknown")
        confidence = float(parsed.get("confidence", 0))

    except Exception as e:
        logger.error(f"AI parse error: {e}")
        await message.answer("❌ Ошибка при обработке. Попробуйте позже.")
        return

    # Handle unknown intent
    if intent == "unknown" or not intent:
        await message.answer(
            "🤔 *Не понял операцию.* Попробуйте другой формат:\n"
            "• «расход 1500 такси»\n"
            "• «доход 5000 продажа»\n"
            "• «долг 10000 от ИП Иванов»",
            parse_mode="Markdown",
        )
        return

    # Store parsed data in state for later use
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
            f"{type_label}: *{_fmt_amount(float(amount))}*",
        ]
        if category:
            summary_lines.append(f"📂 Категория: {category}")
        if counterparty:
            summary_lines.append(f"🏢 Контрагент: {counterparty}")
        if comment:
            summary_lines.append(f"💬 Комментарий: {comment}")
        if tx_date:
            summary_lines.append(f"📅 Дата: {tx_date}")

        summary_text = "\n".join(summary_lines)

        if confidence >= 0.75:
            # Auto-save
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
                # Remove None values that don't have defaults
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
            # Low confidence — show confirmation buttons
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


@router.callback_query(F.data == "confirm_op")
async def on_confirm_op(callback: CallbackQuery, state: FSMContext, **_kw) -> None:
    """Confirm a low-confidence transaction and save it."""
    client = get_api_client()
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


@router.callback_query(F.data == "cancel_op")
async def on_cancel_op(callback: CallbackQuery, state: FSMContext, **_kw) -> None:
    """Cancel the pending transaction."""
    await state.clear()
    await callback.message.edit_text("❌ *Отменено*", parse_mode="Markdown")


@router.callback_query(F.data == "edit_category")
async def on_edit_category(callback: CallbackQuery, state: FSMContext, **_kw) -> None:
    """Show category choices for the pending transaction."""
    client = get_api_client()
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
    """Save the chosen category for the transaction, then save it."""
    client = get_api_client()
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


# ── /ai command ──────────────────────────────────


@router.message(Command("ai"))
async def cmd_ai(message: Message, state: FSMContext, **_kw) -> None:
    """Handle /ai — run AI analysis on finances."""
    client = get_api_client()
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

        def _fmt_amount(a: float) -> str:
            return f"{a:,.0f} ₽".replace(",", " ")

        lines = [
            "🤖 *AI-анализ за месяц*",
            "",
            f"📈 Доход: *{_fmt_amount(inc)}*",
            f"📉 Расход: *{_fmt_amount(exp)}*",
            f"💰 Прибыль: *{_fmt_amount(profit)}*",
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
