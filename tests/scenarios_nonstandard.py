#!/usr/bin/env python3
"""Non-standard scenarios: 3 users with complex, messy financial flows."""
import asyncio
import httpx
import sys
from datetime import date, timedelta

API = "http://127.0.0.1:8000/api"

today = date.today()
yesterday = today - timedelta(days=1)
week_ago = today - timedelta(days=7)
month_ago = today.replace(day=1) - timedelta(days=1)
two_days_ago = today - timedelta(days=2)

# ──────────────────────────────────────────────
# Scenario 1: АЛЁНА — хаотичный Telegram-магазин косметики
# Проблемы: смешивает личные и бизнес-расходы, забывает записывать,
# клиенты переводят частями, возвраты, реклама то густо то пусто
# ──────────────────────────────────────────────

SCENARIO_ALENA = {
    "telegram_id": 99001,
    "username": "alena_cosmo",
    "full_name": "Алёна Косметик",
    "business_name": "Cosmo Beauty Shop",
    "operations": [
        # День 1: старт месяца, закупка товара
        {
            "raw": "купила корейскую косметику на 45000 для магазина, оплатила с личной карты",
            "expected": {"intent": "create_transaction", "type": "expense", "amount": 45000, "category_hint": "закупка товара"}
        },
        # Первая продажа
        {"raw": "продала крем и маску, клиентка перевела 8500 на карту", "expected": {"intent": "create_transaction", "type": "income", "amount": 8500}},
        # Частичная оплата
        {"raw": "клиентка Марина прислала 3000, осталось ещё 4500 за набор", "expected": {"intent": "create_transaction", "type": "income", "amount": 3000, "counterparty_name": "Марина"}},
        # Смешанный перевод
        {"raw": "муж скинул 15000, из них 5000 мои личные на продукты, 10000 в бизнес на рекламу", "expected": {"intent": "create_transaction", "type": "income", "amount": 10000}},
        # Расход с возвратом
        {"raw": "реклама в инстаграм 12000, но 2000 вернули потом", "expected": {"intent": "create_transaction", "type": "expense", "amount": 12000, "category_hint": "реклама"}},
        {"raw": "возврат за рекламу 2000 от инстаграма", "expected": {"intent": "create_transaction", "type": "income", "amount": 2000}},
        # Долг поставщику
        {"raw": "должна поставщику ИП Ким за новую партию 23000, оплачу через неделю", "expected": {"intent": "create_debt", "amount": 23000, "direction": "we_owe_client"}},
        # Вопрос про конкретную категорию
        {"raw": "сколько я потратила на рекламу в этом месяце всего?", "expected": {"intent": "ask_question"}},
        # Нестандартный запрос
        {"raw": "какой клиент принёс больше всех денег за последнее время?", "expected": {"intent": "ask_question"}},
        # Сравнение
        {"raw": "сравни доходы за эту неделю с прошлой", "expected": {"intent": "compare_periods"}},
        # Запрос аномалий
        {"raw": "мне кажется расходы резко выросли, проверь аномалии", "expected": {"intent": "anomaly_check"}},
        # Сложный кейс: оптовая продажа с долгом
        {"raw": "продала подруге Лене наборов на 18000, она пока отдала только 5000, остальное до конца месяца", "expected": {"intent": "create_debt", "amount": 13000, "direction": "client_owes_us"}},
    ]
}

# ──────────────────────────────────────────────
# Scenario 2: ДЕНИС — автосервис, много мелких операций
# Проблемы: закупка запчастей, зарплаты, аренда, клиенты с долгами,
# несколько каналов оплаты, возвраты запчастей
# ──────────────────────────────────────────────

SCENARIO_DENIS = {
    "telegram_id": 99002,
    "username": "denis_auto",
    "full_name": "Денис Автосервис",
    "business_name": "AutoFix Garage",
    "operations": [
        # Крупная закупка
        {"raw": "закупил масла и фильтры на 32000 у поставщика АвтоМаг", "expected": {"intent": "create_transaction", "type": "expense", "amount": 32000}},
        # Доход от клиента
        {"raw": "клиент оплатил замену масла 4000 и диагностику 2000, итого 6000", "expected": {"intent": "create_transaction", "type": "income", "amount": 6000}},
        # Аренда
        {"raw": "оплатил аренду бокса 35000 за месяц вчера", "expected": {"intent": "create_transaction", "type": "expense", "amount": 35000, "date": yesterday.isoformat()}},
        # Зарплата механику
        {"raw": "зарплата Коле механику 40000 за прошлый месяц", "expected": {"intent": "create_transaction", "type": "expense", "amount": 40000}},
        # Клиент с долгом
        {"raw": "клиент Сергей должен за ремонт коробки 65000, обещал через 2 недели", "expected": {"intent": "create_debt", "amount": 65000, "counterparty_name": "Сергей"}},
        # Частичная оплата долга
        {"raw": "Сергей отдал часть долга 30000", "expected": {"intent": "create_transaction", "type": "income", "amount": 30000}},
        # Запрос аналитики
        {"raw": "на что я больше всего трачу в этом месяце?", "expected": {"intent": "ask_question"}},
        # Нестандартный вопрос
        {"raw": "сколько у меня реально своих денег осталось после всех расходов?", "expected": {"intent": "ask_question"}},
        # Ещё операции
        {"raw": "купил запчасти для Тойоты клиента на 8700, клиент оплатит позже", "expected": {"intent": "create_transaction", "type": "expense", "amount": 8700}},
        {"raw": "ещё один клиент заплатил 12000 за ремонт ходовой", "expected": {"intent": "create_transaction", "type": "income", "amount": 12000}},
        {"raw": "проверь, нет ли подозрительных трат в этом месяце", "expected": {"intent": "anomaly_check"}},
        # Вопрос по категории
        {"raw": "сколько ушло на запчасти за последнюю неделю?", "expected": {"intent": "ask_question"}},
    ]
}

# ──────────────────────────────────────────────
# Scenario 3: ОЛЬГА — репетитор английского + мини-школа
# Проблемы: абонементы, предоплаты за месяц, возвраты за пропуски,
# расходы на рекламу Авито/Яндекс, аренда кабинета
# ──────────────────────────────────────────────

SCENARIO_OLGA = {
    "telegram_id": 99003,
    "username": "olga_english",
    "full_name": "Ольга Репетитор",
    "business_name": "English with Olga",
    "operations": [
        # Абонементы (предоплата)
        {"raw": "получила предоплату за месяц от ученика Саши 8000", "expected": {"intent": "create_transaction", "type": "income", "amount": 8000, "counterparty_name": "Саша"}},
        {"raw": "ученица Маша оплатила абонемент 8000", "expected": {"intent": "create_transaction", "type": "income", "amount": 8000}},
        {"raw": "ученик Дима перевёл 8000 за месяц занятий", "expected": {"intent": "create_transaction", "type": "income", "amount": 8000}},
        # Разовый урок
        {"raw": "новый ученик заплатил 1500 за пробный урок", "expected": {"intent": "create_transaction", "type": "income", "amount": 1500}},
        # Расходы на рекламу
        {"raw": "запустила рекламу на Авито 5000 и Яндекс.Директ 7000", "expected": {"intent": "create_transaction", "type": "expense", "amount": 5000}},
        {"raw": "расход реклама яндекс 7000", "expected": {"intent": "create_transaction", "type": "expense", "amount": 7000}},
        # Аренда
        {"raw": "аренда кабинета 12000 за месяц", "expected": {"intent": "create_transaction", "type": "expense", "amount": 12000}},
        # Учебные материалы
        {"raw": "купила учебники и распечатки 3500", "expected": {"intent": "create_transaction", "type": "expense", "amount": 3500}},
        # Возврат за пропуск
        {"raw": "вернула Маше 2000 за пропущенное занятие", "expected": {"intent": "create_transaction", "type": "expense", "amount": 2000}},
        # Долг ученика
        {"raw": "Дима должен ещё 4000 за дополнительные занятия, обещал в пятницу", "expected": {"intent": "create_debt", "amount": 4000, "counterparty_name": "Дима"}},
        # Вопрос про эффективность рекламы
        {"raw": "окупается ли реклама? сколько клиентов пришло и сколько потрачено?", "expected": {"intent": "ask_question"}},
        # Сравнение
        {"raw": "сравни этот месяц с предыдущим по доходам", "expected": {"intent": "compare_periods"}},
        # Аномалии
        {"raw": "есть что-то странное в расходах?", "expected": {"intent": "anomaly_check"}},
        # Комплексный запрос
        {"raw": "какая у меня чистая прибыль и сколько могу потратить на развитие?", "expected": {"intent": "ask_question"}},
    ]
}

ALL_SCENARIOS = [
    ("alena_cosmo", SCENARIO_ALENA),
    ("denis_auto", SCENARIO_DENIS),
    ("olga_english", SCENARIO_OLGA),
]


async def create_user_and_business(client: httpx.AsyncClient, scenario: dict) -> dict:
    """Create user and business, return ids."""
    # Create user
    r = await client.post(f"{API}/users", json={
        "telegram_id": scenario["telegram_id"],
        "username": scenario["username"],
        "full_name": scenario["full_name"],
    })
    if r.status_code not in (200, 201):
        # Try to fetch existing
        r2 = await client.get(f"{API}/users/by-telegram/{scenario['telegram_id']}")
        if r2.status_code == 200:
            user = r2.json()
        else:
            raise Exception(f"Failed to create user: {r.status_code} {r.text}")
    else:
        user = r.json()

    user_id = user["id"]

    # Check for existing business
    r = await client.get(f"{API}/businesses", params={"user_id": user_id})
    if r.status_code == 200:
        data = r.json()
        items = data if isinstance(data, list) else data.get("items", [])
        if items:
            return {"user_id": user_id, "business_id": items[0]["id"], "user": user, "business": items[0]}

    # Create business
    r = await client.post(f"{API}/businesses", params={"user_id": user_id}, json={
        "name": scenario["business_name"]
    })
    if r.status_code not in (200, 201):
        raise Exception(f"Failed to create business: {r.status_code} {r.text}")

    biz = r.json()
    return {"user_id": user_id, "business_id": biz["id"], "user": user, "business": biz}


async def run_operation(client: httpx.AsyncClient, op: dict, ids: dict, label: str, idx: int) -> dict:
    """Run a single operation: parse, then act on intent."""
    result = {
        "label": label,
        "idx": idx,
        "raw": op["raw"],
        "expected_intent": op["expected"]["intent"],
        "actual_intent": "unknown",
        "success": False,
        "error": None,
    }

    business_id = ids["business_id"]
    user_id = ids["user_id"]

    try:
        # 1. Parse message
        r = await client.post(f"{API}/ai/parse-message", json={"text": op["raw"]})
        if r.status_code != 200:
            result["error"] = f"Parse failed: {r.status_code}"
            return result

        parsed = r.json()
        intent = parsed.get("intent", "unknown")
        result["actual_intent"] = intent

        # 2. Act on intent
        if intent == "create_transaction":
            body = {
                "type": parsed.get("type", "expense"),
                "amount": str(parsed.get("amount", 0)),
                "counterparty_name": parsed.get("counterparty_name"),
                "transaction_date": parsed.get("date") or str(today),
                "comment": parsed.get("comment", ""),
                "source": "manual_text",
                "raw_text": op["raw"],
                "ai_confidence": float(parsed.get("confidence", 0.85)),
            }
            body = {k: v for k, v in body.items() if v is not None}
            r = await client.post(f"{API}/transactions", params={"business_id": business_id, "user_id": user_id}, json=body)
            if r.status_code in (200, 201):
                result["success"] = True
                tx = r.json()
                result["saved"] = f"{tx['type']} {tx['amount']}₽"
            else:
                result["error"] = f"Save failed: {r.status_code} {r.text}"

        elif intent == "create_debt":
            body = {
                "direction": parsed.get("direction", "client_owes_us"),
                "amount": str(parsed.get("amount", 0)),
                "counterparty_name": parsed.get("counterparty_name"),
                "due_date": parsed.get("due_date"),
                "comment": parsed.get("comment", ""),
            }
            body = {k: v for k, v in body.items() if v is not None}
            r = await client.post(f"{API}/debts", params={"business_id": business_id}, json=body)
            if r.status_code in (200, 201):
                result["success"] = True
                d = r.json()
                result["saved"] = f"debt {d.get('direction')} {d.get('amount')}₽"
            else:
                result["error"] = f"Debt save failed: {r.status_code} {r.text}"

        elif intent == "ask_question":
            question = parsed.get("question") or op["raw"]
            r = await client.post(f"{API}/ai/ask-question", json={
                "business_id": business_id,
                "question": question,
            })
            if r.status_code == 200:
                result["success"] = True
                data = r.json()
                answer = data.get("answer", "")
                result["saved"] = f"answer: {answer[:100]}..."
            else:
                result["error"] = f"QA failed: {r.status_code}"

        elif intent == "compare_periods":
            period = parsed.get("period_hint") or "month"
            r = await client.get(f"{API}/ai/compare", params={"business_id": business_id, "period": period})
            if r.status_code == 200:
                result["success"] = True
                data = r.json()
                result["saved"] = f"delta: income {data['delta']['income']['percent']}%, expense {data['delta']['expense']['percent']}%"
            else:
                result["error"] = f"Compare failed: {r.status_code}"

        elif intent == "anomaly_check":
            r = await client.get(f"{API}/ai/anomalies", params={"business_id": business_id})
            if r.status_code == 200:
                result["success"] = True
                data = r.json()
                result["saved"] = f"anomalies: {data['count']}"
            else:
                result["error"] = f"Anomaly check failed: {r.status_code}"

        elif intent == "ask_report":
            r = await client.get(f"{API}/reports/summary", params={"business_id": business_id, "period": "month"})
            if r.status_code == 200:
                result["success"] = True
                summary = r.json()
                result["saved"] = f"income {summary['income_total']}, expense {summary['expense_total']}, profit {summary['profit']}"
            else:
                result["error"] = f"Report failed: {r.status_code}"

        elif intent == "ask_debts":
            r = await client.get(f"{API}/debts", params={"business_id": business_id, "status": "open"})
            if r.status_code == 200:
                result["success"] = True
                debts = r.json()
                items = debts if isinstance(debts, list) else debts.get("items", [])
                result["saved"] = f"open debts: {len(items)}"
            else:
                result["error"] = f"Debts fetch failed: {r.status_code}"

        else:
            result["error"] = f"Unhandled intent: {intent}"

    except Exception as e:
        result["error"] = str(e)[:200]

    return result


async def run_scenario(name: str, scenario: dict) -> list[dict]:
    """Run a full user scenario and return results."""
    async with httpx.AsyncClient(timeout=30.0) as client:
        ids = await create_user_and_business(client, scenario)
        print(f"\n{'='*60}")
        print(f"🎭 СЦЕНАРИЙ: {name} — {scenario['business_name']}")
        print(f"   user={ids['user_id'][:8]}... business={ids['business_id'][:8]}...")
        print(f"{'='*60}")

        results = []
        for i, op in enumerate(scenario["operations"]):
            result = await run_operation(client, op, ids, name, i)
            status = "✅" if result["success"] else "❌"
            expected = result["expected_intent"]
            actual = result["actual_intent"]
            saved = result.get("saved", "")
            print(f"  {status} [{i:02d}] intent={actual} (expected={expected}) | {op['raw'][:60]}")
            if saved:
                print(f"       → {saved}")
            if result["error"]:
                print(f"       ⚠️  {result['error']}")
            results.append(result)

        # Final report for this scenario
        success_count = sum(1 for r in results if r["success"])
        intent_match = sum(1 for r in results if r["actual_intent"] == r["expected_intent"])
        print(f"\n  📊 Итог: {success_count}/{len(results)} успешно, {intent_match}/{len(results)} intent-matched")

        # Print full summary
        r = await client.get(f"{API}/reports/summary", params={"business_id": ids["business_id"], "period": "month"})
        if r.status_code == 200:
            s = r.json()
            print(f"  💰 Отчёт: доход {s['income_total']:,.0f}₽, расход {s['expense_total']:,.0f}₽, прибыль {s['profit']:,.0f}₽, долги {s['open_debts']:,.0f}₽")

        # Anomalies
        r = await client.get(f"{API}/ai/anomalies", params={"business_id": ids["business_id"]})
        if r.status_code == 200:
            a = r.json()
            if a["count"] > 0:
                print(f"  ⚠️  Аномалии ({a['count']}):")
                for an in a["anomalies"]:
                    print(f"      - {an['message']}")

        return results


async def main():
    print("🚀 Запуск 3 нестандартных сценариев...")
    print(f"   Дата: {today}")

    all_results = {}
    for name, scenario in ALL_SCENARIOS:
        results = await run_scenario(name, scenario)
        all_results[name] = results

    # Grand total
    print(f"\n{'='*60}")
    print("🏁 ФИНАЛЬНЫЙ ОТЧЁТ")
    print(f"{'='*60}")
    total_ops = 0
    total_success = 0
    total_intent_match = 0
    for name, results in all_results.items():
        success = sum(1 for r in results if r["success"])
        intent_match = sum(1 for r in results if r["actual_intent"] == r["expected_intent"])
        total_ops += len(results)
        total_success += success
        total_intent_match += intent_match
        fail_items = [r for r in results if not r["success"]]
        print(f"  {name}: {success}/{len(results)} успешно, {intent_match}/{len(results)} intent-matched")
        for f in fail_items:
            print(f"    ❌ [{f['idx']}] {f['raw'][:60]} → {f['error']}")

    print(f"\n  📊 ВСЕГО: {total_success}/{total_ops} успешно ({total_success/total_ops*100:.0f}%), "
          f"{total_intent_match}/{total_ops} intent-matched ({total_intent_match/total_ops*100:.0f}%)")

    # Exit code
    if total_success == total_ops:
        print("\n✅ Все сценарии пройдены успешно!")
        sys.exit(0)
    else:
        print(f"\n⚠️  {total_ops - total_success} ошибок требуют внимания")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
