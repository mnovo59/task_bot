from datetime import date

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from bot.keyboards.worker_kb import task_item_kb, worker_main_kb
from bot.states import Handover
from bot.timeutil import now_naive, today
from config import settings
from database.db import async_session
from database.models import ShiftAssignment, TaskInstance, TaskTemplate, User


router = Router()

# Только приёмка и передача — отмечаемые пункты
CHECKLIST_PHASES = {"Приём", "Передача", "Финал и передача"}


async def _today_assignment(session, worker_id: int) -> ShiftAssignment | None:
    result = await session.execute(
        select(ShiftAssignment)
        .options(
            selectinload(ShiftAssignment.shift_template),
            selectinload(ShiftAssignment.tasks),
        )
        .where(
            ShiftAssignment.worker_id == worker_id,
            ShiftAssignment.work_date == today(),
        )
        .order_by(ShiftAssignment.id.desc())
    )
    return result.scalars().first()


async def _reminders_for_shift(session, shift_id: int, work_date: date) -> list[TaskTemplate]:
    """Пункты-напоминания (не чек-лист)."""
    result = await session.execute(
        select(TaskTemplate)
        .where(
            TaskTemplate.shift_id == shift_id,
            TaskTemplate.is_active == True,
            TaskTemplate.is_checklist == False,
        )
        .order_by(TaskTemplate.sort_order)
    )
    all_tpls = result.scalars().all()
    out = []
    for t in all_tpls:
        if t.weekday is not None and t.weekday != work_date.weekday():
            continue
        if t.day_of_month is not None and t.day_of_month != work_date.day:
            continue
        out.append(t)
    return out


@router.message(F.text == "📋 Чек-лист смены")
async def my_checklist(message: Message, db_user: User):
    if not db_user or db_user.role != "worker":
        return

    async with async_session() as session:
        assignment = await _today_assignment(session, db_user.id)
        if not assignment:
            return await message.answer(
                "На сегодня тебе смена не назначена.\n"
                "Когда админ назначит — чек-лист появится здесь."
            )

        tasks = sorted(assignment.tasks, key=lambda t: (t.sort_order, t.id))
        st = assignment.shift_template

        if not tasks:
            return await message.answer(
                f"📋 <b>{st.name}</b> ({st.time_range})\n\n"
                f"Пунктов приёмки/передачи пока нет.",
                parse_mode="HTML",
            )

        done = sum(1 for t in tasks if t.status == "completed")
        skipped = sum(1 for t in tasks if t.status == "skipped")
        await message.answer(
            f"📋 <b>{st.name}</b> ({st.time_range})\n"
            f"Чек-лист: только приёмка и передача\n"
            f"✅ {done}  ⏭ {skipped}  ⏳ {len(tasks) - done - skipped} из {len(tasks)}\n\n"
            f"Остальное — в «📌 Напоминания».",
            parse_mode="HTML",
        )

        current_phase = None
        for task in tasks:
            if task.phase != current_phase:
                current_phase = task.phase
                await message.answer(f"—— <b>{current_phase}</b> ——", parse_mode="HTML")

            icon = {"completed": "✅", "skipped": "⏭", "pending": "⬜"}.get(task.status, "⬜")
            text = f"{icon} {task.title}"
            if task.description:
                text += f"\n<i>{task.description}</i>"
            await message.answer(
                text,
                reply_markup=task_item_kb(task.id, task.status),
                parse_mode="HTML",
            )


@router.message(F.text == "📌 Напоминания")
async def show_reminders(message: Message, db_user: User):
    if not db_user or db_user.role != "worker":
        return

    async with async_session() as session:
        assignment = await _today_assignment(session, db_user.id)
        if not assignment:
            return await message.answer("На сегодня смена не назначена.")

        st = assignment.shift_template
        reminders = await _reminders_for_shift(session, st.id, assignment.work_date)

    if not reminders:
        return await message.answer("На эту смену отдельных напоминаний нет.")

    text = (
        f"📌 <b>Напоминания на смену</b>\n"
        f"{st.name} ({st.time_range})\n"
        f"<i>Не нужно отмечать — просто держи в голове в течение смены.</i>\n"
    )
    phase = None
    for t in reminders:
        if t.phase != phase:
            phase = t.phase
            text += f"\n<b>{phase}</b>\n"
        text += f"• {t.title}\n"

    if len(text) > 4000:
        for i in range(0, len(text), 3900):
            await message.answer(text[i : i + 3900], parse_mode="HTML")
    else:
        await message.answer(text, parse_mode="HTML")


@router.callback_query(F.data.startswith("done:"))
async def mark_done(callback: CallbackQuery, db_user: User):
    if not db_user or db_user.role != "worker":
        return
    task_id = int(callback.data.split(":")[1])

    async with async_session() as session:
        task = await session.get(TaskInstance, task_id)
        if not task or task.worker_id != db_user.id:
            return await callback.answer("Не найдено", show_alert=True)
        task.status = "completed"
        task.completed_at = now_naive()
        await session.commit()
        title = task.title

    await callback.message.edit_text(
        f"✅ {title}",
        reply_markup=task_item_kb(task_id, "completed"),
    )
    await callback.answer("Отмечено!")


@router.callback_query(F.data.startswith("skip:"))
async def mark_skip(callback: CallbackQuery, db_user: User):
    if not db_user or db_user.role != "worker":
        return
    task_id = int(callback.data.split(":")[1])

    async with async_session() as session:
        task = await session.get(TaskInstance, task_id)
        if not task or task.worker_id != db_user.id:
            return await callback.answer("Не найдено", show_alert=True)
        task.status = "skipped"
        task.completed_at = now_naive()
        await session.commit()
        title = task.title


    await callback.message.edit_text(
        f"⏭ {title}",
        reply_markup=task_item_kb(task_id, "skipped"),
    )
    await callback.answer("Пропущено")


@router.callback_query(F.data.startswith("undo:"))
async def mark_undo(callback: CallbackQuery, db_user: User):
    if not db_user or db_user.role != "worker":
        return
    task_id = int(callback.data.split(":")[1])

    async with async_session() as session:
        task = await session.get(TaskInstance, task_id)
        if not task or task.worker_id != db_user.id:
            return await callback.answer("Не найдено", show_alert=True)
        task.status = "pending"
        task.completed_at = None
        await session.commit()
        title = task.title

    await callback.message.edit_text(
        f"⬜ {title}",
        reply_markup=task_item_kb(task_id, "pending"),
    )
    await callback.answer("Вернул")


@router.message(F.text == "📝 Передача смены")
async def handover_start(message: Message, state: FSMContext, db_user: User):
    if not db_user or db_user.role != "worker":
        return

    async with async_session() as session:
        assignment = await _today_assignment(session, db_user.id)
        if not assignment:
            return await message.answer("Нет назначенной смены на сегодня.")

        tasks = list(assignment.tasks)
        pending = [t for t in tasks if t.status == "pending"]
        done = sum(1 for t in tasks if t.status == "completed")

    text = (
        f"Передача смены\n"
        f"✅ Отмечено (приём/передача): {done}/{len(tasks)}\n"
    )
    if pending:
        text += f"⏳ Не отмечено: {len(pending)}\n"
        for t in pending[:8]:
            text += f"  • {t.title}\n"
        if len(pending) > 8:
            text += f"  … и ещё {len(pending) - 8}\n"

    text += (
        "\nНапиши заметку для следующей смены "
        "(остатки, неисправности, жалобы, что не успел):\n"
        "Или отправь «-» если нечего передавать."
    )
    await state.set_state(Handover.waiting_note)
    await message.answer(text)


@router.message(Handover.waiting_note)
async def handover_note(message: Message, state: FSMContext, db_user: User):
    note = None if message.text.strip() == "-" else message.text.strip()

    async with async_session() as session:
        assignment = await _today_assignment(session, db_user.id)
        if assignment:
            assignment.note = note
            await session.commit()
            shift_name = (
                assignment.shift_template.name if assignment.shift_template else "смена"
            )
        else:
            shift_name = "смена"

    await state.clear()
    await message.answer("✅ Заметка передачи сохранена.")

    for admin_id in settings.ADMIN_IDS:
        try:
            await message.bot.send_message(
                admin_id,
                f"📝 Передача от <b>{db_user.full_name}</b> ({shift_name}):\n\n"
                f"{note or '—'}",
                parse_mode="HTML",
            )
        except Exception:
            pass


@router.message(F.text == "✅ История")
async def history(message: Message, db_user: User):
    if not db_user or db_user.role != "worker":
        return

    async with async_session() as session:
        result = await session.execute(
            select(TaskInstance)
            .where(
                TaskInstance.worker_id == db_user.id,
                TaskInstance.status == "completed",
            )
            .order_by(TaskInstance.completed_at.desc())
            .limit(20)
        )
        tasks = result.scalars().all()

    if not tasks:
        return await message.answer("История пуста.")

    text = "✅ <b>Последние выполненные:</b>\n\n"
    for t in tasks:
        when = t.completed_at.strftime("%d.%m %H:%M") if t.completed_at else ""
        text += f"• {t.title} <i>{when}</i>\n"
    await message.answer(text, parse_mode="HTML")
