from aiogram.types import InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder


def worker_main_kb() -> ReplyKeyboardMarkup:
    b = ReplyKeyboardBuilder()
    b.row(KeyboardButton(text="📋 Чек-лист смены"))
    b.row(KeyboardButton(text="📌 Напоминания"))
    b.row(KeyboardButton(text="📝 Передача смены"), KeyboardButton(text="✅ История"))
    return b.as_markup(resize_keyboard=True)


def task_item_kb(task_id: int, status: str) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    if status == "pending":
        b.button(text="✅ Выполнено", callback_data=f"done:{task_id}")
        b.button(text="⏭ Пропустить", callback_data=f"skip:{task_id}")
    else:
        b.button(text="↩️ Вернуть", callback_data=f"undo:{task_id}")
    b.adjust(2)
    return b.as_markup()
