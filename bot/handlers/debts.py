"""/debts command and debt action callbacks."""

import httpx
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from loguru import logger

from bot.middlewares.db import get_api_client
from bot.keyboards.inline import debt_actions_kb

router = Router(name="debts")


def _fmt_amount(amount: float) -> str:
    """Format amount with thousand separators and ₽ sign."""
    return f"{amount:,.0f} ₽".replace(",", " ")


@router.message(Command("debts"))
async def cmd_debts(message: Message, state: FSMContext, **_kw) -> None:
    """Show list of open debts."""
    client = get_api_client()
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

        lines = ["🔔 *Открытые долги:*", ""]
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
            line = f"{dir_label} {_fmt_amount(amt)} — {cp}"
            if due:
                line += f" (до {due})"
            lines.append(line)

            # Send inline keyboard for each debt
            await message.answer(
                line,
                parse_mode="Markdown",
                reply_markup=debt_actions_kb(debt_id),
            )

        lines.append("")
        lines.append(f"📌 *Всего открытых долгов:* {_fmt_amount(total)}")
        await message.answer("\n".join(lines), parse_mode="Markdown")

    except Exception as e:
        logger.error(f"Debts list error: {e}")
        await message.answer("❌ Ошибка загрузки долгов.")


@router.callback_query(F.data.startswith("debt_pay_"))
async def on_debt_pay(callback: CallbackQuery, **_kw) -> None:
    """Mark a debt as paid."""
    client = get_api_client()
    debt_id = callback.data.removeprefix("debt_pay_")

    try:
        resp = await client.patch(f"/debts/{debt_id}", json={"status": "paid"})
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


@router.callback_query(F.data.startswith("debt_cancel_"))
async def on_debt_cancel(callback: CallbackQuery, **_kw) -> None:
    """Mark a debt as cancelled."""
    client = get_api_client()
    debt_id = callback.data.removeprefix("debt_cancel_")

    try:
        resp = await client.patch(f"/debts/{debt_id}", json={"status": "cancelled"})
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
