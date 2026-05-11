"""Reply keyboards — persistent action buttons."""

from aiogram.types import ReplyKeyboardMarkup, KeyboardButton


def main_keyboard() -> ReplyKeyboardMarkup:
    """Main keyboard with most-used actions."""
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text="📊 Отчёт за день"),
                KeyboardButton(text="📅 Отчёт за месяц"),
            ],
            [
                KeyboardButton(text="➕ Добавить операцию"),
                KeyboardButton(text="🔔 Долги"),
            ],
            [
                KeyboardButton(text="📂 Категории"),
                KeyboardButton(text="📤 Экспорт"),
            ],
        ],
        resize_keyboard=True,
        input_field_placeholder="Напишите операцию или выберите действие",
    )
