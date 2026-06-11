from aiogram.fsm.state import State, StatesGroup


class TransactionStates(StatesGroup):
    waiting_for_confirmation = State()
    choosing_category = State()
    editing_category = State()


class TransactionFlow(StatesGroup):
    waiting_for_transaction_text = State()
    waiting_for_confirmation = State()
    choosing_category = State()


class BusinessSetup(StatesGroup):
    waiting_for_token = State()
    waiting_for_business_name = State()


class ImportFlow(StatesGroup):
    waiting_for_file = State()


class DebtEditFlow(StatesGroup):
    waiting_for_debt_id = State()
    waiting_for_amount = State()
    waiting_for_due_date = State()
    waiting_for_comment = State()
