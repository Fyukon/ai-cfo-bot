import asyncio
import importlib
import os
import signal
from typing import Optional

from aiogram import Bot, Dispatcher, Router
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.types import BotCommand
from loguru import logger

from bot.middlewares.db import get_db_middleware
from core.config import settings


async def set_commands(bot: Bot) -> None:
    commands = [
        BotCommand(command="start", description="Запустить бота"),
        BotCommand(command="help", description="Справка"),
        BotCommand(command="add", description="Добавить операцию"),
        BotCommand(command="cancel", description="Отменить действие"),
        BotCommand(command="report", description="Отчёт"),
        BotCommand(command="day", description="Итоги за день"),
        BotCommand(command="week", description="Итоги за неделю"),
        BotCommand(command="month", description="Итоги за месяц"),
        BotCommand(command="transactions", description="Список операций"),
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
    root_router = Router()

    handler_modules = [
        ("bot.handlers.start", "router"),
        ("bot.handlers.cancel", "router"),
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
            logger.warning("Handler module not available: {}", module_path)

    return root_router


def create_session() -> Optional[AiohttpSession]:
    proxy = (
        os.environ.get("HTTPS_PROXY")
        or os.environ.get("https_proxy")
        or os.environ.get("TELEGRAM_PROXY_URL")
    )
    if proxy:
        safe_proxy = proxy
        if "@" in proxy:
            parts = proxy.split("@")
            if len(parts) == 2:
                safe_proxy = f"***@{parts[1]}"
        logger.info("Configuring proxy: {}", safe_proxy)
        return AiohttpSession(proxy=proxy)
    return None


_shutdown_event: asyncio.Event | None = None


async def main() -> None:
    global _shutdown_event
    _shutdown_event = asyncio.Event()

    logger.info("Starting AI CFO Bot…")

    session = create_session()
    bot = (
        Bot(token=settings.bot_token, session=session)
        if session
        else Bot(token=settings.bot_token)
    )
    dp = Dispatcher()

    middleware = get_db_middleware()
    dp.update.middleware(middleware)

    router = get_handlers_router()
    dp.include_router(router)

    await set_commands(bot)

    loop = asyncio.get_running_loop()

    def _handle_sigterm() -> None:
        logger.info("Received SIGTERM, shutting down…")
        _shutdown_event.set()

    def _handle_sigint() -> None:
        logger.info("Received SIGINT, shutting down…")
        _shutdown_event.set()

    try:
        loop.add_signal_handler(signal.SIGTERM, _handle_sigterm)
        loop.add_signal_handler(signal.SIGINT, _handle_sigint)
    except NotImplementedError:
        logger.warning("Signal handlers not supported on this platform")

    logger.info("Bot is polling for updates…")

    async def _polling() -> None:
        try:
            await dp.start_polling(bot)
        except Exception as e:
            logger.error(f"Polling error: {e}")
            raise

    poll_task = asyncio.create_task(_polling())

    await _shutdown_event.wait()

    logger.info("Shutting down bot…")
    await dp.stop_polling()
    poll_task.cancel()
    try:
        await poll_task
    except asyncio.CancelledError:
        pass

    await middleware.shutdown()
    await bot.session.close()
    logger.info("Shutdown complete")


if __name__ == "__main__":
    asyncio.run(main())
