"""LLM client via OpenRouter / DeepSeek — parsing, classification, summaries."""

import hashlib
import json
import re
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

import httpx
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import settings

# ──────────────────────────────────────────────
# Prompts
# ──────────────────────────────────────────────

SYSTEM_PROMPT_PARSE = """Ты парсер финансовых сообщений малого бизнеса.
Верни ТОЛЬКО валидный JSON по схеме ниже. Не давай советов.
Не считай отчёты. Не добавляй текст вне JSON.
Если данных не хватает, выставь intent = "unknown" или needs_confirmation = true.
Не давай инвестиционных рекомендаций.

Схема ответа:
{
  "intent": "create_transaction" | "create_debt" | "ask_report" | "ask_debts" | "ask_question" | "edit_last_transaction" | "compare_periods" | "anomaly_check" | "unknown",
  "type": "income" | "expense" | null,
  "amount": число или null,
  "currency": "RUB",
  "category_hint": "строка-подсказка категории или null",
  "counterparty_name": "имя контрагента или null",
  "date": "YYYY-MM-DD или null",
  "comment": "комментарий или null",
  "confidence": число от 0 до 1,
  "needs_confirmation": true/false,
  "direction": "client_owes_us" | "we_owe_client" | null,
  "due_date": "YYYY-MM-DD или null",
  "question": "текст вопроса или null",
  "category_filter": "категория для фильтрации или null",
  "period_hint": "day" | "week" | "month" | null
}

Правила:
- amount обязателен для create_transaction и create_debt.
- type обязателен для create_transaction.
- date по умолчанию сегодня (2026-05-11).
- currency по умолчанию RUB.
- confidence ниже 0.75 — обязательно needs_confirmation = true.
- Если непонятно доход или расход — needs_confirmation = true.
- Если сумма не найдена — intent = "unknown".
- Если категория неясна — category_hint = "uncategorized".
- Для долгов: direction обязателен, due_date парсить из текста.
- Фразы "вчера", "сегодня", "на прошлой неделе" преобразовывать в YYYY-MM-DD.
- "клиент должен", "должен оплатить" → intent = "create_debt", direction = "client_owes_us".
- "я должен", "нужно оплатить", "задолжал" → intent = "create_debt", direction = "we_owe_client".
- "сколько заработал", "прибыль", "отчёт", "покажи доходы" → intent = "ask_report".
- "долги", "кто должен" → intent = "ask_debts".
- "исправь", "нет, это", "поменяй категорию" → intent = "edit_last_transaction".
- Вопросы "сколько я потратил на...", "какой клиент принёс...", "почему расходы...", "что с рекламой..." → intent = "ask_question", заполни поле question текстом вопроса, а category_filter названием категории если она упомянута.
- "сравни март и апрель", "что изменилось за месяц", "динамика" → intent = "compare_periods".
- "аномалии", "что не так", "странные расходы", "резко выросло" → intent = "anomaly_check"."""

SYSTEM_PROMPT_REPORT = """Ты финансовый ассистент малого бизнеса.
Твоя задача — написать короткий (3-5 предложений) операционный комментарий к финансовому отчёту.
НЕ давай инвестиционных рекомендаций. НЕ давай налоговых советов. НЕ давай юридических консультаций.
Только операционные наблюдения: что выросло, что снизилось, на что обратить внимание.

Пиши на русском языке, деловым тоном, без воды.
Не используй слова "инвестиции", "акции", "облигации", "криптовалюта".
Используй знак ₽ для рублей.
Формат: просто текст, без JSON."""

SYSTEM_PROMPT_QA = """Ты финансовый ассистент малого бизнеса. Твоя задача — ответить на вопрос владельца бизнеса, используя предоставленные финансовые данные.

Правила:
- Используй ТОЛЬКО данные, которые тебе предоставлены в контексте.
- НЕ выдумывай цифры. Если данных недостаточно — скажи об этом.
- НЕ давай инвестиционных рекомендаций. НЕ давай налоговых советов. НЕ давай юридических консультаций.
- Пиши на русском языке, деловым тоном, коротко (2-5 предложений).
- Используй знак ₽ для рублей.
- Не используй слова "инвестиции", "акции", "облигации", "криптовалюта".

Формат ответа: просто текст, без JSON."""

# ──────────────────────────────────────────────
# LLM Client
# ──────────────────────────────────────────────


class LLMClient:
    """Client for LLM operations via OpenRouter or DeepSeek direct."""

    def __init__(self):
        self.openrouter_key = settings.openrouter_api_key
        self.deepseek_key = settings.deepseek_api_key
        self.model = settings.llm_model

    def _get_headers(self) -> dict[str, str]:
        """Get auth headers — try DeepSeek direct first, fallback to OpenRouter."""
        if self.deepseek_key:
            return {
                "Authorization": f"Bearer {self.deepseek_key}",
                "Content-Type": "application/json",
            }
        if self.openrouter_key:
            return {
                "Authorization": f"Bearer {self.openrouter_key}",
                "Content-Type": "application/json",
                "HTTP-Referer": "https://ai-cfo-bot.local",
                "X-Title": "AI CFO Bot",
            }
        raise ValueError("No LLM API key configured")

    def _get_model(self) -> str:
        """Get model name — strip OpenRouter prefix for DeepSeek direct."""
        if self.deepseek_key and self.model.startswith("deepseek/"):
            return self.model[len("deepseek/"):]
        return self.model

    def _get_base_url(self) -> str:
        if self.deepseek_key:
            return "https://api.deepseek.com/v1/chat/completions"
        return "https://openrouter.ai/api/v1/chat/completions"

    async def _call(
        self,
        system_prompt: str,
        user_message: str,
        temperature: float = 0.1,
        max_tokens: int = 800,
    ) -> str:
        """Make a single LLM API call."""
        headers = self._get_headers()
        base_url = self._get_base_url()

        payload = {
            "model": self._get_model(),
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(base_url, headers=headers, json=payload)
            response.raise_for_status()
            data = response.json()
            return data["choices"][0]["message"]["content"].strip()

    async def parse_message(self, text: str) -> dict[str, Any]:
        """Parse a free-text financial message into structured JSON."""
        try:
            raw = await self._call(SYSTEM_PROMPT_PARSE, text, temperature=0.0)
            # Try to extract JSON from the response
            parsed = self._extract_json(raw)
            return parsed
        except Exception as e:
            logger.error(f"LLM parse error: {e}")
            return {
                "intent": "unknown",
                "confidence": 0.0,
                "needs_confirmation": True,
            }

    async def generate_report_commentary(self, data: dict[str, Any]) -> str:
        """Generate a human-readable commentary on financial data."""
        text = json.dumps(data, ensure_ascii=False, default=str)
        try:
            return await self._call(
                SYSTEM_PROMPT_REPORT, text, temperature=0.5, max_tokens=500
            )
        except Exception as e:
            logger.error(f"LLM report error: {e}")
            return ""

    async def classify_transaction(
        self, description: str, amount: Decimal
    ) -> dict[str, Any]:
        """Classify a single transaction from a file import."""
        prompt = f"Определи категорию для операции:\nОписание: {description}\nСумма: {amount}"
        try:
            raw = await self._call(SYSTEM_PROMPT_PARSE, prompt, temperature=0.0)
            return self._extract_json(raw)
        except Exception as e:
            logger.error(f"LLM classify error: {e}")
            return {"type": "expense", "category_hint": "uncategorized", "confidence": 0.3}

    async def ask_question(self, question: str, context: dict[str, Any]) -> str:
        """Answer a free-form financial question using data context."""
        ctx_text = json.dumps(context, ensure_ascii=False, default=str)
        prompt = f"Данные бизнеса:\n{ctx_text}\n\nВопрос: {question}"
        try:
            return await self._call(
                SYSTEM_PROMPT_QA, prompt, temperature=0.3, max_tokens=600
            )
        except Exception as e:
            logger.error(f"LLM QA error: {e}")
            return "Не удалось проанализировать данные. Попробуйте позже."

    async def suggest_category(
        self, description: str, amount: Decimal, existing_categories: list[str]
    ) -> dict[str, Any]:
        """Suggest a category for a transaction based on existing ones."""
        cats = ", ".join(existing_categories) if existing_categories else "нет категорий"
        prompt = (
            f"Выбери лучшую категорию из существующих (или предложи новую) для операции:\n"
            f"Описание: {description}\nСумма: {amount}\n"
            f"Существующие категории: {cats}\n\n"
            f"Верни JSON: {{\"category\": \"название\", \"is_new\": true/false, \"confidence\": 0.0-1.0}}"
        )
        try:
            raw = await self._call(SYSTEM_PROMPT_PARSE, prompt, temperature=0.0, max_tokens=200)
            return self._extract_json(raw)
        except Exception as e:
            logger.error(f"LLM suggest_category error: {e}")
            return {"category": "uncategorized", "is_new": False, "confidence": 0.3}

    @staticmethod
    def _extract_json(text: str) -> dict[str, Any]:
        """Extract JSON object from LLM response, handling markdown fences."""
        # Remove markdown code fences
        text = re.sub(r"```(?:json)?\s*", "", text)
        text = re.sub(r"```", "", text)
        text = text.strip()

        # Find JSON object
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            return json.loads(match.group())
        return {"intent": "unknown", "confidence": 0.0}

    @staticmethod
    def input_hash(text: str) -> str:
        """SHA-256 hash of input for logging without storing raw text."""
        return hashlib.sha256(text.encode()).hexdigest()[:16]

    async def log_processing(
        self,
        db: AsyncSession,
        task_type: str,
        input_text: str,
        success: bool,
        business_id: UUID | None = None,
        user_id: UUID | None = None,
        error_message: str | None = None,
    ) -> None:
        """Log AI processing without storing raw data."""
        from core.models import AIProcessingLog as AILog

        log_entry = AILog(
            business_id=business_id,
            user_id=user_id,
            task_type=task_type,
            input_hash=self.input_hash(input_text),
            model_name=self.model,
            success=success,
            error_message=error_message,
        )
        db.add(log_entry)
        await db.flush()


# Singleton
llm_client = LLMClient()
