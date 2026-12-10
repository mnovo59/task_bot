from aiogram.fsm.state import State, StatesGroup


class AddWorker(StatesGroup):
    waiting_telegram_id = State()
    waiting_name = State()


class CreateTask(StatesGroup):
    waiting_title = State()
    waiting_description = State()
    waiting_worker = State()
    waiting_recurrence = State()
    waiting_time = State()
