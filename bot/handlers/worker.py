from datetime import datetime

from aiogram import F, Router
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from bot.keyboards.worker_kb import task_actions_kb, worker_main_kb
from config import settings
from database.db import async_session
from database.models import Task, User

router = Router()


@router.message(F.text.in_({"🟢 Выйти на смену", "🔴 Уйти со смены"}))
async def toggle_shift(message: Message, db_user: User):
    if not db_user or db_user.role != "worker":
        return

    async with async_session() as session:
        user = await session.get(User, db_user.id)
        user.is_on_shift = not user.is_on_shift
        await session.commit()
        await session.refresh(user)

    status = "на смене 🟢" if user.is_on_shift else "не на смене 🔴"
    await message.answer(
        f"Твой статус: <b>{status}</b>",
        reply_markup=worker_main_kb(user.is_on_shift),
        parse_mode="HTML"
    )


@router.message(F.text == "📋 Мои задачи")
async def my_tasks(message: Message, db_user: User):
    if not db_user or db_user.role != "worker":
        return

    async with async_session() as session:
        result = await session.execute(
            select(Task)
            .where(Task.assigned_to == db_user.id, Task.status == "pending")
            .order_by(Task.created_at.desc())
        )
        tasks = result.scalars().all()

    if not tasks:
        return await message.answer("У тебя нет активных задач 🎉")

    for task in tasks:
        text = f"📌 <b>{task.title}</b>\n\n{task.description or 'Без описания'}"
        await message.answer(text, reply_markup=task_actions_kb(task.id), parse_mode="HTML")


@router.callback_query(F.data.startswith("complete:"))
async def complete_task(callback: CallbackQuery, db_user: User):
    if not db_user or db_user.role != "worker":
        return

    task_id = int(callback.data.split(":")[1])

    async with async_session() as session:
        task = await session.get(Task, task_id, options=[selectinload(Task.worker)])
        if not task or task.assigned_to != db_user.id:
            return await callback.answer("Задача не найдена", show_alert=True)

        task.status = "completed"
        task.completed_at = datetime.utcnow()
        await session.commit()

        # Уведомляем всех админов
        for admin_id in settings.ADMIN_IDS:
            try:
                await callback.bot.send_message(
                    admin_id,
                    f"✅ Работник <b>{db_user.full_name}</b> выполнил задачу:\n"
                    f"<b>{task.title}</b>",
                    parse_mode="HTML"
                )
            except Exception:
                pass

    await callback.message.edit_text(
        f"✅ Задача «{task.title}» отмечена как выполненная!",
        reply_markup=None
    )
    await callback.answer()


@router.message(F.text == "✅ История")
async def history(message: Message, db_user: User):
    if not db_user or db_user.role != "worker":
        return

    async with async_session() as session:
        result = await session.execute(
            select(Task)
            .where(Task.assigned_to == db_user.id, Task.status == "completed")
            .order_by(Task.completed_at.desc())
            .limit(15)
        )
        tasks = result.scalars().all()

    if not tasks:
        return await message.answer("История пуста.")

    text = "✅ <b>Выполненные задачи:</b>\n\n"
    for t in tasks:
        text += f"• {t.title}\n"
    await message.answer(text, parse_mode="HTML")