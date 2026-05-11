"""FSM states for transaction, business setup, and import flows."""

from aiogram.fsm.state import State, StatesGroup


class TransactionStates(StatesGroup):
    """States for the transaction confirmation and editing flow."""

    waiting_for_confirmation = State()
    choosing_category = State()
    editing_category = State()


class TransactionFlow(StatesGroup):
    """FSM for /add command flow — referenced by transactions.py."""

    waiting_for_transaction_text = State()
    waiting_for_confirmation = State()
    choosing_category = State()


class BusinessSetup(StatesGroup):
    """States for business onboarding."""

    waiting_for_token = State()
    waiting_for_business_name = State()


class ImportFlow(StatesGroup):
    """States for CSV/XLSX import."""

    waiting_for_file = State()
