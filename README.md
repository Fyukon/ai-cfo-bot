# AI CFO Bot

**Telegram-бот — AI-финансовый директор для малого бизнеса.**

Пишите доходы, расходы и долги обычным текстом. Бот распознает суммы, категории и контрагентов, считает прибыль и присылает понятные отчёты. Без Excel и сложных сервисов.

> ⚠️ **Дисклеймер:** Бот помогает вести управленческий учёт и анализировать операции. Он **не является** бухгалтером, налоговым консультантом, инвестиционным советником или банком. Финальные решения пользователь принимает самостоятельно. Сервис не даёт инвестиционных, налоговых или юридических рекомендаций.

---

## Возможности MVP

- 📝 Ввод операций обычным текстом: «расход 2500 реклама», «доход 15000 от клиента»
- 🤖 AI-парсинг: LLM распознаёт сумму, дату, категорию, контрагента
- ✅ Подтверждение операций кнопками перед сохранением
- 📊 Отчёты за день/неделю/месяц: доходы, расходы, прибыль, топ категорий
- 💰 Учёт долгов: клиент должен / мы должны
- 📤 Экспорт в Excel (XLSX)
- 📎 Импорт CSV/XLSX выписок
- 📋 Список последних операций
- ✏️ Редактирование категорий
- 🗑 Команда `/delete_my_data` (152-ФЗ)
- 📈 AI-комментарий к еженедельному отчёту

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
│   ├── main.py             # Точка входа: Bot + Dispatcher
│   ├── handlers/           # Обработчики команд и сообщений
│   │   ├── start.py        # /start, /help, /delete_my_data
│   │   ├── transactions.py # /add, создание операций
│   │   ├── message_handler.py  # Обработка свободного текста
│   │   ├── reports.py      # /day, /week, /month, /report, /ai
│   │   ├── debts.py        # /debts
│   │   ├── files.py        # /upload (CSV/XLSX)
│   │   ├── export.py       # /export (XLSX)
│   │   ├── categories.py   # /categories
│   │   └── settings.py     # /settings
│   ├── keyboards/inline.py # Inline-клавиатуры
│   ├── middlewares/db.py   # Middleware для API-клиента
│   └── states/             # FSM состояния
├── api/                    # FastAPI backend
│   ├── main.py             # Приложение + CORS + lifespan
│   ├── deps.py             # Dependency injection
│   ├── routes/             # Роутеры
│   │   ├── ai.py           # LLM: парсинг + генерация
│   │   ├── businesses.py   # CRUD бизнесов
│   │   ├── transactions.py # CRUD операций
│   │   ├── reports.py      # Отчёты (SQL)
│   │   ├── debts.py        # CRUD долгов
│   │   ├── files.py        # Загрузка файлов
│   │   └── export.py       # Экспорт XLSX
│   └── schemas/            # Pydantic v2 модели
├── core/                   # Ядро бизнес-логики
│   ├── config.py           # Настройки из .env
│   ├── database.py         # Async SQLAlchemy engine
│   ├── models.py           # ORM-модели (10 таблиц)
│   ├── llm.py              # LLM-клиент + промпты
│   ├── parser.py           # CSV/XLSX парсер
│   └── reports.py          # SQL-расчёты + XLSX-генерация
├── migrations/             # Alembic миграции
├── tests/                  # pytest + pytest-asyncio
│   ├── conftest.py         # Фикстуры (in-memory SQLite)
│   ├── test_parser.py      # Тесты парсера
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
| `/report` | Отчёт с выбором периода |
| `/day` | Отчёт за сегодня |
| `/week` | Отчёт за неделю |
| `/month` | Отчёт за месяц |
| `/debts` | Список долгов |
| `/upload` | Загрузить CSV/XLSX |
| `/export` | Экспорт в Excel |
| `/categories` | Список категорий |
| `/settings` | Настройки бизнеса |
| `/delete_my_data` | Удалить все данные |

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
pip install pytest pytest-asyncio aiosqlite

# Запуск тестов
pytest tests/ -v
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

---

## Архитектурные принципы

1. **LLM не считает деньги.** Все финансовые расчёты — SQL и Python. LLM только парсит текст и генерирует комментарии.
2. **Подтверждение операций.** Ни одна операция не сохраняется без подтверждения пользователем (кнопки).
3. **Приватность.** Минимум хранимых данных, хеширование входных текстов, команда удаления данных.
4. **Безопасность.** Все секреты в `.env`, валидация через Pydantic, ограничение размера файлов.
5. **Не инвестиционный советник.** Никаких инвестиционных, налоговых или юридических рекомендаций.

---

## Roadmap

### ✅ MVP (сделано)
- Docker Compose, PostgreSQL, Alembic
- Telegram-бот с 10 обработчиками
- FastAPI с 7 роутерами
- LLM-парсинг операций
- Отчёты день/неделя/месяц
- Учёт долгов
- Экспорт XLSX
- Импорт CSV/XLSX
- AI-комментарий к отчётам

### 🔜 После первых клиентов
- OCR чеков и скриншотов
- Роли сотрудников
- Web dashboard
- Интеграция с Google Sheets
- План-факт по бюджету
- Прогноз кассового разрыва
- Платёжная подписка

---

## Лицензия

Проприетарное ПО. Все права защищены.
