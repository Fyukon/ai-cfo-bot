"""Main message handler — catches all text messages, routes by AI intent."""

import httpx
from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from loguru import logger

from bot.middlewares.db import get_api_client
from bot.keyboards.inline import debt_actions_kb, edit_transaction_kb
from bot.keyboards.reply import main_keyboard

router = Router(name="message_handler")

HELP_HINT = (
    "🤔 Не удалось распознать. Попробуйте:\n"
    "• «расход 1500 такси»\n"
    "• «доход 5000 продажа»\n"
    "• «долг 10000 от ИП Иванов»\n"
    "• «отчёт за месяц»\n"
    "• «сколько потратил на рекламу?»\n"
    "• «сравни с прошлым месяцем»\n"
    "• «есть аномалии?»"
)


def _fmt_amount(amount: float) -> str:
    """Format amount with thousand separators and ₽ sign."""
    return f"{amount:,.0f} ₽".replace(",", " ")


def _fmt_delta(delta: dict) -> str:
    """Format delta with arrow."""
    amt = delta["amount"]
    pct = delta["percent"]
    if amt > 0:
        return f"📈 +{_fmt_amount(amt)} (+{pct}%)"
    elif amt < 0:
        return f"📉 {_fmt_amount(amt)} ({pct}%)"
    return "0 (без изменений)"


# ── Keyboard button handlers (must be before catch-all) ─────────


@router.message(F.text == "📊 Отчёт за день")
async def btn_report_day(message: Message, state: FSMContext, **_kw) -> None:
    client = get_api_client()
    fsm_data = await state.get_data()
    business_id = fsm_data.get("business_id")
    if not business_id:
        await message.answer("❌ Сначала создайте бизнес через /start.")
        return
    await _fetch_and_send_report(message, client, business_id, "day")


@router.message(F.text == "📅 Отчёт за месяц")
async def btn_report_month(message: Message, state: FSMContext, **_kw) -> None:
    client = get_api_client()
    fsm_data = await state.get_data()
    business_id = fsm_data.get("business_id")
    if not business_id:
        await message.answer("❌ Сначала создайте бизнес через /start.")
        return
    await _fetch_and_send_report(message, client, business_id, "month")


@router.message(F.text == "➕ Добавить операцию")
async def btn_add(message: Message, **_kw) -> None:
    await message.answer(
        "✍️ Напишите операцию в свободной форме:\n"
        "• «расход 1500 такси»\n"
        "• «доход 5000 продажа»\n"
        "• «клиент Иван должен 10000»"
    )


@router.message(F.text == "🔔 Долги")
async def btn_debts(message: Message, state: FSMContext, **_kw) -> None:
    client = get_api_client()
    fsm_data = await state.get_data()
    business_id = fsm_data.get("business_id")
    if not business_id:
        await message.answer("❌ Сначала создайте бизнес через /start.")
        return
    await _handle_ask_debts(message, client, business_id)


@router.message(F.text == "📂 Категории")
async def btn_categories(message: Message, state: FSMContext, **_kw) -> None:
    client = get_api_client()
    fsm_data = await state.get_data()
    business_id = fsm_data.get("business_id")
    if not business_id:
        await message.answer("❌ Сначала создайте бизнес через /start.")
        return
    try:
        resp = await client.get("/categories", params={"business_id": business_id})
        resp.raise_for_status()
        categories = resp.json()
        cat_list = categories if isinstance(categories, list) else categories.get("items", [])
        if not cat_list:
            await message.answer("📂 Нет категорий. Они создаются автоматически.")
            return
        income_cats = [c for c in cat_list if c.get("type") == "income"]
        expense_cats = [c for c in cat_list if c.get("type") == "expense"]
        text = "📂 *Категории*\n\n"
        if income_cats:
            text += "*Доходы:*\n" + "\n".join(f"  • {c['name']}" for c in income_cats[:10])
        if expense_cats:
            text += "\n\n*Расходы:*\n" + "\n".join(f"  • {c['name']}" for c in expense_cats[:20])
        await message.answer(text, parse_mode="Markdown")
    except Exception as e:
        logger.error(f"Categories btn error: {e}")
        await message.answer("❌ Не удалось загрузить категории.")


@router.message(F.text == "📤 Экспорт")
async def btn_export(message: Message, state: FSMContext, **_kw) -> None:
    from bot.keyboards.inline import export_period_kb
    await message.answer("📤 Выберите период для экспорта:", reply_markup=export_period_kb())


# ── Catch-all text handler ──────────────────────


@router.message(F.text, ~F.text.startswith("/"))
async def handle_any_text(message: Message, state: FSMContext, **_kw) -> None:
    """Catch-all text handler — routes via AI parse-message intent."""
    client = get_api_client()
    text = message.text.strip()

    fsm_data = await state.get_data()
    business_id = fsm_data.get("business_id")
    user_id = fsm_data.get("user_id")

    if not business_id or not user_id:
        await message.answer("❌ Сначала создайте бизнес через /start.")
        return

    try:
        parse_resp = await client.post("/ai/parse-message", json={"text": text})
        if parse_resp.status_code != 200:
            await message.answer(HELP_HINT)
            return

        result = parse_resp.json()
        parsed = result if "intent" in result else result.get("parsed", {})
        intent = parsed.get("intent", "unknown")

    except Exception as e:
        logger.error(f"AI parse error in message handler: {e}")
        await message.answer("❌ Ошибка обработки. Попробуйте позже.")
        return

    if intent == "create_transaction":
        await _handle_create_transaction(message, client, parsed, text, business_id, user_id)
    elif intent == "create_debt":
        await _handle_create_debt(message, client, parsed, business_id)
    elif intent in ("ask_report", "ask_summary"):
        await _handle_ask_report(message, client, business_id, parsed)
    elif intent == "ask_debts":
        await _handle_ask_debts(message, client, business_id)
    elif intent == "edit_last_transaction":
        await _handle_edit_last(message, client, business_id)
    elif intent == "ask_question":
        await _handle_ask_question(message, client, business_id, parsed)
    elif intent == "compare_periods":
        await _handle_compare_periods(message, client, business_id, parsed)
    elif intent == "anomaly_check":
        await _handle_anomaly_check(message, client, business_id)
    else:
        await message.answer(HELP_HINT)


# ── Intent handlers ──────────────────────────────


async def _fetch_and_send_report(message: Message, client: httpx.AsyncClient, business_id: str, period: str) -> None:
    """Fetch and display a report for given period."""
    try:
        resp = await client.get("/reports/summary", params={"business_id": business_id, "period": period})
        if resp.status_code != 200:
            await message.answer(f"❌ Не удалось загрузить отчёт за {period}.")
            return
        r = resp.json()
        income = float(r.get("income_total", 0))
        expense = float(r.get("expense_total", 0))
        profit = float(r.get("profit", 0))
        top_cat = r.get("top_expense_category")
        open_debts = float(r.get("open_debts", 0))
        debts_count = int(r.get("debts_count", 0))
        cashflow_warn = r.get("cashflow_warning", False)
        period_label = {"day": "за день", "week": "за неделю", "month": "за месяц"}.get(period, period)

        lines = [
            f"📊 *Отчёт {period_label}*",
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


async def _handle_create_transaction(
    message: Message, client: httpx.AsyncClient, parsed: dict,
    raw_text: str, business_id: str, user_id: str,
) -> None:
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
            "type": tx_type, "amount": str(amount),
            "counterparty_name": counterparty or None,
            "transaction_date": tx_date or message.date.strftime("%Y-%m-%d"),
            "comment": comment or None,
            "source": "manual_text", "raw_text": raw_text, "ai_confidence": confidence,
        }
        body = {k: v for k, v in body.items() if v is not None or k in ("type", "amount", "source", "transaction_date")}
        save_resp = await client.post("/transactions", params={"business_id": business_id, "user_id": user_id}, json=body)
        if save_resp.status_code in (200, 201):
            lines = [f"{type_label}: *{_fmt_amount(float(amount))}*"]
            if category: lines.append(f"📂 {category}")
            if counterparty: lines.append(f"🏢 {counterparty}")
            await message.answer("✅ *Сохранено:*\n" + "\n".join(lines), parse_mode="Markdown")
        else:
            logger.warning(f"Save tx failed: {save_resp.status_code} {save_resp.text}")
            await message.answer("❌ Не удалось сохранить операцию.")
    except Exception as e:
        logger.error(f"Transaction save error: {e}")
        await message.answer("❌ Ошибка сохранения.")


async def _handle_create_debt(message: Message, client: httpx.AsyncClient, parsed: dict, business_id: str) -> None:
    direction = parsed.get("direction", "client_owes_us")
    amount = parsed.get("amount", 0)
    counterparty = parsed.get("counterparty_name", parsed.get("counterparty", ""))
    comment = parsed.get("comment", "")
    due_date = parsed.get("due_date")
    dir_label = "🟢 Нам должны" if direction == "client_owes_us" else "🔴 Мы должны"

    try:
        body = {"direction": direction, "amount": str(amount), "counterparty_name": counterparty or None,
                "due_date": due_date or None, "comment": comment or None}
        body = {k: v for k, v in body.items() if v is not None or k in ("direction", "amount")}
        resp = await client.post("/debts", params={"business_id": business_id}, json=body)
        if resp.status_code in (200, 201):
            debt = resp.json()
            lines = [f"{dir_label}: *{_fmt_amount(float(amount))}*"]
            if counterparty: lines.append(f"🏢 {counterparty}")
            await message.answer("✅ *Долг записан:*\n" + "\n".join(lines), parse_mode="Markdown",
                                 reply_markup=debt_actions_kb(debt.get("id", "")))
        else:
            await message.answer("❌ Не удалось записать долг.")
    except Exception as e:
        logger.error(f"Debt create error: {e}")
        await message.answer("❌ Ошибка при создании долга.")


async def _handle_ask_report(message: Message, client: httpx.AsyncClient, business_id: str, parsed: dict = None) -> None:
    period = (parsed or {}).get("period_hint") or "month"
    await _fetch_and_send_report(message, client, business_id, period)


async def _handle_ask_debts(message: Message, client: httpx.AsyncClient, business_id: str) -> None:
    try:
        resp = await client.get("/debts", params={"business_id": business_id, "status": "open"})
        if resp.status_code != 200:
            await message.answer("❌ Не удалось загрузить долги."); return
        body = resp.json()
        items = body if isinstance(body, list) else body.get("items", [])
        if not items:
            await message.answer("✅ Открытых долгов нет."); return
        lines = ["🔔 *Открытые долги:*", ""]
        total = 0.0
        for d in items:
            direction = "🟢 Нам должны" if d.get("direction") == "client_owes_us" else "🔴 Мы должны"
            amt = float(d.get("amount", 0)); total += amt
            cp = d.get("counterparty_name", d.get("counterparty", "—"))
            lines.append(f"{direction} {_fmt_amount(amt)} — {cp}")
        lines.append(""); lines.append(f"📌 *Всего:* {_fmt_amount(total)}")
        await message.answer("\n".join(lines), parse_mode="Markdown")
    except Exception as e:
        logger.error(f"Debts fetch error: {e}")
        await message.answer("❌ Ошибка загрузки долгов.")


async def _handle_edit_last(message: Message, client: httpx.AsyncClient, business_id: str) -> None:
    try:
        resp = await client.get("/transactions", params={"business_id": business_id, "limit": 1, "offset": 0})
        if resp.status_code != 200:
            await message.answer("❌ Не удалось загрузить последнюю операцию."); return
        body = resp.json()
        items = body if isinstance(body, list) else body.get("items", [])
        if not items:
            await message.answer("📭 Операций пока нет."); return
        tx = items[0]
        type_label = "📈 Доход" if tx.get("type") == "income" else "📉 Расход"
        lines = ["📝 *Последняя операция:*", f"{type_label}: {_fmt_amount(float(tx.get('amount', 0)))}"]
        if tx.get("counterparty_name"): lines.append(f"🏢 {tx['counterparty_name']}")
        if tx.get("category_name"): lines.append(f"📂 {tx['category_name']}")
        await message.answer("\n".join(lines), parse_mode="Markdown",
                             reply_markup=edit_transaction_kb(tx.get("id", "")))
    except Exception as e:
        logger.error(f"Edit last tx error: {e}")
        await message.answer("❌ Ошибка загрузки.")


async def _handle_ask_question(message: Message, client: httpx.AsyncClient, business_id: str, parsed: dict) -> None:
    """Handle free-form financial questions via AI."""
    question = parsed.get("question") or message.text

    await message.answer("🤔 *Анализирую данные...*", parse_mode="Markdown")

    try:
        resp = await client.post("/ai/ask-question", json={
            "business_id": business_id,
            "question": question,
        })
        if resp.status_code == 200:
            data = resp.json()
            answer = data.get("answer", "Не удалось проанализировать.")
            await message.answer(f"💡 *Ответ:*\n{answer}", parse_mode="Markdown")
        else:
            await message.answer("❌ Не удалось получить ответ. Попробуйте позже.")
    except Exception as e:
        logger.error(f"Ask question error: {e}")
        await message.answer("❌ Ошибка при анализе.")


async def _handle_compare_periods(message: Message, client: httpx.AsyncClient, business_id: str, parsed: dict) -> None:
    """Handle period comparison request."""
    period = parsed.get("period_hint") or "month"

    try:
        resp = await client.get("/ai/compare", params={"business_id": business_id, "period": period})
        if resp.status_code != 200:
            await message.answer("❌ Не удалось сравнить периоды.")
            return

        data = resp.json()
        cur = data["current"]
        prev = data["previous"]
        delta = data["delta"]

        lines = [
            f"📊 *Сравнение: этот месяц vs прошлый*",
            "",
            f"📈 Доход: {_fmt_amount(cur['income'])} → {_fmt_delta(delta['income'])}",
            f"📉 Расход: {_fmt_amount(cur['expense'])} → {_fmt_delta(delta['expense'])}",
            f"💰 Прибыль: {_fmt_amount(cur['profit'])} → {_fmt_delta(delta['profit'])}",
        ]
        await message.answer("\n".join(lines), parse_mode="Markdown")
    except Exception as e:
        logger.error(f"Compare periods error: {e}")
        await message.answer("❌ Ошибка сравнения периодов.")


async def _handle_anomaly_check(message: Message, client: httpx.AsyncClient, business_id: str) -> None:
    """Check for financial anomalies."""
    await message.answer("🔍 *Ищу аномалии...*", parse_mode="Markdown")

    try:
        resp = await client.get("/ai/anomalies", params={"business_id": business_id})
        if resp.status_code != 200:
            await message.answer("❌ Не удалось проверить аномалии.")
            return

        data = resp.json()
        anomalies = data.get("anomalies", [])

        if not anomalies:
            await message.answer("✅ Аномалий не обнаружено. Всё в пределах нормы.")
            return

        lines = [f"⚠️ *Найдено аномалий: {len(anomalies)}*", ""]
        for a in anomalies[:5]:
            lines.append(f"• {a['message']}")

        await message.answer("\n".join(lines), parse_mode="Markdown")
    except Exception as e:
        logger.error(f"Anomaly check error: {e}")
        await message.answer("❌ Ошибка при проверке аномалий.")
