from aiogram.fsm.state import State, StatesGroup


class AddWorker(StatesGroup):
    waiting_telegram_id = State()
    waiting_name = State()
    waiting_zone = State()


class AssignShift(StatesGroup):
    choosing_date = State()
    choosing_shift = State()
    choosing_workers = State()
    distributing_tasks = State()


class CustomTask(StatesGroup):
    waiting_title = State()
    waiting_worker = State()


class Handover(StatesGroup):
    waiting_note = State()


class EditShift(StatesGroup):
    waiting_name = State()
    waiting_time = State()


class AddShift(StatesGroup):
    waiting_name = State()
    waiting_time = State()
    waiting_code = State()


class AddTaskTpl(StatesGroup):
    waiting_title = State()
    waiting_phase = State()
    waiting_type = State()  # checklist / reminder


class EditTaskTpl(StatesGroup):
    waiting_title = State()
    waiting_phase = State()
