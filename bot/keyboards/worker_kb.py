from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder


def worker_main_kb(is_on_shift: bool) -> ReplyKeyboardMarkup:
    builder = ReplyKeyboardBuilder()
    status_text = "🔴 Уйти со смены" if is_on_shift else "🟢 Выйти на смену"
    builder.row(KeyboardButton(text=status_text))
    builder.row(KeyboardButton(text="📋 Мои задачи"))
    builder.row(KeyboardButton(text="✅ История"))
    return builder.as_markup(resize_keyboard=True)


def task_actions_kb(task_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Выполнено", callback_data=f"complete:{task_id}")
    return builder.as_markup()
