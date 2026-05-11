"""/report, /day, /week, /month and /ai report handlers."""

import httpx
from aiogram import Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from loguru import logger

from bot.middlewares.db import get_api_client

router = Router(name="reports")


def _fmt_amount(amount: float) -> str:
    """Format amount with thousand separators and ₽ sign."""
    return f"{amount:,.0f} ₽".replace(",", " ")


def _format_report(r: dict) -> str:
    """Format a report summary dict into a Telegram message string."""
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
        f"📈 Доход: *{_fmt_amount(income)}*",
        f"📉 Расход: *{_fmt_amount(expense)}*",
        f"💰 Прибыль: *{_fmt_amount(profit)}*",
    ]

    if top_cat and top_cat.get("category"):
        lines.append(
            f"📂 Топ расхода: *{top_cat['category']}* — "
            f"{_fmt_amount(float(top_cat.get('amount', 0)))}"
        )

    if debts_count > 0:
        lines.append(f"🔔 Открытых долгов: *{debts_count}* на {_fmt_amount(open_debts)}")

    if cashflow_warn:
        lines.append("\n⚠️ *Внимание:* расходы превышают доходы! Проверьте бюджет.")

    return "\n".join(lines)


async def _fetch_and_send_report(message: Message, client: httpx.AsyncClient, business_id: str, period: str) -> None:
    """Fetch report summary from API and send it to the user."""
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


@router.message(Command("report"))
@router.message(Command("month"))
async def cmd_month(message: Message, state: FSMContext, **_kw) -> None:
    """Show monthly financial report."""
    client = get_api_client()
    fsm_data = await state.get_data()
    business_id = fsm_data.get("business_id")
    if not business_id:
        await message.answer("❌ Сначала создайте бизнес через /start.")
        return
    await _fetch_and_send_report(message, client, business_id, "month")


@router.message(Command("day"))
async def cmd_day(message: Message, state: FSMContext, **_kw) -> None:
    """Show daily financial report."""
    client = get_api_client()
    fsm_data = await state.get_data()
    business_id = fsm_data.get("business_id")
    if not business_id:
        await message.answer("❌ Сначала создайте бизнес через /start.")
        return
    await _fetch_and_send_report(message, client, business_id, "day")


@router.message(Command("week"))
async def cmd_week(message: Message, state: FSMContext, **_kw) -> None:
    """Show weekly financial report."""
    client = get_api_client()
    fsm_data = await state.get_data()
    business_id = fsm_data.get("business_id")
    if not business_id:
        await message.answer("❌ Сначала создайте бизнес через /start.")
        return
    await _fetch_and_send_report(message, client, business_id, "week")


@router.message(Command("ai"))
async def cmd_ai_report(message: Message, state: FSMContext, **_kw) -> None:
    """Generate AI commentary on weekly financials."""
    client = get_api_client()
    fsm_data = await state.get_data()
    business_id = fsm_data.get("business_id")
    if not business_id:
        await message.answer("❌ Сначала создайте бизнес через /start.")
        return

    try:
        # Fetch weekly summary
        summary_resp = await client.get("/reports/summary", params={
            "business_id": business_id,
            "period": "week",
        })
        if summary_resp.status_code != 200:
            await message.answer("❌ Не удалось загрузить данные для AI-анализа.")
            return

        summary = summary_resp.json()

        # Send summary first
        await message.answer(_format_report(summary), parse_mode="Markdown")

        # Generate AI commentary
        ai_payload = {
            "business_id": business_id,
            "period": "week",
            "income_total": float(summary.get("income_total", 0)),
            "expense_total": float(summary.get("expense_total", 0)),
            "profit": float(summary.get("profit", 0)),
            "expenses_by_category": summary.get("expenses_by_category", []),
            "open_debts": float(summary.get("open_debts", 0)),
            "debts_count": int(summary.get("debts_count", 0)),
        }

        ai_resp = await client.post("/ai/generate-report", json=ai_payload)
        if ai_resp.status_code == 200:
            ai_data = ai_resp.json()
            commentary = ai_data.get("commentary", "")
            if commentary:
                await message.answer(f"🤖 *AI-анализ:*\n\n{commentary}", parse_mode="Markdown")
        else:
            logger.warning(f"AI report generation failed: {ai_resp.status_code}")

    except Exception as e:
        logger.error(f"AI report error: {e}")
        await message.answer("❌ Ошибка при генерации AI-отчёта.")
