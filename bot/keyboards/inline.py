from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def confirm_operation_kb() -> InlineKeyboardMarkup:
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
    builder = InlineKeyboardBuilder()
    for cat in categories:
        builder.add(
            InlineKeyboardButton(
                text=cat["name"],
                callback_data=f"cat_{cat['id']}",
            )
        )
    builder.adjust(2)
    return builder.as_markup()


def delete_data_confirm_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="⚠️ Да, удалить всё", callback_data="delete_data_confirm"),
        InlineKeyboardButton(text="❌ Нет, отмена", callback_data="delete_data_cancel"),
    )
    return builder.as_markup()


def debt_actions_kb(debt_id: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="✅ Оплачен", callback_data=f"debt_pay_{debt_id}"),
        InlineKeyboardButton(text="❌ Отменить", callback_data=f"debt_cancel_{debt_id}"),
    )
    builder.row(
        InlineKeyboardButton(text="✏️ Изменить", callback_data=f"debt_edit_{debt_id}"),
    )
    return builder.as_markup()


def debt_edit_kb(debt_id: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="💰 Сумма", callback_data=f"debt_edit_amt_{debt_id}"),
        InlineKeyboardButton(text="📅 Дата", callback_data=f"debt_edit_due_{debt_id}"),
    )
    builder.row(
        InlineKeyboardButton(text="💬 Комментарий", callback_data=f"debt_edit_cmt_{debt_id}"),
    )
    return builder.as_markup()


def edit_transaction_kb(transaction_id: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="✏️ Категория", callback_data=f"edit_cat_{transaction_id}"),
        InlineKeyboardButton(text="❌ Удалить", callback_data=f"delete_tx_{transaction_id}"),
    )
    return builder.as_markup()


def import_confirm_kb(file_id: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="✅ Импортировать", callback_data=f"import_confirm_{file_id}"),
        InlineKeyboardButton(text="❌ Отмена", callback_data="import_cancel"),
    )
    return builder.as_markup()


def export_period_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="📅 Месяц", callback_data="export_month"),
        InlineKeyboardButton(text="📅 Неделя", callback_data="export_week"),
        InlineKeyboardButton(text="📅 Всё", callback_data="export_all"),
    )
    return builder.as_markup()


def transactions_list_kb(offset: int, total: int, limit: int = 5) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if offset > 0:
        builder.add(InlineKeyboardButton(
            text="⬅️ Назад", callback_data=f"tx_page_{offset - limit}"
        ))
    if offset + limit < total:
        builder.add(InlineKeyboardButton(
            text="Вперёд ➡️", callback_data=f"tx_page_{offset + limit}"
        ))
    if builder._markup:
        return builder.as_markup()
    return InlineKeyboardMarkup(inline_keyboard=[])
