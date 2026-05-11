"""/start, /help, /delete_my_data handlers and business setup FSM with token gate."""

import httpx
from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from loguru import logger

from bot.middlewares.db import get_api_client
from bot.keyboards.inline import delete_data_confirm_kb
from bot.keyboards.reply import main_keyboard
from bot.states.transaction import BusinessSetup

router = Router(name="start")

DISCLAIMER = (
    "⚠️ Бот помогает вести управленческий учет и анализировать операции. "
    "Он не является бухгалтером, налоговым консультантом, инвестиционным "
    "советником или банком. Финальные решения пользователь принимает самостоятельно."
)

TOKEN_REQUEST_TEXT = (
    "🔐 *Доступ к боту — по токену.*\n\n"
    "Введите токен доступа, полученный от администратора.\n"
    "Формат: `aicfo-XXXXXXXX`\n\n"
    "Если у вас нет токена — обратитесь к @alseky."
)

WELCOME_TEXT = (
    "👋 Добро пожаловать в AI CFO Bot!\n\n"
    "Я помогаю вести учёт финансов: доходы, расходы, долги и отчёты.\n\n"
    "📌 *Основные команды:*\n"
    "/add — добавить операцию\n"
    "/day — отчёт за день\n"
    "/week — отчёт за неделю\n"
    "/month — отчёт за месяц\n"
    "/debts — список долгов\n"
    "/categories — категории\n"
    "/export — экспорт в Excel\n"
    "/upload — загрузить выписку\n"
    "/ai — AI-анализ финансов\n"
    "/settings — настройки бизнеса\n"
    "/help — справка\n\n"
    f"{DISCLAIMER}"
)

HELP_TEXT = (
    "📖 *Справка AI CFO Bot*\n\n"
    "💬 *Отправьте любое текстовое сообщение* с операцией, и бот сам распознает "
    "доход, расход или долг.\n\n"
    "📌 *Команды:*\n"
    "/add — добавить операцию вручную\n"
    "/day — отчёт за сегодня\n"
    "/week — отчёт за неделю\n"
    "/month — отчёт за месяц\n"
    "/report — сводный отчёт (месяц)\n"
    "/debts — список открытых долгов\n"
    "/categories — управление категориями\n"
    "/export — экспорт транзакций в Excel\n"
    "/upload — загрузить CSV/XLSX выписку\n"
    "/ai — AI-комментарий по финансам\n"
    "/settings — информация о бизнесе\n"
    "/delete_my_data — удалить все мои данные\n"
    "/help — эта справка\n\n"
    "✍️ *Примеры сообщений:*\n"
    "• «доход 15000 консультация ООО Ромашка»\n"
    "• «расход 2500 реклама»\n"
    "• «ИП Иванов должен 30000 за услуги»\n"
    "• «какой отчёт за месяц?»\n\n"
    f"{DISCLAIMER}"
)


async def _get_or_create_user(client: httpx.AsyncClient, telegram_id: int, username: str | None, full_name: str | None) -> dict:
    """Find user by telegram_id or create a new one. Returns user dict."""
    resp = await client.get(f"/users/by-telegram/{telegram_id}")
    if resp.status_code == 200:
        return resp.json()

    create_resp = await client.post("/users", json={
        "telegram_id": telegram_id,
        "username": username,
        "full_name": full_name,
    })
    if create_resp.status_code in (200, 201):
        return create_resp.json()

    logger.error(f"Failed to create user: {create_resp.status_code} {create_resp.text}")
    raise RuntimeError("Не удалось создать пользователя. Попробуйте позже.")


async def _get_business(client: httpx.AsyncClient, user_id: str) -> dict | None:
    """Get the first business for a user, or None."""
    resp = await client.get("/businesses", params={"user_id": user_id})
    if resp.status_code != 200:
        return None
    data = resp.json()
    if isinstance(data, list):
        return data[0] if data else None
    items = data.get("items", [])
    return items[0] if items else None


async def _validate_token(client: httpx.AsyncClient, code: str, telegram_id: int) -> tuple[bool, str]:
    """Validate a token. Returns (is_valid, message)."""
    try:
        resp = await client.post("/auth/validate-token", json={
            "code": code.strip(),
            "telegram_id": telegram_id,
        })
        if resp.status_code == 200:
            data = resp.json()
            return data.get("valid", False), data.get("message", "Ошибка проверки.")
        return False, "Ошибка сервера. Попробуйте позже."
    except Exception as e:
        logger.error(f"Token validation error: {e}")
        return False, "Ошибка соединения. Попробуйте позже."


# ── /start ─────────────────────────────────────


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext, **_kw) -> None:
    """Handle /start — register user, check token, find/create business."""
    client = get_api_client()
    telegram_id: int = message.from_user.id
    username: str | None = message.from_user.username
    full_name: str | None = message.from_user.full_name

    await state.clear()

    try:
        user = await _get_or_create_user(client, telegram_id, username, full_name)
        user_id = user["id"]
        await state.update_data(user_id=user_id)

        business = await _get_business(client, user_id)

        if business is not None:
            # Return user: skip token, go straight to business
            await state.update_data(business_id=business["id"])
            await message.answer(WELCOME_TEXT, parse_mode="Markdown", reply_markup=main_keyboard())
            return

        # New user: request token
        await state.update_data(business_id=None)
        await state.set_state(BusinessSetup.waiting_for_token)
        await message.answer(TOKEN_REQUEST_TEXT, parse_mode="Markdown")

    except Exception as e:
        logger.error(f"Error in /start: {e}")
        await message.answer("❌ Произошла ошибка при запуске. Попробуйте позже.")


# ── Token input ─────────────────────────────────


@router.message(BusinessSetup.waiting_for_token, F.text)
async def process_token(message: Message, state: FSMContext, **_kw) -> None:
    """Receive and validate access token."""
    client = get_api_client()
    token_code = message.text.strip()
    telegram_id: int = message.from_user.id

    if not token_code or len(token_code) < 6:
        await message.answer("❌ Введите корректный токен (формат: `aicfo-XXXXXXXX`).", parse_mode="Markdown")
        return

    valid, msg = await _validate_token(client, token_code, telegram_id)

    if not valid:
        await message.answer(f"{msg}\n\nПопробуйте другой токен или напишите /start заново.")
        return

    # Token valid → proceed to business creation
    await message.answer(f"{msg}\n\n🏢 *Как называется ваш бизнес?*", parse_mode="Markdown")
    await state.set_state(BusinessSetup.waiting_for_business_name)


# ── Business name input ─────────────────────────


@router.message(BusinessSetup.waiting_for_business_name, F.text)
async def process_business_name(message: Message, state: FSMContext, **_kw) -> None:
    """Receive business name and create it via API."""
    client = get_api_client()
    fsm_data = await state.get_data()
    user_id: str | None = fsm_data.get("user_id")
    business_name = message.text.strip()

    if not business_name or len(business_name) > 255:
        await message.answer("Название бизнеса должно быть от 1 до 255 символов. Попробуйте ещё раз:")
        return

    try:
        resp = await client.post(
            "/businesses",
            params={"user_id": user_id},
            json={"name": business_name},
        )
        if resp.status_code in (200, 201):
            biz = resp.json()
            await state.update_data(business_id=biz["id"])
            await state.clear()
            await message.answer(
                f"✅ Бизнес *«{business_name}»* создан!\n\n"
                "Теперь вы можете добавлять операции. "
                "Просто напишите, например: «расход 2500 реклама»",
                parse_mode="Markdown",
                reply_markup=main_keyboard(),
            )
        else:
            logger.error(f"Failed to create business: {resp.status_code} {resp.text}")
            await message.answer("❌ Не удалось создать бизнес. Попробуйте позже.")
    except Exception as e:
        logger.error(f"Error creating business: {e}")
        await message.answer("❌ Произошла ошибка. Попробуйте позже.")


# ── /help ──────────────────────────────────────


@router.message(Command("help"))
async def cmd_help(message: Message, **_kw) -> None:
    """Handle /help — show command list."""
    await message.answer(HELP_TEXT, parse_mode="Markdown")


# ── /delete_my_data ────────────────────────────


@router.message(Command("delete_my_data"))
async def cmd_delete_my_data(message: Message, state: FSMContext, **_kw) -> None:
    """Handle /delete_my_data — confirm deletion with inline button."""
    fsm_data = await state.get_data()
    user_id: str | None = fsm_data.get("user_id")
    if not user_id:
        await message.answer("❌ Пользователь не найден. Попробуйте /start.")
        return

    await message.answer(
        "⚠️ *Внимание!* Это действие удалит *все* ваши данные: "
        "транзакции, долги, бизнес и настройки. Отменить будет невозможно.\n\n"
        "Вы уверены?",
        parse_mode="Markdown",
        reply_markup=delete_data_confirm_kb(),
    )


@router.callback_query(F.data == "delete_data_confirm")
async def on_delete_data_confirm(callback: CallbackQuery, state: FSMContext, **_kw) -> None:
    """Execute cascading data deletion."""
    client = get_api_client()
    fsm_data = await state.get_data()
    user_id: str | None = fsm_data.get("user_id")

    if not user_id:
        await callback.answer("Пользователь не найден", show_alert=True)
        return

    try:
        resp = await client.delete(f"/users/{user_id}/data")
        if resp.status_code == 200:
            await callback.message.edit_text("✅ Все ваши данные удалены. Используйте /start чтобы начать заново.")
        else:
            await callback.message.edit_text(f"❌ Не удалось удалить данные. Код: {resp.status_code}")
    except Exception as e:
        logger.error(f"Error deleting user data: {e}")
        await callback.message.edit_text("❌ Произошла ошибка при удалении данных.")


@router.callback_query(F.data == "delete_data_cancel")
async def on_delete_data_cancel(callback: CallbackQuery, **_kw) -> None:
    """Cancel data deletion."""
    await callback.message.edit_text("✅ Удаление данных отменено.")
