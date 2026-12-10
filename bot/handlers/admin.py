from datetime import datetime

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from bot.keyboards.admin_kb import admin_main_kb, recurrence_kb, workers_kb
from bot.states import AddWorker, CreateTask
from config import settings
from database.db import async_session
from database.models import Task, User

router = Router()


@router.message(Command("admin"))
@router.message(F.text == "🔧 Админ-панель")
async def admin_panel(message: Message, db_user: User):
    if not db_user or db_user.role != "admin":
        return await message.answer("⛔ Доступ запрещён")
    await message.answer("Админ-панель:", reply_markup=admin_main_kb())


@router.message(F.text == "👥 Добавить работника")
async def add_worker_start(message: Message, state: FSMContext, db_user: User):
    if not db_user or db_user.role != "admin":
        return
    await state.set_state(AddWorker.waiting_telegram_id)
    await message.answer("Отправь Telegram ID работника:")


@router.message(AddWorker.waiting_telegram_id)
async def add_worker_id(message: Message, state: FSMContext):
    if not message.text.isdigit():
        return await message.answer("ID должен быть числом. Попробуй ещё раз:")
    await state.update_data(telegram_id=int(message.text))
    await state.set_state(AddWorker.waiting_name)
    await message.answer("Теперь отправь имя работника:")


@router.message(AddWorker.waiting_name)
async def add_worker_name(message: Message, state: FSMContext):
    data = await state.get_data()
    async with async_session() as session:
        result = await session.execute(select(User).where(User.telegram_id == data["telegram_id"]))
        existing = result.scalar_one_or_none()
        if existing:
            await message.answer("Такой пользователь уже есть в системе.")
        else:
            user = User(
                telegram_id=data["telegram_id"],
                full_name=message.text,
                role="worker",
                is_on_shift=False,
            )
            session.add(user)
            await session.commit()
            await message.answer(f"✅ Работник {message.text} успешно добавлен!")
    await state.clear()


@router.message(F.text == "➕ Создать задачу")
async def create_task_start(message: Message, state: FSMContext, db_user: User):
    if not db_user or db_user.role != "admin":
        return
    await state.set_state(CreateTask.waiting_title)
    await message.answer("Введи название задачи:")


@router.message(CreateTask.waiting_title)
async def create_task_title(message: Message, state: FSMContext):
    await state.update_data(title=message.text)
    await state.set_state(CreateTask.waiting_description)
    await message.answer("Введи описание задачи (или отправь «-» если без описания):")


@router.message(CreateTask.waiting_description)
async def create_task_desc(message: Message, state: FSMContext):
    desc = None if message.text.strip() == "-" else message.text
    await state.update_data(description=desc)
    await state.set_state(CreateTask.waiting_worker)

    async with async_session() as session:
        result = await session.execute(
            select(User).where(User.role == "worker", User.is_on_shift == True)
        )
        workers = result.scalars().all()

    if not workers:
        await state.clear()
        return await message.answer("Нет работников на смене.")

    await message.answer("Выбери работника:", reply_markup=workers_kb(workers))


@router.callback_query(F.data.startswith("select_worker:"), CreateTask.waiting_worker)
async def create_task_worker(callback: CallbackQuery, state: FSMContext):
    worker_id = int(callback.data.split(":")[1])
    await state.update_data(worker_id=worker_id)
    await state.set_state(CreateTask.waiting_recurrence)
    await callback.message.edit_text("Это повторяющаяся задача?", reply_markup=recurrence_kb())


@router.callback_query(F.data.startswith("rec:"), CreateTask.waiting_recurrence)
async def create_task_recurrence(callback: CallbackQuery, state: FSMContext):
    rec_type = callback.data.split(":")[1]
    await state.update_data(recurrence_type=None if rec_type == "none" else rec_type)

    if rec_type == "none":
        data = await state.get_data()
        async with async_session() as session:
            task = Task(
                title=data["title"],
                description=data.get("description"),
                created_by=callback.from_user.id,
                assigned_to=data["worker_id"],
                is_recurring=False,
            )
            session.add(task)
            await session.commit()
            await session.refresh(task)

            worker = await session.get(User, data["worker_id"])

        try:
            await callback.bot.send_message(
                worker.telegram_id,
                f"📌 Вам назначена новая задача:\n\n"
                f"<b>{task.title}</b>\n"
                f"{task.description or ''}",
                parse_mode="HTML"
            )
        except Exception:
            pass

        await callback.message.edit_text("✅ Задача создана и отправлена работнику!")
        await state.clear()
    else:
        await state.set_state(CreateTask.waiting_time)
        await callback.message.edit_text("Введи время запуска в формате ЧЧ:ММ (например 09:30):")


@router.message(CreateTask.waiting_time)
async def create_task_time(message: Message, state: FSMContext):
    time_str = message.text.strip()
    try:
        datetime.strptime(time_str, "%H:%M")
    except ValueError:
        return await message.answer("Неверный формат. Используй ЧЧ:ММ")

    data = await state.get_data()
    async with async_session() as session:
        task = Task(
            title=data["title"],
            description=data.get("description"),
            created_by=message.from_user.id,
            assigned_to=data["worker_id"],
            is_recurring=True,
            recurrence_type=data["recurrence_type"],
            recurrence_time=time_str,
        )
        session.add(task)
        await session.commit()

    await message.answer(
        f"✅ Периодическая задача создана! Будет запускаться каждый {data['recurrence_type']} в {time_str}"
    )
    await state.clear()


@router.message(F.text == "📋 Все задачи")
async def all_tasks(message: Message, db_user: User):
    if not db_user or db_user.role != "admin":
        return

    async with async_session() as session:
        result = await session.execute(
            select(Task)
            .options(selectinload(Task.worker))
            .where(Task.status == "pending")
            .order_by(Task.created_at.desc())
        )
        tasks = result.scalars().all()

    if not tasks:
        return await message.answer("Сейчас нет активных задач 🎉")

    text = "📋 <b>Активные задачи:</b>\n\n"
    for t in tasks:
        worker_name = t.worker.full_name if t.worker else "—"
        text += (
            f"🟡 <b>{t.title}</b>\n"
            f"└ {worker_name}\n\n"
        )
    await message.answer(text, parse_mode="HTML")


@router.message(F.text == "👤 Работники")
async def list_workers(message: Message, db_user: User):
    if not db_user or db_user.role != "admin":
        return

    async with async_session() as session:
        result = await session.execute(select(User).where(User.role == "worker"))
        workers = result.scalars().all()

    if not workers:
        return await message.answer("Работников пока нет.")

    text = "👥 <b>Работники:</b>\n\n"
    for w in workers:
        status = "🟢 На смене" if w.is_on_shift else "🔴 Не на смене"
        text += f"• {w.full_name} — {status}\n"
    await message.answer(text, parse_mode="HTML")


@router.message(F.text == "🔄 Периодические задачи")
async def recurring_tasks(message: Message, db_user: User):
    if not db_user or db_user.role != "admin":
        return

    async with async_session() as session:
        result = await session.execute(
            select(Task)
            .options(selectinload(Task.worker))
            .where(Task.is_recurring == True)
        )
        tasks = result.scalars().all()

    if not tasks:
        return await message.answer("Периодических задач пока нет.")

    from aiogram.utils.keyboard import InlineKeyboardBuilder
    from aiogram.types import InlineKeyboardButton

    for t in tasks:
        worker_name = t.worker.full_name if t.worker else "—"
        text = (
            f"🔄 <b>{t.title}</b>\n"
            f"└ {worker_name} | {t.recurrence_type} в {t.recurrence_time}"
        )

        builder = InlineKeyboardBuilder()
        builder.button(text="🗑 Удалить", callback_data=f"del_recurring:{t.id}")
        
        await message.answer(text, reply_markup=builder.as_markup(), parse_mode="HTML")


@router.callback_query(F.data.startswith("del_recurring:"))
async def delete_recurring_task(callback: CallbackQuery, db_user: User):
    if not db_user or db_user.role != "admin":
        return await callback.answer("Нет доступа", show_alert=True)

    task_id = int(callback.data.split(":")[1])

    async with async_session() as session:
        task = await session.get(Task, task_id)
        if not task or not task.is_recurring:
            return await callback.answer("Задача не найдена", show_alert=True)

        await session.delete(task)
        await session.commit()

    await callback.message.edit_text("🗑 Периодическая задача удалена.")
    await callback.answer()

@router.callback_query(F.data == "cancel")
async def cancel_handler(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text("Действие отменено.")