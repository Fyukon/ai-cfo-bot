"""Inline keyboard builders for the AI CFO Bot."""

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def confirm_operation_kb() -> InlineKeyboardMarkup:
    """Keyboard for confirming a parsed transaction.

    Buttons: [✅ Подтвердить] [❌ Отмена] [✏️ Категория]
    """
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="✅ Подтвердить", callback_data="confirm_op"),
        InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_op"),
    )
    builder.row(
        InlineKeyboardButton(text="✏️ Категория", callback_data="edit_category"),
    )
    return builder.as_markup()


def category_choice_kb(categories: list[dict]) -> InlineKeyboardMarkup:
    """Grid of category buttons for category selection.

    Args:
        categories: List of dicts with at least 'id' and 'name' keys.
    """
    builder = InlineKeyboardBuilder()
    for cat in categories:
        builder.add(
            InlineKeyboardButton(
                text=cat["name"],
                callback_data=f"cat_{cat['id']}",
            )
        )
    builder.adjust(2)  # 2 buttons per row
    return builder.as_markup()


def period_choice_kb() -> InlineKeyboardMarkup:
    """Period selection for reports.

    Buttons: [День] [Неделя] [Месяц]
    """
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="День", callback_data="report_day"),
        InlineKeyboardButton(text="Неделя", callback_data="report_week"),
        InlineKeyboardButton(text="Месяц", callback_data="report_month"),
    )
    return builder.as_markup()


def debt_direction_kb() -> InlineKeyboardMarkup:
    """Debt direction selection.

    Buttons: [Клиент должен нам] [Мы должны клиенту]
    """
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(
            text="Клиент должен нам", callback_data="debt_client_owes"
        ),
        InlineKeyboardButton(
            text="Мы должны клиенту", callback_data="debt_we_owe"
        ),
    )
    return builder.as_markup()


def main_menu_kb() -> InlineKeyboardMarkup:
    """Main menu keyboard.

    Buttons: [📊 Отчёт] [💰 Долги] [📤 Экспорт]
    """
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="📊 Отчёт", callback_data="menu_report"),
        InlineKeyboardButton(text="💰 Долги", callback_data="menu_debts"),
        InlineKeyboardButton(text="📤 Экспорт", callback_data="menu_export"),
    )
    return builder.as_markup()


def delete_data_confirm_kb() -> InlineKeyboardMarkup:
    """Confirmation keyboard for /delete_my_data."""
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="⚠️ Да, удалить всё", callback_data="delete_confirm"),
        InlineKeyboardButton(text="❌ Нет, отмена", callback_data="delete_cancel"),
    )
    return builder.as_markup()


def debt_actions_kb(debt_id: str) -> InlineKeyboardMarkup:
    """Actions for a specific debt."""
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="✅ Оплачен", callback_data=f"debt_pay_{debt_id}"),
        InlineKeyboardButton(text="❌ Отменить", callback_data=f"debt_cancel_{debt_id}"),
    )
    return builder.as_markup()


def edit_transaction_kb(transaction_id: str) -> InlineKeyboardMarkup:
    """Edit actions for a transaction."""
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="✏️ Категория", callback_data=f"edit_cat_{transaction_id}"),
        InlineKeyboardButton(text="❌ Удалить", callback_data=f"delete_tx_{transaction_id}"),
    )
    return builder.as_markup()


def import_confirm_kb(file_id: str) -> InlineKeyboardMarkup:
    """Confirm/cancel file import."""
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="✅ Импортировать", callback_data=f"import_confirm_{file_id}"),
        InlineKeyboardButton(text="❌ Отмена", callback_data="import_cancel"),
    )
    return builder.as_markup()


def export_period_kb() -> InlineKeyboardMarkup:
    """Period selector for export."""
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="📅 Месяц", callback_data="export_month"),
        InlineKeyboardButton(text="📅 Неделя", callback_data="export_week"),
        InlineKeyboardButton(text="📅 Всё", callback_data="export_all"),
    )
    return builder.as_markup()
