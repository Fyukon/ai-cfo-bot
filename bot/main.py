"""AI CFO Bot — Telegram bot entry point.

Run with: python -m bot.main
"""

import asyncio

from aiogram import Bot, Dispatcher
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
    await bot.set_my_commands(commands)
    logger.info("Bot commands registered")


def get_handlers_router():
    """Import and return a combined router from all handler modules.

    Returns an empty router if the handlers package is not yet populated.
    """
    from aiogram import Router

    root_router = Router()

    # Try to import handler routers as they become available.
    # Each handler module should expose a ``router`` instance.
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
            import importlib

            mod = importlib.import_module(module_path)
            sub_router = getattr(mod, attr_name, None)
            if sub_router is not None:
                root_router.include_router(sub_router)
                logger.info("Included router from {}", module_path)
        except ImportError:
            logger.debug("Handler module not yet available: {}", module_path)

    return root_router


async def main() -> None:
    """Configure and start the bot in long-polling mode."""
    logger.info("Starting AI CFO Bot…")

    bot = Bot(token=settings.bot_token)
    dp = Dispatcher()

    # Register middlewares (order matters: last added = outermost).
    dp.update.middleware(DatabaseMiddleware())

    # Include all handler routers.
    router = get_handlers_router()
    dp.include_router(router)

    # Register bot commands on startup.
    await set_commands(bot)

    logger.info("Bot is polling for updates…")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
