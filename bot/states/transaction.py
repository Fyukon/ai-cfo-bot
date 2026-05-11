"""FSM states for transaction, business setup, and import flows."""

from aiogram.fsm.state import State, StatesGroup


class TransactionStates(StatesGroup):
    """States for the transaction confirmation and editing flow."""

    waiting_for_confirmation = State()
    choosing_category = State()
    editing_category = State()


class TransactionFlow(StatesGroup):
    """Alias for handlers that import TransactionFlow."""

    waiting_for_text = State()
    waiting_for_confirmation = State()
    choosing_category = State()


class BusinessSetup(StatesGroup):
    """States for business onboarding."""

    waiting_for_name = State()


class ImportFlow(StatesGroup):
    """States for CSV/XLSX import."""

    waiting_for_file = State()
