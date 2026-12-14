from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder

from database.models import ShiftTemplate, User


def admin_main_kb() -> ReplyKeyboardMarkup:
    b = ReplyKeyboardBuilder()
    b.row(KeyboardButton(text="📅 Назначить смену"))
    b.row(KeyboardButton(text="📋 Смены сегодня"), KeyboardButton(text="📊 Прогресс"))
    b.row(KeyboardButton(text="👥 Работники"), KeyboardButton(text="➕ Добавить работника"))
    b.row(KeyboardButton(text="📌 Своя задача"), KeyboardButton(text="📖 Шаблоны смен"))
    return b.as_markup(resize_keyboard=True)


def cancel_reply_kb() -> ReplyKeyboardMarkup:
    """Клавиатура на шагах ввода текстом — всегда можно выйти."""
    b = ReplyKeyboardBuilder()
    b.row(KeyboardButton(text="❌ Отмена"))
    return b.as_markup(resize_keyboard=True)


def shifts_kb(shifts: list[ShiftTemplate]) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for s in shifts:
        b.button(text=f"{s.name} ({s.time_range})", callback_data=f"as_shift:{s.id}")
    b.button(text="❌ Отмена", callback_data="cancel")
    b.adjust(1)
    return b.as_markup()


def workers_select_kb(workers: list[User], selected_ids: set[int] | None = None) -> InlineKeyboardMarkup:
    selected_ids = selected_ids or set()
    b = InlineKeyboardBuilder()
    for w in workers:
        mark = "✅ " if w.id in selected_ids else ""
        zone = f" · {w.zone}" if w.zone else ""
        b.button(
            text=f"{mark}{w.full_name}{zone}",
            callback_data=f"as_worker:{w.id}",
        )
    b.adjust(1)
    b.row(
        InlineKeyboardButton(text="✅ Готово", callback_data="as_workers_done"),
        InlineKeyboardButton(text="❌ Отмена", callback_data="cancel"),
    )
    return b.as_markup()


def date_kb() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="Сегодня", callback_data="as_date:today")
    b.button(text="Завтра", callback_data="as_date:tomorrow")
    b.button(text="❌ Отмена", callback_data="cancel")
    b.adjust(2)
    return b.as_markup()


def worker_pick_kb(workers: list[User], prefix: str = "ct_worker") -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for w in workers:
        b.button(text=w.full_name, callback_data=f"{prefix}:{w.id}")
    b.button(text="❌ Отмена", callback_data="cancel")
    b.adjust(1)
    return b.as_markup()


def zone_kb() -> InlineKeyboardMarkup:
    zones = [
        "Общий контроль",
        "2-й зал + оборудование",
        "Кухня и бар",
        "1-й зал + остатки + снабжение",
        "Без зоны",
    ]
    b = InlineKeyboardBuilder()
    for z in zones:
        b.button(text=z, callback_data=f"zone:{z}")
    b.button(text="❌ Отмена", callback_data="cancel")
    b.adjust(1)
    return b.as_markup()


def confirm_assign_kb() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="✅ Назначить и создать чек-листы", callback_data="as_confirm")
    b.button(text="❌ Отмена", callback_data="cancel")
    b.adjust(1)
    return b.as_markup()


def template_shifts_kb(shifts: list[ShiftTemplate]) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for s in shifts:
        b.button(
            text=f"{s.name} ({s.time_range})",
            callback_data=f"tpl_shift:{s.id}",
        )
    b.button(text="➕ Новая смена", callback_data="tpl_shift_add")
    b.button(text="« Назад", callback_data="tpl_close")
    b.adjust(1)
    return b.as_markup()


def template_shift_menu_kb(shift_id: int) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="📋 Пункты смены", callback_data=f"tpl_tasks:{shift_id}")
    b.button(text="✏️ Название / время", callback_data=f"tpl_shift_edit:{shift_id}")
    b.button(text="🗑 Удалить смену", callback_data=f"tpl_shift_del:{shift_id}")
    b.button(text="« К списку смен", callback_data="tpl_list")
    b.adjust(1)
    return b.as_markup()


def template_tasks_kb(shift_id: int, tasks: list) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for t in tasks:
        mark = "✅" if getattr(t, "is_checklist", False) else "📌"
        title = t.title if len(t.title) <= 40 else t.title[:37] + "…"
        b.button(
            text=f"{mark} [{t.phase}] {title}",
            callback_data=f"tpl_task:{t.id}",
        )
    b.button(text="➕ Добавить пункт", callback_data=f"tpl_task_add:{shift_id}")
    b.button(text="« Назад", callback_data=f"tpl_shift:{shift_id}")
    b.adjust(1)
    return b.as_markup()


def template_task_menu_kb(task_id: int, shift_id: int, is_checklist: bool) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="✏️ Текст", callback_data=f"tpl_task_title:{task_id}")
    b.button(text="🏷 Фаза", callback_data=f"tpl_task_phase:{task_id}")
    toggle = "Сделать напоминанием" if is_checklist else "Сделать пунктом чек-листа"
    b.button(text=f"🔄 {toggle}", callback_data=f"tpl_task_toggle:{task_id}")
    b.button(text="⬆️ Выше", callback_data=f"tpl_task_up:{task_id}")
    b.button(text="⬇️ Ниже", callback_data=f"tpl_task_down:{task_id}")
    b.button(text="🗑 Удалить пункт", callback_data=f"tpl_task_del:{task_id}")
    b.button(text="« К пунктам", callback_data=f"tpl_tasks:{shift_id}")
    b.adjust(1)
    return b.as_markup()


def task_type_kb() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="✅ Чек-лист (отмечать)", callback_data="tpl_type:checklist")
    b.button(text="📌 Напоминание", callback_data="tpl_type:reminder")
    b.button(text="❌ Отмена", callback_data="cancel")
    b.adjust(1)
    return b.as_markup()


def confirm_delete_kb(kind: str, item_id: int) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="Да, удалить", callback_data=f"tpl_confirm_del:{kind}:{item_id}")
    b.button(text="❌ Отмена", callback_data="cancel")
    b.adjust(1)
    return b.as_markup()
