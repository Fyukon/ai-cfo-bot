"""/report, /day, /week, /month handlers — dead /ai handler removed."""

import httpx
from aiogram import Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from loguru import logger

from bot.utils import fmt_amount, get_client

router = Router(name="reports")


def _format_report(r: dict) -> str:
    income = float(r.get("income_total", 0))
    expense = float(r.get("expense_total", 0))
    profit = float(r.get("profit", 0))
    top_cat = r.get("top_expense_category")
    open_debts = float(r.get("open_debts", 0))
    debts_count = int(r.get("debts_count", 0))
    cashflow_warn = r.get("cashflow_warning", False)
    period_label = {
        "day": "за день",
        "week": "за неделю",
        "month": "за месяц",
    }.get(r.get("period", "month"), "за месяц")

    lines = [
        f"📊 *Отчёт {period_label}*",
        "",
        f"📈 Доход: *{fmt_amount(income)}*",
        f"📉 Расход: *{fmt_amount(expense)}*",
        f"💰 Прибыль: *{fmt_amount(profit)}*",
    ]

    if top_cat and top_cat.get("category"):
        lines.append(
            f"📂 Топ расхода: *{top_cat['category']}* — "
            f"{fmt_amount(float(top_cat.get('amount', 0)))}"
        )

    if debts_count > 0:
        lines.append(f"🔔 Открытых долгов: *{debts_count}* на {fmt_amount(open_debts)}")

    if cashflow_warn:
        lines.append("\n⚠️ *Внимание:* расходы превышают доходы! Проверьте бюджет.")

    return "\n".join(lines)


async def _fetch_and_send_report(message: Message, client: httpx.AsyncClient, business_id: str, period: str) -> None:
    try:
        resp = await client.get("/reports/summary", params={
            "business_id": business_id,
            "period": period,
        })
        if resp.status_code != 200:
            await message.answer(f"❌ Не удалось загрузить отчёт за {period}.")
            return

        data = resp.json()
        await message.answer(_format_report(data), parse_mode="Markdown")

    except Exception as e:
        logger.error(f"Report fetch error (period={period}): {e}")
        await message.answer("❌ Ошибка загрузки отчёта.")


@router.message(StateFilter(None), Command("report"))
@router.message(StateFilter(None), Command("month"))
async def cmd_month(message: Message, state: FSMContext, **_kw) -> None:
    client = get_client()
    fsm_data = await state.get_data()
    business_id = fsm_data.get("business_id")
    if not business_id:
        await message.answer("❌ Сначала создайте бизнес через /start.")
        return
    await _fetch_and_send_report(message, client, business_id, "month")


@router.message(StateFilter(None), Command("day"))
async def cmd_day(message: Message, state: FSMContext, **_kw) -> None:
    client = get_client()
    fsm_data = await state.get_data()
    business_id = fsm_data.get("business_id")
    if not business_id:
        await message.answer("❌ Сначала создайте бизнес через /start.")
        return
    await _fetch_and_send_report(message, client, business_id, "day")


@router.message(StateFilter(None), Command("week"))
async def cmd_week(message: Message, state: FSMContext, **_kw) -> None:
    client = get_client()
    fsm_data = await state.get_data()
    business_id = fsm_data.get("business_id")
    if not business_id:
        await message.answer("❌ Сначала создайте бизнес через /start.")
        return
    await _fetch_and_send_report(message, client, business_id, "week")
