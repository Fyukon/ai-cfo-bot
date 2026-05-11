"""AI CFO Bot — Telegram bot entry point.

Run with: python -m bot.main
"""

import asyncio
import importlib
import os
from typing import Optional

from aiogram import Bot, Dispatcher, Router
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.types import BotCommand
from loguru import logger

from bot.middlewares.db import DatabaseMiddleware
from core.config import settings


async def set_commands(bot: Bot) -> None:
    """Register bot commands shown in the Telegram menu."""
    commands = [
        BotCommand(command="start", description="Запустить бота"),
        BotCommand(command="help", description="Справка"),
        BotCommand(command="add", description="Добавить операцию"),
        BotCommand(command="report", description="Отчёт"),
        BotCommand(command="day", description="Итоги за день"),
        BotCommand(command="week", description="Итоги за неделю"),
        BotCommand(command="month", description="Итоги за месяц"),
        BotCommand(command="debts", description="Долги"),
        BotCommand(command="upload", description="Загрузить файл"),
        BotCommand(command="export", description="Экспорт данных"),
        BotCommand(command="categories", description="Категории"),
        BotCommand(command="settings", description="Настройки"),
        BotCommand(command="delete_my_data", description="Удалить мои данные"),
    ]
    try:
        await bot.set_my_commands(commands)
        logger.info("Bot commands registered")
    except Exception as e:
        logger.warning(f"Could not set bot commands: {e}")


def get_handlers_router() -> Router:
    """Import and return a combined router from all handler modules."""
    root_router = Router()

    handler_modules = [
        ("bot.handlers.start", "router"),
        ("bot.handlers.transactions", "router"),
        ("bot.handlers.reports", "router"),
        ("bot.handlers.debts", "router"),
        ("bot.handlers.files", "router"),
        ("bot.handlers.export", "router"),
        ("bot.handlers.categories", "router"),
        ("bot.handlers.settings", "router"),
        ("bot.handlers.message_handler", "router"),
    ]

    for module_path, attr_name in handler_modules:
        try:
            mod = importlib.import_module(module_path)
            sub_router = getattr(mod, attr_name, None)
            if sub_router is not None:
                root_router.include_router(sub_router)
                logger.info("Included router from {}", module_path)
        except ImportError:
            logger.debug("Handler module not yet available: {}", module_path)

    return root_router


def create_session() -> Optional[AiohttpSession]:
    """Create an aiogram session with proxy if configured."""
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy") or os.environ.get("TELEGRAM_PROXY_URL")
    if proxy:
        logger.info(f"Configuring proxy: {proxy}")
        return AiohttpSession(proxy=proxy)
    return None


async def main() -> None:
    """Configure and start the bot in long-polling mode."""
    logger.info("Starting AI CFO Bot…")

    session = create_session()
    bot = Bot(token=settings.bot_token, session=session) if session else Bot(token=settings.bot_token)
    dp = Dispatcher()

    # Register middlewares
    dp.update.middleware(DatabaseMiddleware())

    # Include all handler routers
    router = get_handlers_router()
    dp.include_router(router)

    # Register bot commands on startup (non-critical)
    await set_commands(bot)

    logger.info("Bot is polling for updates…")
    try:
        await dp.start_polling(bot)
    except Exception as e:
        logger.error(f"Polling error: {e}")
        raise


if __name__ == "__main__":
    asyncio.run(main())
