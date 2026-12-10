from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder


def admin_main_kb() -> ReplyKeyboardMarkup:
    builder = ReplyKeyboardBuilder()
    builder.row(KeyboardButton(text="➕ Создать задачу"))
    builder.row(KeyboardButton(text="👥 Добавить работника"))
    builder.row(KeyboardButton(text="📋 Все задачи"), KeyboardButton(text="👤 Работники"))
    builder.row(KeyboardButton(text="🔄 Периодические задачи"))
    return builder.as_markup(resize_keyboard=True)


def workers_kb(workers: list) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for w in workers:
        status = "🟢" if w.is_on_shift else "🔴"
        builder.button(
            text=f"{status} {w.full_name}",
            callback_data=f"select_worker:{w.id}"
        )
    builder.adjust(1)
    builder.row(InlineKeyboardButton(text="❌ Отмена", callback_data="cancel"))
    return builder.as_markup()


def recurrence_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="Один раз", callback_data="rec:none")
    builder.button(text="Каждый день", callback_data="rec:daily")
    builder.button(text="Каждую неделю", callback_data="rec:weekly")
    builder.button(text="Каждый месяц", callback_data="rec:monthly")
    builder.button(text="❌ Отмена", callback_data="cancel")
    builder.adjust(1)
    return builder.as_markup()
