"""Main message handler — catches all text messages, routes by AI intent."""

import httpx
from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from loguru import logger

from bot.middlewares.db import get_api_client
from bot.keyboards.inline import debt_actions_kb, edit_transaction_kb

router = Router(name="message_handler")

HELP_HINT = (
    "🤔 Не удалось распознать. Попробуйте:\n"
    "• «расход 1500 такси»\n"
    "• «доход 5000 продажа»\n"
    "• «долг 10000 от ИП Иванов»\n"
    "• «отчёт за месяц»\n"
    "• «кто мне должен?»"
)


def _fmt_amount(amount: float) -> str:
    """Format amount with thousand separators and ₽ sign."""
    return f"{amount:,.0f} ₽".replace(",", " ")


@router.message(F.text, ~F.text.startswith("/"))
async def handle_any_text(message: Message, state: FSMContext, **_kw) -> None:
    """Catch-all text handler — routes via AI parse-message intent."""
    client = get_api_client()
    text = message.text.strip()

    # Get business context from FSM
    fsm_data = await state.get_data()
    business_id = fsm_data.get("business_id")
    user_id = fsm_data.get("user_id")

    if not business_id or not user_id:
        await message.answer("❌ Сначала создайте бизнес через /start.")
        return

    # Parse message via AI
    try:
        parse_resp = await client.post("/ai/parse-message", json={"text": text})
        if parse_resp.status_code != 200:
            await message.answer(HELP_HINT)
            return

        result = parse_resp.json()
        # API returns flat JSON, not wrapped in {"parsed": ...}
        parsed = result if "intent" in result else result.get("parsed", {})
        intent = parsed.get("intent", "unknown")

    except Exception as e:
        logger.error(f"AI parse error in message handler: {e}")
        await message.answer("❌ Ошибка обработки. Попробуйте позже.")
        return

    # Route by intent
    if intent == "create_transaction":
        await _handle_create_transaction(message, client, parsed, text, business_id, user_id)

    elif intent == "create_debt":
        await _handle_create_debt(message, client, parsed, business_id)

    elif intent in ("ask_report", "ask_summary"):
        await _handle_ask_report(message, client, business_id)

    elif intent == "ask_debts":
        await _handle_ask_debts(message, client, business_id)

    elif intent == "edit_last_transaction":
        await _handle_edit_last(message, client, business_id)

    else:
        await message.answer(HELP_HINT)


# ── Intent handlers ──────────────────────────────


async def _handle_create_transaction(
    message: Message,
    client: httpx.AsyncClient,
    parsed: dict,
    raw_text: str,
    business_id: str,
    user_id: str,
) -> None:
    """Create a transaction from parsed AI data."""
    tx_type = parsed.get("type", "expense")
    amount = parsed.get("amount", 0)
    category = parsed.get("category_hint", parsed.get("category", ""))
    counterparty = parsed.get("counterparty_name", parsed.get("counterparty", ""))
    comment = parsed.get("comment", "")
    tx_date = parsed.get("date")
    confidence = float(parsed.get("confidence", 0.85))

    type_label = "📈 Доход" if tx_type == "income" else "📉 Расход"

    try:
        body = {
            "type": tx_type,
            "amount": str(amount),
            "counterparty_name": counterparty or None,
            "transaction_date": tx_date or message.date.strftime("%Y-%m-%d"),
            "comment": comment or None,
            "source": "manual_text",
            "raw_text": raw_text,
            "ai_confidence": confidence,
        }
        body = {k: v for k, v in body.items() if v is not None or k in ("type", "amount", "source", "transaction_date")}

        save_resp = await client.post(
            "/transactions",
            params={"business_id": business_id, "user_id": user_id},
            json=body,
        )
        if save_resp.status_code in (200, 201):
            lines = [f"{type_label}: *{_fmt_amount(float(amount))}*"]
            if category:
                lines.append(f"📂 {category}")
            if counterparty:
                lines.append(f"🏢 {counterparty}")
            await message.answer("✅ *Сохранено:*\n" + "\n".join(lines), parse_mode="Markdown")
        else:
            logger.warning(f"Save tx failed: {save_resp.status_code} {save_resp.text}")
            await message.answer("❌ Не удалось сохранить операцию.")
    except Exception as e:
        logger.error(f"Transaction save error: {e}")
        await message.answer("❌ Ошибка сохранения.")


async def _handle_create_debt(
    message: Message,
    client: httpx.AsyncClient,
    parsed: dict,
    business_id: str,
) -> None:
    """Create a debt record from parsed AI data."""
    direction = parsed.get("direction", "client_owes_us")
    amount = parsed.get("amount", 0)
    counterparty = parsed.get("counterparty_name", parsed.get("counterparty", ""))
    comment = parsed.get("comment", "")
    due_date = parsed.get("due_date")

    dir_label = "🟢 Нам должны" if direction == "client_owes_us" else "🔴 Мы должны"

    try:
        body = {
            "direction": direction,
            "amount": str(amount),
            "counterparty_name": counterparty or None,
            "due_date": due_date or None,
            "comment": comment or None,
        }
        body = {k: v for k, v in body.items() if v is not None or k in ("direction", "amount")}

        resp = await client.post("/debts", params={"business_id": business_id}, json=body)
        if resp.status_code in (200, 201):
            debt = resp.json()
            debt_id = debt.get("id", "")
            lines = [f"{dir_label}: *{_fmt_amount(float(amount))}*"]
            if counterparty:
                lines.append(f"🏢 {counterparty}")
            await message.answer(
                "✅ *Долг записан:*\n" + "\n".join(lines),
                parse_mode="Markdown",
                reply_markup=debt_actions_kb(debt_id),
            )
        else:
            await message.answer("❌ Не удалось записать долг.")
    except Exception as e:
        logger.error(f"Debt create error: {e}")
        await message.answer("❌ Ошибка при создании долга.")


async def _handle_ask_report(
    message: Message,
    client: httpx.AsyncClient,
    business_id: str,
) -> None:
    """Fetch and display a monthly financial summary."""
    try:
        resp = await client.get("/reports/summary", params={
            "business_id": business_id,
            "period": "month",
        })
        if resp.status_code != 200:
            await message.answer("❌ Не удалось загрузить отчёт.")
            return

        r = resp.json()
        income = float(r.get("income_total", 0))
        expense = float(r.get("expense_total", 0))
        profit = float(r.get("profit", 0))
        top_cat = r.get("top_expense_category")
        open_debts = float(r.get("open_debts", 0))
        debts_count = int(r.get("debts_count", 0))
        cashflow_warn = r.get("cashflow_warning", False)

        lines = [
            "📊 *Отчёт за месяц*",
            "",
            f"📈 Доход: *{_fmt_amount(income)}*",
            f"📉 Расход: *{_fmt_amount(expense)}*",
            f"💰 Прибыль: *{_fmt_amount(profit)}*",
        ]

        if top_cat and top_cat.get("category"):
            lines.append(f"📂 Топ расхода: *{top_cat['category']}* — {_fmt_amount(float(top_cat.get('amount', 0)))}")

        if debts_count > 0:
            lines.append(f"🔔 Открытых долгов: *{debts_count}* на {_fmt_amount(open_debts)}")

        if cashflow_warn:
            lines.append("⚠️ *Внимание:* расходы превышают доходы!")

        await message.answer("\n".join(lines), parse_mode="Markdown")

    except Exception as e:
        logger.error(f"Report fetch error: {e}")
        await message.answer("❌ Ошибка загрузки отчёта.")


async def _handle_ask_debts(
    message: Message,
    client: httpx.AsyncClient,
    business_id: str,
) -> None:
    """Fetch and display open debts."""
    try:
        resp = await client.get("/debts", params={
            "business_id": business_id,
            "status": "open",
        })
        if resp.status_code != 200:
            await message.answer("❌ Не удалось загрузить долги.")
            return

        body = resp.json()
        items = body if isinstance(body, list) else body.get("items", [])
        if not items:
            await message.answer("✅ Открытых долгов нет.")
            return

        lines = ["🔔 *Открытые долги:*", ""]
        total = 0.0
        for d in items:
            direction = "🟢 Нам должны" if d.get("direction") == "client_owes_us" else "🔴 Мы должны"
            amt = float(d.get("amount", 0))
            cp = d.get("counterparty_name", d.get("counterparty", "—"))
            total += amt
            lines.append(f"{direction} {_fmt_amount(amt)} — {cp}")

        lines.append("")
        lines.append(f"📌 *Всего:* {_fmt_amount(total)}")

        await message.answer("\n".join(lines), parse_mode="Markdown")

    except Exception as e:
        logger.error(f"Debts fetch error: {e}")
        await message.answer("❌ Ошибка загрузки долгов.")


async def _handle_edit_last(
    message: Message,
    client: httpx.AsyncClient,
    business_id: str,
) -> None:
    """Fetch last transaction and show edit buttons."""
    try:
        resp = await client.get("/transactions", params={
            "business_id": business_id,
            "limit": 1, "offset": 0,
        })
        if resp.status_code != 200:
            await message.answer("❌ Не удалось загрузить последнюю операцию.")
            return

        body = resp.json()
        items = body if isinstance(body, list) else body.get("items", [])
        if not items:
            await message.answer("📭 Операций пока нет.")
            return

        tx = items[0]
        tx_id = tx.get("id", "")
        tx_type = tx.get("type", "expense")
        amount = float(tx.get("amount", 0))
        cat = tx.get("category_name", tx.get("category_id", ""))
        cp = tx.get("counterparty_name", tx.get("counterparty", ""))
        comment = tx.get("comment", "")
        tx_date = tx.get("transaction_date", "")

        type_label = "📈 Доход" if tx_type == "income" else "📉 Расход"
        lines = [
            f"📝 *Последняя операция:*",
            f"{type_label}: {_fmt_amount(amount)}",
        ]
        if cp:
            lines.append(f"🏢 {cp}")
        if cat:
            lines.append(f"📂 {cat}")
        if comment:
            lines.append(f"💬 {comment}")
        if tx_date:
            lines.append(f"📅 {tx_date}")

        await message.answer(
            "\n".join(lines),
            parse_mode="Markdown",
            reply_markup=edit_transaction_kb(tx_id),
        )

    except Exception as e:
        logger.error(f"Edit last tx error: {e}")
        await message.answer("❌ Ошибка загрузки.")
