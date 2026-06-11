"""/debts command, debt action callbacks, and debt editing flow."""

from aiogram import F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from loguru import logger

from bot.keyboards.inline import debt_actions_kb, debt_edit_kb
from bot.keyboards.reply import main_keyboard
from bot.states.transaction import DebtEditFlow
from bot.utils import fmt_amount, get_client, md_escape

router = Router(name="debts")


@router.message(StateFilter(None), Command("debts"))
async def cmd_debts(message: Message, state: FSMContext, **_kw) -> None:
    client = get_client()
    fsm_data = await state.get_data()
    business_id = fsm_data.get("business_id")
    if not business_id:
        await message.answer("❌ Сначала создайте бизнес через /start.")
        return

    try:
        resp = await client.get("/debts", params={
            "business_id": business_id,
            "status": "open",
        })
        if resp.status_code != 200:
            await message.answer("❌ Не удалось загрузить долги.")
            return

        body = resp.json()
        items = body.get("items", [])

        if not items:
            await message.answer("✅ Открытых долгов нет.")
            return

        debts_text = "🔔 *Открытые долги:*\n\n"
        total = 0.0
        for d in items:
            direction = d.get("direction", "")
            amt = float(d.get("amount", 0))
            cp = d.get("counterparty_name", "—")
            due = d.get("due_date", "")
            debt_id = d.get("id", "")

            if direction == "client_owes_us":
                dir_label = "🟢 Нам должны"
            else:
                dir_label = "🔴 Мы должны"

            total += amt
            line = f"{dir_label} {fmt_amount(amt)} — {md_escape(cp)}"
            if due:
                line += f" (до {due})"
            debts_text += line + "\n"

            await message.answer(
                line,
                parse_mode="Markdown",
                reply_markup=debt_actions_kb(debt_id),
            )

        debts_text += f"\n📌 *Всего открытых долгов:* {fmt_amount(total)}"
        await message.answer(debts_text, parse_mode="Markdown")

    except Exception as e:
        logger.error(f"Debts list error: {e}")
        await message.answer("❌ Ошибка загрузки долгов.")


@router.callback_query(StateFilter(None), F.data.startswith("debt_pay_"))
async def on_debt_pay(callback: CallbackQuery, state: FSMContext, **_kw) -> None:
    client = get_client()
    debt_id = callback.data.removeprefix("debt_pay_")
    fsm_data = await state.get_data()
    business_id = fsm_data.get("business_id")

    try:
        resp = await client.patch(
            f"/debts/{debt_id}",
            json={"status": "paid"},
            params={"business_id": business_id},
        )
        if resp.status_code == 200:
            await callback.message.edit_text(
                callback.message.text + "\n\n✅ *Оплачен*",
                parse_mode="Markdown",
            )
        else:
            await callback.answer("❌ Не удалось обновить статус.", show_alert=True)
    except Exception as e:
        logger.error(f"Debt pay error: {e}")
        await callback.answer("Ошибка", show_alert=True)


@router.callback_query(StateFilter(None), F.data.startswith("debt_cancel_"))
async def on_debt_cancel(callback: CallbackQuery, state: FSMContext, **_kw) -> None:
    client = get_client()
    debt_id = callback.data.removeprefix("debt_cancel_")
    fsm_data = await state.get_data()
    business_id = fsm_data.get("business_id")

    try:
        resp = await client.patch(
            f"/debts/{debt_id}",
            json={"status": "cancelled"},
            params={"business_id": business_id},
        )
        if resp.status_code == 200:
            await callback.message.edit_text(
                callback.message.text + "\n\n❌ *Отменён*",
                parse_mode="Markdown",
            )
        else:
            await callback.answer("❌ Не удалось обновить статус.", show_alert=True)
    except Exception as e:
        logger.error(f"Debt cancel error: {e}")
        await callback.answer("Ошибка", show_alert=True)


@router.callback_query(StateFilter(None), F.data.startswith("debt_edit_"))
async def on_debt_edit(callback: CallbackQuery, state: FSMContext, **_kw) -> None:
    debt_id = callback.data.removeprefix("debt_edit_")

    if debt_id.startswith("amt_") or debt_id.startswith("due_") or debt_id.startswith("cmt_"):
        return

    await callback.message.edit_text(
        callback.message.text + "\n\n✏️ *Что изменить?*",
        parse_mode="Markdown",
        reply_markup=debt_edit_kb(debt_id),
    )


@router.callback_query(StateFilter(None), F.data.startswith("debt_edit_amt_"))
async def on_debt_edit_amount(callback: CallbackQuery, state: FSMContext, **_kw) -> None:
    debt_id = callback.data.removeprefix("debt_edit_amt_")
    await state.update_data(editing_debt_id=debt_id)
    await state.set_state(DebtEditFlow.waiting_for_amount)
    await callback.message.edit_text("💰 *Введите новую сумму:*", parse_mode="Markdown")
    await callback.answer()


@router.callback_query(StateFilter(None), F.data.startswith("debt_edit_due_"))
async def on_debt_edit_due_date(callback: CallbackQuery, state: FSMContext, **_kw) -> None:
    debt_id = callback.data.removeprefix("debt_edit_due_")
    await state.update_data(editing_debt_id=debt_id)
    await state.set_state(DebtEditFlow.waiting_for_due_date)
    await callback.message.edit_text("📅 *Введите новую дату (ГГГГ-ММ-ДД):*", parse_mode="Markdown")
    await callback.answer()


@router.callback_query(StateFilter(None), F.data.startswith("debt_edit_cmt_"))
async def on_debt_edit_comment(callback: CallbackQuery, state: FSMContext, **_kw) -> None:
    debt_id = callback.data.removeprefix("debt_edit_cmt_")
    await state.update_data(editing_debt_id=debt_id)
    await state.set_state(DebtEditFlow.waiting_for_comment)
    await callback.message.edit_text("💬 *Введите новый комментарий:*", parse_mode="Markdown")
    await callback.answer()


@router.message(DebtEditFlow.waiting_for_amount, F.text)
async def process_debt_amount(message: Message, state: FSMContext, **_kw) -> None:
    client = get_client()
    fsm_data = await state.get_data()
    debt_id = fsm_data.get("editing_debt_id")
    business_id = fsm_data.get("business_id")

    try:
        amount = float(message.text.strip().replace(",", ".").replace(" ", ""))
    except ValueError:
        await message.answer("❌ Введите число (например: 15000.50).")
        return

    try:
        resp = await client.patch(
            f"/debts/{debt_id}",
            json={"amount": str(amount)},
            params={"business_id": business_id},
        )
        if resp.status_code == 200:
            await state.clear()
            await message.answer(f"✅ Сумма долга обновлена: *{fmt_amount(amount)}*", parse_mode="Markdown", reply_markup=main_keyboard())
        else:
            await message.answer("❌ Не удалось обновить сумму.")
    except Exception as e:
        logger.error(f"Debt amount edit error: {e}")
        await message.answer("❌ Ошибка при обновлении.")


@router.message(DebtEditFlow.waiting_for_due_date, F.text)
async def process_debt_due_date(message: Message, state: FSMContext, **_kw) -> None:
    client = get_client()
    fsm_data = await state.get_data()
    debt_id = fsm_data.get("editing_debt_id")
    business_id = fsm_data.get("business_id")
    due_date = message.text.strip()

    try:
        resp = await client.patch(
            f"/debts/{debt_id}",
            json={"due_date": due_date},
            params={"business_id": business_id},
        )
        if resp.status_code == 200:
            await state.clear()
            await message.answer(f"✅ Дата долга обновлена: *{due_date}*", parse_mode="Markdown", reply_markup=main_keyboard())
        else:
            await message.answer("❌ Не удалось обновить дату.")
    except Exception as e:
        logger.error(f"Debt due date edit error: {e}")
        await message.answer("❌ Ошибка при обновлении.")


@router.message(DebtEditFlow.waiting_for_comment, F.text)
async def process_debt_comment(message: Message, state: FSMContext, **_kw) -> None:
    client = get_client()
    fsm_data = await state.get_data()
    debt_id = fsm_data.get("editing_debt_id")
    business_id = fsm_data.get("business_id")
    comment = message.text.strip()

    try:
        resp = await client.patch(
            f"/debts/{debt_id}",
            json={"comment": comment},
            params={"business_id": business_id},
        )
        if resp.status_code == 200:
            await state.clear()
            await message.answer(f"✅ Комментарий обновлён.", parse_mode="Markdown", reply_markup=main_keyboard())
        else:
            await message.answer("❌ Не удалось обновить комментарий.")
    except Exception as e:
        logger.error(f"Debt comment edit error: {e}")
        await message.answer("❌ Ошибка при обновлении.")
