# AI CFO Bot

**Telegram-бот — AI-финансовый директор для малого бизнеса.**

Пишите доходы, расходы и долги обычным текстом. Бот распознает суммы, категории и контрагентов, считает прибыль и присылает понятные отчёты. Без Excel и сложных сервисов.

> ⚠️ **Дисклеймер:** Бот помогает вести управленческий учёт и анализировать операции. Он **не является** бухгалтером, налоговым консультантом, инвестиционным советником или банком. Финальные решения пользователь принимает самостоятельно. Сервис не даёт инвестиционных, налоговых или юридических рекомендаций.

---

## Возможности

- 📝 Ввод операций обычным текстом: «расход 2500 реклама», «доход 15000 от клиента»
- 🤖 AI-парсинг: LLM распознаёт сумму, дату, категорию, контрагента
- ✅ Подтверждение операций кнопками перед сохранением
- 📊 Отчёты за день/неделю/месяц: доходы, расходы, прибыль, топ категорий
- 💰 Учёт долгов: создание, оплата, отмена, **редактирование** (сумма, дата, комментарий)
- 📤 Экспорт в Excel (XLSX) с периодом day/week/month/all
- 📎 Импорт CSV/XLSX выписок с предпросмотром всех операций
- 📋 **Список операций с пагинацией** (`/transactions`)
- 🔍 **Поиск и фильтрация** транзакций (по комментарию, контрагенту, дате, типу)
- ✏️ Редактирование категорий и удаление последней операции
- 🛑 **Отмена действий** (`/cancel`) — выход из любого FSM-состояния
- 🗑 Команда `/delete_my_data` (152-ФЗ)
- 📈 AI-комментарий к месячному отчёту
- 🔐 Вход по токенам доступа (админ создаёт, пользователь активирует)
- ⚡ Graceful shutdown (SIGTERM/SIGINT)

---

## Технологический стек

| Компонент | Технология |
|----------|-----------|
| Telegram Bot | aiogram 3.x |
| API | FastAPI |
| ORM | SQLAlchemy 2.0 (async) |
| База данных | PostgreSQL 16 |
| Миграции | Alembic |
| LLM | OpenRouter / DeepSeek |
| Экспорт | openpyxl |
| Парсинг выписок | pandas |
| Валидация | Pydantic v2 |
| Контейнеризация | Docker + Docker Compose |
| Логирование | Loguru |

---

## Структура проекта

```
ai-cfo-bot/
├── bot/                    # Telegram-бот (aiogram 3)
│   ├── main.py             # Точка входа: Bot + Dispatcher + graceful shutdown
│   ├── utils.py            # Общие утилиты: fmt_amount, md_escape, get_client
│   ├── handlers/           # Обработчики команд и сообщений
│   │   ├── start.py        # /start, /help, /delete_my_data
│   │   ├── cancel.py       # /cancel — выход из FSM-состояний
│   │   ├── transactions.py # /add, /ai, /transactions (список с пагинацией)
│   │   ├── message_handler.py  # Обработка свободного текста
│   │   ├── reports.py      # /day, /week, /month, /report
│   │   ├── debts.py        # /debts, оплата, отмена, редактирование
│   │   ├── files.py        # /upload (CSV/XLSX)
│   │   ├── export.py       # /export (XLSX)
│   │   ├── categories.py   # /categories
│   │   └── settings.py     # /settings
│   ├── keyboards/inline.py # Inline-клавиатуры (+ пагинация, редактирование долгов)
│   ├── keyboards/reply.py  # Reply-клавиатура
│   ├── middlewares/db.py   # Middleware с singleton httpx-клиентом
│   └── states/             # FSM состояния (+ DebtEditFlow)
├── api/                    # FastAPI backend
│   ├── main.py             # Приложение + CORS (настраиваемые origins)
│   ├── deps.py             # Dependency injection
│   ├── routes/             # Роутеры
│   │   ├── ai.py           # LLM: парсинг + генерация
│   │   ├── businesses.py   # CRUD бизнесов
│   │   ├── transactions.py # CRUD операций + search/filter
│   │   ├── reports.py      # Отчёты (SQL)
│   │   ├── debts.py        # CRUD долгов (с проверкой business_id)
│   │   ├── files.py        # Загрузка файлов
│   │   ├── tokens.py       # Токены доступа (race-condition защита)
│   │   └── export.py       # Экспорт XLSX (period + date range)
│   └── schemas/            # Pydantic v2 модели
├── core/                   # Ядро бизнес-логики
│   ├── config.py           # Настройки из .env (+ cors_origins)
│   ├── database.py         # Async SQLAlchemy engine
│   ├── models.py           # ORM-модели (12 таблиц, индексы, unique constraints)
│   ├── llm.py              # LLM-клиент + промпты
│   ├── parser.py           # CSV/XLSX парсер
│   └── reports.py          # SQL-расчёты + XLSX-генерация
├── migrations/             # Alembic миграции (3 версии)
│   └── versions/
│       ├── 0001_initial.py
│       ├── 0002_add_tokens.py
│       └── 0003_indexes_and_constraints.py  # Индексы и unique constraint
├── tests/                  # pytest + pytest-asyncio (5 test files)
│   ├── conftest.py         # Фикстуры (in-memory SQLite + API overrides)
│   ├── test_utils.py       # Тесты утилит (fmt_amount, md_escape, fmt_delta)
│   ├── test_core.py        # Тесты моделей (индексы, constraints, search)
│   ├── test_api.py         # Интеграционные тесты API (16 тестов)
│   ├── test_handlers.py    # Тесты логики обработчиков
│   ├── test_parser.py      # Тесты парсера выписок
│   └── test_reports.py     # Тесты отчётов
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
├── .env.example
└── README.md
```

---

## Быстрый старт

### 1. Клонирование

```bash
git clone <repo-url> ai-cfo-bot
cd ai-cfo-bot
```

### 2. Настройка окружения

```bash
cp .env.example .env
# Отредактируйте .env:
#   BOT_TOKEN=<токен от @BotFather>
#   OPENROUTER_API_KEY=<ключ OpenRouter>
#   или DEEPSEEK_API_KEY=<ключ DeepSeek>
#   POSTGRES_PASSWORD=<надёжный пароль>
#   ADMIN_IDS=<ваш Telegram ID>
```

### 3. Запуск через Docker Compose

```bash
docker compose up -d --build
```

Это запустит 3 контейнера:
- `aicfo-db` — PostgreSQL 16
- `aicfo-api` — FastAPI (порт 8000)
- `aicfo-bot` — Telegram-бот (long-polling)

### 4. Применение миграций

```bash
docker compose exec api alembic upgrade head
```

### 5. Проверка

```bash
# Проверить API
curl http://localhost:8000/api/health

# Посмотреть логи бота
docker compose logs -f bot
```

---

## Команды бота

| Команда | Описание |
|---------|----------|
| `/start` | Регистрация и создание бизнеса |
| `/help` | Справка |
| `/add` | Добавить операцию текстом |
| `/cancel` | Отменить текущее действие |
| `/report` | Сводный отчёт (месяц) |
| `/day` | Отчёт за сегодня |
| `/week` | Отчёт за неделю |
| `/month` | Отчёт за месяц |
| `/transactions` | Список операций с пагинацией |
| `/debts` | Список долгов (с кнопками действий) |
| `/upload` | Загрузить CSV/XLSX |
| `/export` | Экспорт в Excel |
| `/categories` | Список категорий |
| `/settings` | Настройки бизнеса |
| `/ai` | AI-анализ за месяц |
| `/delete_my_data` | Удалить все данные |

**Кнопки на клавиатуре:**
- 📊 Отчёт за день / 📅 Отчёт за месяц
- ➕ Добавить операцию / 🔔 Долги
- 📂 Категории / 📤 Экспорт

**Текстовый ввод (без команд):**

```
расход 2500 реклама авито
доход 15000 от ИП Иванов за проект
клиент Петя должен 12000 до пятницы
сколько заработал за неделю?
сколько ушло на рекламу в апреле?
```

---

## Тестирование

```bash
# Установка зависимостей
pip install -r requirements.txt
pip install pytest pytest-asyncio aiosqlite httpx

# Запуск тестов
pytest tests/ -v

# Конкретный файл
pytest tests/test_utils.py -v
pytest tests/test_api.py -v
pytest tests/test_core.py -v
pytest tests/test_handlers.py -v

# С coverage
pip install pytest-cov
pytest tests/ --cov=bot --cov=core --cov=api --cov-report=term-missing
```

---

## Переменные окружения

| Переменная | Описание | По умолчанию |
|-----------|----------|-------------|
| `BOT_TOKEN` | Токен Telegram-бота | *обязательно* |
| `OPENROUTER_API_KEY` | API-ключ OpenRouter | — |
| `DEEPSEEK_API_KEY` | API-ключ DeepSeek (прямой) | — |
| `LLM_MODEL` | Модель для LLM | `deepseek/deepseek-chat` |
| `POSTGRES_USER` | Пользователь БД | `aicfo` |
| `POSTGRES_PASSWORD` | Пароль БД | *обязательно* |
| `POSTGRES_DB` | Имя БД | `aicfo` |
| `POSTGRES_HOST` | Хост БД | `db` |
| `ADMIN_IDS` | Telegram ID админов (через запятую) | — |
| `MAX_FILE_SIZE_MB` | Макс. размер файла | `10` |
| `AI_RATE_LIMIT_PER_MINUTE` | Лимит AI-запросов/мин | `10` |
| `CORS_ORIGINS` | Разрешённые CORS origins (JSON-массив) | `["*"]` |
| `API_BASE_URL` | URL API для бота | `http://127.0.0.1:8000/api` |
| `HTTPS_PROXY` | Прокси для Telegram | — |

---

## Архитектурные принципы

1. **LLM не считает деньги.** Все финансовые расчёты — SQL и Python. LLM только парсит текст и генерирует комментарии.
2. **Подтверждение операций.** Операции с AI-уверенностью <75% требуют подтверждения кнопками.
3. **Приватность.** Минимум хранимых данных, хеширование входных текстов, команда удаления данных.
4. **Безопасность.** Все секреты в `.env`, Pydantic-валидация, проверка владельца при модификации долгов, ограничение файлов, CORS-настройки.
5. **Не инвестиционный советник.** Никаких инвестиционных, налоговых или юридических рекомендаций.

---

## Выполненные улучшения (v1.1)

### Критические исправления
- Исправлен неработающий callback `delete_confirm` → `delete_data_confirm`
- Исправлен `business_id: "placeholder"` при загрузке файлов
- Добавлены обработчики для кнопок редактирования и удаления транзакций
- Удалён дублирующийся обработчик `/ai` (мёртвый код)
- Исправлен краш `/settings` при `created_at: None`

### Безопасность
- Проверка `business_id` при оплате/отмене/редактировании долгов
- `StateFilter(None)` на всех callback-обработчиках
- Маскировка прокси-пароля в логах
- Настраиваемые `CORS_ORIGINS` (вместо `["*"]` хардкодом)
- Защита от race condition при активации токенов

### Новый функционал
- Команда `/cancel` — выход из любого FSM-состояния
- Команда `/transactions` — список операций с пагинацией
- Редактирование долгов (сумма, дата, комментарий) через кнопки
- Поиск и фильтрация транзакций в API (`search`, `type`, `date_from`, `date_to`)
- Экспорт с поддержкой `period` и date-range параметров

### Производительность
- Singleton `httpx.AsyncClient` (один connection pool)
- Составные индексы: `ix_transactions_biz_date`, `ix_transactions_biz_type_date`, `ix_transactions_status`, `ix_debts_biz_status`
- Индексы на `categories.business_id`, `counterparties.business_id`, `business_members`, `reports`, `ai_processing_logs`
- `UniqueConstraint` на `categories(business_id, name)` и `business_members(business_id, user_id)`

### Качество кода
- Вынесена общая функция `fmt_amount` в `bot/utils.py`
- Добавлена `md_escape()` для экранирования Markdown
- `get_client()` с проверкой на None вместо `get_api_client()`
- Graceful shutdown по SIGTERM/SIGINT с закрытием сессий
- Удалён мёртвый код (неиспользуемые клавиатуры, дублирующиеся функции)
- Исправлены итоги предпросмотра импорта (все строки вместо первых 10)

### Тестирование
- Добавлено 3 новых тестовых файла: `test_utils.py`, `test_core.py`, `test_api.py`, `test_handlers.py`
- 16+ API-тестов (validation, auth, CRUD)
- Тесты моделей (индексы, constraints, search)
- Unit-тесты утилит (форматирование, экранирование)
- Обновлены фикстуры с override для FastAPI-зависимостей

---

## Roadmap

### ✅ Сделано (v1.1)
- Все критические баги исправлены
- Проблемы безопасности устранены
- Индексы и constraints БД
- `/cancel`, `/transactions`, редактирование долгов
- Поиск/фильтрация транзакций
- Graceful shutdown
- Singleton HTTP client
- 5 тестовых файлов, 50+ тестов

### 🔜 Планируется
- OCR чеков и скриншотов
- Роли сотрудников (owner/employee ACL)
- Web dashboard
- Интеграция с Google Sheets
- План-факт по бюджету
- Прогноз кассового разрыва
- Webhook-режим для бота
- Напоминания о просроченных долгах
- Мультивалютность
- Бэкап базы данных
- Rate limiting на API и LLM-запросы
- Платёжная подписка

---

## Лицензия

Проприетарное ПО. Все права защищены.
