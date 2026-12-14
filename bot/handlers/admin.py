from datetime import date, timedelta

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from bot.keyboards.admin_kb import (
    admin_main_kb,
    cancel_reply_kb,
    confirm_assign_kb,
    confirm_delete_kb,
    date_kb,
    shifts_kb,
    task_type_kb,
    template_shift_menu_kb,
    template_shifts_kb,
    template_task_menu_kb,
    template_tasks_kb,
    worker_pick_kb,
    workers_select_kb,
    zone_kb,
)

from bot.states import (
    AddShift,
    AddTaskTpl,
    AddWorker,
    AssignShift,
    CustomTask,
    EditShift,
    EditTaskTpl,
)
from bot.timeutil import today
from config import settings
from database.db import async_session
from database.models import (
    ShiftAssignment,
    ShiftTemplate,
    TaskInstance,
    TaskTemplate,
    User,
)


router = Router()

# Чек-лист только на приёмку и передачу; остальное — напоминания
CHECKLIST_PHASES = {"Приём", "Передача", "Финал и передача"}



# ─── панель ───────────────────────────────────────────────

@router.message(Command("admin"))
@router.message(F.text == "🔧 Админ-панель")
async def admin_panel(message: Message, db_user: User):
    if not db_user or db_user.role != "admin":
        return await message.answer("⛔ Доступ запрещён")
    await message.answer("Админ-панель:", reply_markup=admin_main_kb())


# ─── работники ────────────────────────────────────────────

@router.message(F.text == "➕ Добавить работника")
async def add_worker_start(message: Message, state: FSMContext, db_user: User):
    if not db_user or db_user.role != "admin":
        return
    await state.set_state(AddWorker.waiting_telegram_id)
    await message.answer(
        "Отправь Telegram ID работника (число):\nИли нажми «❌ Отмена».",
        reply_markup=cancel_reply_kb(),
    )


@router.message(AddWorker.waiting_telegram_id)
async def add_worker_id(message: Message, state: FSMContext):
    if message.text and message.text.strip() == "❌ Отмена":
        return await _cancel_message(message, state)
    if not message.text or not message.text.strip().isdigit():
        return await message.answer(
            "ID должен быть числом. Попробуй ещё раз или «❌ Отмена»:",
            reply_markup=cancel_reply_kb(),
        )
    await state.update_data(telegram_id=int(message.text.strip()))
    await state.set_state(AddWorker.waiting_name)
    await message.answer(
        "Имя работника (как в документах):\nИли «❌ Отмена».",
        reply_markup=cancel_reply_kb(),
    )


@router.message(AddWorker.waiting_name)
async def add_worker_name(message: Message, state: FSMContext):
    if message.text and message.text.strip() == "❌ Отмена":
        return await _cancel_message(message, state)
    await state.update_data(full_name=message.text.strip())
    await state.set_state(AddWorker.waiting_zone)
    await message.answer(
        "Персональная зона ответственности:\nИли «❌ Отмена».",
        reply_markup=zone_kb(),
    )



@router.callback_query(F.data.startswith("zone:"), AddWorker.waiting_zone)
async def add_worker_zone(callback: CallbackQuery, state: FSMContext):
    zone = callback.data.split(":", 1)[1]
    if zone == "Без зоны":
        zone = None
    data = await state.get_data()

    async with async_session() as session:
        result = await session.execute(
            select(User).where(User.telegram_id == data["telegram_id"])
        )
        existing = result.scalar_one_or_none()
        if existing:
            await callback.message.edit_text("Такой пользователь уже есть.")
            await callback.message.answer("Админ-панель:", reply_markup=admin_main_kb())
        else:
            user = User(
                telegram_id=data["telegram_id"],
                full_name=data["full_name"],
                role="worker",
                zone=zone,
                is_on_shift=False,
            )
            session.add(user)
            await session.commit()
            zone_txt = f" · {zone}" if zone else ""
            await callback.message.edit_text(
                f"✅ {data['full_name']}{zone_txt} добавлен."
            )
    await state.clear()
    await callback.message.answer("Админ-панель:", reply_markup=admin_main_kb())
    await callback.answer()


@router.message(F.text == "👥 Работники")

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
        zone = f"\n   └ {w.zone}" if w.zone else ""
        text += f"• <b>{w.full_name}</b> (id {w.telegram_id}){zone}\n"
    await message.answer(text, parse_mode="HTML")



# ─── назначение смены ─────────────────────────────────────

@router.message(F.text == "📅 Назначить смену")
async def assign_start(message: Message, state: FSMContext, db_user: User):
    if not db_user or db_user.role != "admin":
        return
    await state.set_state(AssignShift.choosing_date)
    await state.update_data(selected_workers=[])
    await message.answer("На какой день назначить смену?", reply_markup=date_kb())


@router.callback_query(F.data.startswith("as_date:"), AssignShift.choosing_date)
async def assign_date(callback: CallbackQuery, state: FSMContext):
    which = callback.data.split(":")[1]
    work_date = today() if which == "today" else today() + timedelta(days=1)
    await state.update_data(work_date=work_date.isoformat())
    await state.set_state(AssignShift.choosing_shift)

    async with async_session() as session:
        result = await session.execute(
            select(ShiftTemplate).order_by(ShiftTemplate.sort_order)
        )
        shifts = result.scalars().all()

    await callback.message.edit_text(
        f"Дата: <b>{work_date.strftime('%d.%m.%Y')}</b>\nВыбери смену:",
        reply_markup=shifts_kb(shifts),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("as_shift:"), AssignShift.choosing_shift)
async def assign_shift(callback: CallbackQuery, state: FSMContext):
    shift_id = int(callback.data.split(":")[1])
    await state.update_data(shift_id=shift_id, selected_workers=[])
    await state.set_state(AssignShift.choosing_workers)

    async with async_session() as session:
        result = await session.execute(select(User).where(User.role == "worker"))
        workers = result.scalars().all()
        shift = await session.get(ShiftTemplate, shift_id)

    if not workers:
        await state.clear()
        return await callback.message.edit_text("Нет работников. Сначала добавь.")

    await callback.message.edit_text(
        f"Смена: <b>{shift.name}</b>\nОтметь работников (можно несколько), потом «Готово»:",
        reply_markup=workers_select_kb(workers),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("as_worker:"), AssignShift.choosing_workers)
async def toggle_worker(callback: CallbackQuery, state: FSMContext):
    wid = int(callback.data.split(":")[1])
    data = await state.get_data()
    selected = set(data.get("selected_workers", []))
    if wid in selected:
        selected.remove(wid)
    else:
        selected.add(wid)
    await state.update_data(selected_workers=list(selected))

    async with async_session() as session:
        result = await session.execute(select(User).where(User.role == "worker"))
        workers = result.scalars().all()

    await callback.message.edit_reply_markup(
        reply_markup=workers_select_kb(workers, selected)
    )
    await callback.answer()


@router.callback_query(F.data == "as_workers_done", AssignShift.choosing_workers)
async def workers_done(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    selected = data.get("selected_workers", [])
    if not selected:
        return await callback.answer("Выбери хотя бы одного", show_alert=True)

    async with async_session() as session:
        shift = await session.get(ShiftTemplate, data["shift_id"])
        result = await session.execute(
            select(User).where(User.id.in_(selected))
        )
        workers = result.scalars().all()
        names = ", ".join(w.full_name for w in workers)

        # только приёмка/передача попадают в чек-лист
        work_date = date.fromisoformat(data["work_date"])
        tpls = await _checklist_templates_for_date(session, shift.id, work_date)

    text = (
        f"📅 {work_date.strftime('%d.%m.%Y')}\n"
        f"🕐 {shift.name} ({shift.time_range})\n"
        f"👥 {names}\n"
        f"📋 Пунктов чек-листа (приём + передача): {len(tpls)}\n\n"
        f"Остальные обязанности смены будут у работников как напоминания."
    )
    await callback.message.edit_text(text, reply_markup=confirm_assign_kb())
    await callback.answer()


@router.callback_query(F.data == "as_confirm")
async def confirm_assign(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    work_date = date.fromisoformat(data["work_date"])
    shift_id = data["shift_id"]
    worker_ids = data.get("selected_workers", [])

    created = []
    shift_name = ""
    shift_range = ""
    async with async_session() as session:
        shift = await session.get(ShiftTemplate, shift_id)
        shift_name = shift.name
        shift_range = shift.time_range
        templates = await _checklist_templates_for_date(session, shift_id, work_date)

        for wid in worker_ids:
            # не дублируем assignment
            existing = await session.execute(
                select(ShiftAssignment).where(
                    ShiftAssignment.work_date == work_date,
                    ShiftAssignment.shift_id == shift_id,
                    ShiftAssignment.worker_id == wid,
                )
            )
            assignment = existing.scalar_one_or_none()
            if not assignment:
                assignment = ShiftAssignment(
                    work_date=work_date,
                    shift_id=shift_id,
                    worker_id=wid,
                )
                session.add(assignment)
                await session.flush()

            # если задачи уже есть — не дублируем
            existing_tasks = await session.execute(
                select(TaskInstance).where(TaskInstance.assignment_id == assignment.id).limit(1)
            )
            if existing_tasks.scalar_one_or_none():
                worker = await session.get(User, wid)
                created.append(worker)
                continue

            for tpl in templates:
                session.add(
                    TaskInstance(
                        assignment_id=assignment.id,
                        template_id=tpl.id,
                        worker_id=wid,
                        phase=tpl.phase,
                        title=tpl.title,
                        description=tpl.description,
                        sort_order=tpl.sort_order,
                        status="pending",
                    )
                )

            worker = await session.get(User, wid)
            created.append(worker)

        await session.commit()

    await state.clear()
    names = ", ".join(w.full_name for w in created) if created else "—"
    await callback.message.edit_text(
        f"✅ Смена назначена.\n"
        f"{shift_name} · {work_date.strftime('%d.%m.%Y')}\n"
        f"Работники: {names}\n"
        f"Чек-листы созданы."
    )
    await callback.answer()

    # уведомить работников
    for w in created:
        try:
            await callback.bot.send_message(
                w.telegram_id,
                f"📅 Тебе назначена смена:\n"
                f"<b>{shift_name}</b> ({shift_range})\n"
                f"Дата: {work_date.strftime('%d.%m.%Y')}\n\n"
                f"Открой «📋 Чек-лист смены» (приёмка/передача)\n"
                f"и «📌 Напоминания» на смену.",
                parse_mode="HTML",
            )
        except Exception:
            pass


async def _templates_for_date(session, shift_id: int, work_date: date) -> list[TaskTemplate]:
    """Все активные шаблоны смены с учётом дня недели / числа месяца."""
    result = await session.execute(
        select(TaskTemplate)
        .where(TaskTemplate.shift_id == shift_id, TaskTemplate.is_active == True)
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


async def _checklist_templates_for_date(
    session, shift_id: int, work_date: date
) -> list[TaskTemplate]:
    """Только пункты с is_checklist=True."""
    return [
        t
        for t in await _templates_for_date(session, shift_id, work_date)
        if t.is_checklist
    ]


# ─── смены сегодня / прогресс ─────────────────────────────

@router.message(F.text == "📋 Смены сегодня")
async def shifts_today(message: Message, db_user: User):
    if not db_user or db_user.role != "admin":
        return

    work_day = today()
    async with async_session() as session:
        result = await session.execute(
            select(ShiftAssignment)
            .options(
                selectinload(ShiftAssignment.shift_template),
                selectinload(ShiftAssignment.worker),
                selectinload(ShiftAssignment.tasks),
            )
            .where(ShiftAssignment.work_date == work_day)
        )
        assignments = result.scalars().all()

    if not assignments:
        return await message.answer("На сегодня смены ещё не назначены.")

    # группируем по смене
    by_shift: dict[int, list] = {}
    for a in assignments:
        by_shift.setdefault(a.shift_id, []).append(a)

    lines = [f"📋 <b>Смены на {work_day.strftime('%d.%m.%Y')}</b>\n"]

    for _sid, group in by_shift.items():
        st = group[0].shift_template
        lines.append(f"\n<b>{st.name}</b> ({st.time_range})")
        for a in group:
            tasks = list(a.tasks)
            done = sum(1 for t in tasks if t.status == "completed")
            total = len(tasks)
            lines.append(f"  • {a.worker.full_name} — чек-лист {done}/{total}")
            if a.note:
                lines.append(f"     📝 {a.note[:80]}")

    await message.answer("\n".join(lines), parse_mode="HTML")



@router.message(F.text == "📊 Прогресс")
async def progress(message: Message, db_user: User):
    if not db_user or db_user.role != "admin":
        return

    work_day = today()
    async with async_session() as session:
        result = await session.execute(
            select(ShiftAssignment)
            .options(
                selectinload(ShiftAssignment.shift_template),
                selectinload(ShiftAssignment.worker),
                selectinload(ShiftAssignment.tasks),
            )
            .where(ShiftAssignment.work_date == work_day)
        )
        assignments = result.scalars().all()

    if not assignments:
        return await message.answer("Нет назначений на сегодня.")


    for a in assignments:
        tasks = sorted(a.tasks, key=lambda t: t.sort_order)
        done = sum(1 for t in tasks if t.status == "completed")
        skipped = sum(1 for t in tasks if t.status == "skipped")
        pending = [t for t in tasks if t.status == "pending"]

        text = (
            f"📊 <b>{a.worker.full_name}</b> — {a.shift_template.name}\n"
            f"Чек-лист (приём/передача): ✅ {done}  ⏭ {skipped}  ⏳ {len(pending)} / {len(tasks)}\n"
        )
        if pending:
            text += "\nНе отмечено:\n"
            for t in pending[:12]:
                text += f"  • [{t.phase}] {t.title}\n"
            if len(pending) > 12:
                text += f"  … ещё {len(pending) - 12}\n"
        if a.note:
            text += f"\n📝 Передача: {a.note}"

        await message.answer(text, parse_mode="HTML")



# ─── шаблоны (просмотр) ───────────────────────────────────


@router.message(F.text == "📖 Шаблоны смен")
async def show_templates(message: Message, db_user: User):
    if not db_user or db_user.role != "admin":
        return
    async with async_session() as session:
        result = await session.execute(
            select(ShiftTemplate).order_by(ShiftTemplate.sort_order)
        )
        shifts = result.scalars().all()
    if not shifts:
        return await message.answer(
            "Шаблонов смен пока нет. Добавь первую:",
            reply_markup=template_shifts_kb([]),
        )
    await message.answer(
        "📖 <b>Шаблоны смен</b>\nВыбери смену для редактирования:",
        reply_markup=template_shifts_kb(shifts),
        parse_mode="HTML",
    )


@router.callback_query(F.data == "tpl_list")
async def tpl_list(callback: CallbackQuery, db_user: User):
    if not db_user or db_user.role != "admin":
        return
    async with async_session() as session:
        shifts = (
            await session.execute(select(ShiftTemplate).order_by(ShiftTemplate.sort_order))
        ).scalars().all()
    await callback.message.edit_text(
        "📖 <b>Шаблоны смен</b>\nВыбери смену:",
        reply_markup=template_shifts_kb(shifts),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data == "tpl_close")
async def tpl_close(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text("Закрыто.")
    await callback.message.answer("Админ-панель:", reply_markup=admin_main_kb())
    await callback.answer()


@router.callback_query(F.data.startswith("tpl_shift:"))
async def tpl_shift_view(callback: CallbackQuery, db_user: User):
    if not db_user or db_user.role != "admin":
        return
    shift_id = int(callback.data.split(":")[1])
    async with async_session() as session:
        shift = await session.get(ShiftTemplate, shift_id)
        if not shift:
            return await callback.answer("Не найдено", show_alert=True)
        cnt = (
            await session.execute(
                select(TaskTemplate).where(TaskTemplate.shift_id == shift_id)
            )
        ).scalars().all()
        n_check = sum(1 for x in cnt if x.is_checklist)
        n_rem = len(cnt) - n_check
    await callback.message.edit_text(
        f"📖 <b>{shift.name}</b>\n"
        f"Время: {shift.time_range}\n"
        f"Код: <code>{shift.code}</code>\n"
        f"Пунктов: {len(cnt)} (✅ чек-лист {n_check}, 📌 напоминания {n_rem})",
        reply_markup=template_shift_menu_kb(shift_id),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("tpl_shift_edit:"))
async def tpl_shift_edit_start(callback: CallbackQuery, state: FSMContext, db_user: User):
    if not db_user or db_user.role != "admin":
        return
    shift_id = int(callback.data.split(":")[1])
    await state.set_state(EditShift.waiting_name)
    await state.update_data(shift_id=shift_id)
    await callback.message.answer(
        "Новое название смены:\nИли «❌ Отмена».",
        reply_markup=cancel_reply_kb(),
    )
    await callback.answer()


@router.message(EditShift.waiting_name)
async def tpl_shift_edit_name(message: Message, state: FSMContext):
    if message.text and message.text.strip() == "❌ Отмена":
        await state.clear()
        return await message.answer("Отменено.", reply_markup=admin_main_kb())
    await state.update_data(name=message.text.strip())
    await state.set_state(EditShift.waiting_time)
    await message.answer(
        "Время смены (например 10:00–22:00):\nИли «❌ Отмена».",
        reply_markup=cancel_reply_kb(),
    )


@router.message(EditShift.waiting_time)
async def tpl_shift_edit_time(message: Message, state: FSMContext):
    if message.text and message.text.strip() == "❌ Отмена":
        await state.clear()
        return await message.answer("Отменено.", reply_markup=admin_main_kb())
    data = await state.get_data()
    async with async_session() as session:
        shift = await session.get(ShiftTemplate, data["shift_id"])
        if shift:
            shift.name = data["name"]
            shift.time_range = message.text.strip()
            await session.commit()
            name, tr, sid = shift.name, shift.time_range, shift.id
        else:
            name = tr = None
            sid = data["shift_id"]
    await state.clear()
    if name:
        await message.answer(
            f"✅ Обновлено: <b>{name}</b> ({tr})",
            parse_mode="HTML",
            reply_markup=admin_main_kb(),
        )
        await message.answer(
            f"📖 {name}",
            reply_markup=template_shift_menu_kb(sid),
        )
    else:
        await message.answer("Смена не найдена.", reply_markup=admin_main_kb())


@router.callback_query(F.data.startswith("tpl_shift_del:"))
async def tpl_shift_del(callback: CallbackQuery, db_user: User):
    if not db_user or db_user.role != "admin":
        return
    shift_id = int(callback.data.split(":")[1])
    await callback.message.edit_text(
        "Удалить смену и все её пункты шаблона?\n"
        "(Назначения на дни и уже созданные чек-листы не трогаем.)",
        reply_markup=confirm_delete_kb("shift", shift_id),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("tpl_confirm_del:"))
async def tpl_confirm_del(callback: CallbackQuery, db_user: User):
    if not db_user or db_user.role != "admin":
        return
    _, kind, item_id_s = callback.data.split(":", 2)
    item_id = int(item_id_s)
    async with async_session() as session:
        if kind == "shift":
            shift = await session.get(ShiftTemplate, item_id)
            if shift:
                tasks = (
                    await session.execute(
                        select(TaskTemplate).where(TaskTemplate.shift_id == item_id)
                    )
                ).scalars().all()
                for tsk in tasks:
                    await session.delete(tsk)
                await session.delete(shift)
                await session.commit()
            await callback.message.edit_text("🗑 Смена удалена.")
            shifts = (
                await session.execute(select(ShiftTemplate).order_by(ShiftTemplate.sort_order))
            ).scalars().all()
            await callback.message.answer(
                "📖 Шаблоны смен:",
                reply_markup=template_shifts_kb(shifts),
            )
        elif kind == "task":
            task = await session.get(TaskTemplate, item_id)
            shift_id = task.shift_id if task else None
            if task:
                await session.delete(task)
                await session.commit()
            await callback.message.edit_text("🗑 Пункт удалён.")
            if shift_id:
                tasks = (
                    await session.execute(
                        select(TaskTemplate)
                        .where(TaskTemplate.shift_id == shift_id)
                        .order_by(TaskTemplate.sort_order)
                    )
                ).scalars().all()
                await callback.message.answer(
                    "Пункты смены:",
                    reply_markup=template_tasks_kb(shift_id, tasks),
                )
    await callback.answer()


@router.callback_query(F.data == "tpl_shift_add")
async def tpl_shift_add_start(callback: CallbackQuery, state: FSMContext, db_user: User):
    if not db_user or db_user.role != "admin":
        return
    await state.set_state(AddShift.waiting_name)
    await callback.message.answer(
        "Название новой смены:\nИли «❌ Отмена».",
        reply_markup=cancel_reply_kb(),
    )
    await callback.answer()


@router.message(AddShift.waiting_name)
async def tpl_shift_add_name(message: Message, state: FSMContext):
    if message.text and message.text.strip() == "❌ Отмена":
        await state.clear()
        return await message.answer("Отменено.", reply_markup=admin_main_kb())
    await state.update_data(name=message.text.strip())
    await state.set_state(AddShift.waiting_time)
    await message.answer(
        "Время (например 12:00–20:00):\nИли «❌ Отмена».",
        reply_markup=cancel_reply_kb(),
    )


@router.message(AddShift.waiting_time)
async def tpl_shift_add_time(message: Message, state: FSMContext):
    if message.text and message.text.strip() == "❌ Отмена":
        await state.clear()
        return await message.answer("Отменено.", reply_markup=admin_main_kb())
    await state.update_data(time_range=message.text.strip())
    await state.set_state(AddShift.waiting_code)
    await message.answer(
        "Короткий код латиницей (например shift4), уникальный:\nИли «❌ Отмена».",
        reply_markup=cancel_reply_kb(),
    )


@router.message(AddShift.waiting_code)
async def tpl_shift_add_code(message: Message, state: FSMContext):
    if message.text and message.text.strip() == "❌ Отмена":
        await state.clear()
        return await message.answer("Отменено.", reply_markup=admin_main_kb())
    code = message.text.strip().lower().replace(" ", "_")
    data = await state.get_data()
    async with async_session() as session:
        exists = (
            await session.execute(select(ShiftTemplate).where(ShiftTemplate.code == code))
        ).scalar_one_or_none()
        if exists:
            return await message.answer("Такой код уже есть, введи другой:")
        max_order = (
            await session.execute(select(ShiftTemplate).order_by(ShiftTemplate.sort_order.desc()))
        ).scalars().first()
        order = (max_order.sort_order + 1) if max_order else 1
        shift = ShiftTemplate(
            code=code,
            name=data["name"],
            time_range=data["time_range"],
            sort_order=order,
        )
        session.add(shift)
        await session.commit()
        await session.refresh(shift)
        sid = shift.id
        sname = shift.name
    await state.clear()
    await message.answer(
        f"✅ Смена <b>{sname}</b> создана. Добавь пункты.",
        parse_mode="HTML",
        reply_markup=admin_main_kb(),
    )
    await message.answer(f"📖 {sname}", reply_markup=template_shift_menu_kb(sid))


@router.callback_query(F.data.startswith("tpl_tasks:"))
async def tpl_tasks_list(callback: CallbackQuery, db_user: User):
    if not db_user or db_user.role != "admin":
        return
    shift_id = int(callback.data.split(":")[1])
    async with async_session() as session:
        shift = await session.get(ShiftTemplate, shift_id)
        tasks = (
            await session.execute(
                select(TaskTemplate)
                .where(TaskTemplate.shift_id == shift_id)
                .order_by(TaskTemplate.sort_order, TaskTemplate.id)
            )
        ).scalars().all()
    name = shift.name if shift else "Смена"
    await callback.message.edit_text(
        f"📋 Пункты: <b>{name}</b>\n"
        f"✅ = чек-лист, 📌 = напоминание\n"
        f"Нажми пункт, чтобы изменить:",
        reply_markup=template_tasks_kb(shift_id, tasks),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("tpl_task_add:"))
async def tpl_task_add_start(callback: CallbackQuery, state: FSMContext, db_user: User):
    if not db_user or db_user.role != "admin":
        return
    shift_id = int(callback.data.split(":")[1])
    await state.set_state(AddTaskTpl.waiting_title)
    await state.update_data(shift_id=shift_id)
    await callback.message.answer(
        "Текст пункта:\nИли «❌ Отмена».",
        reply_markup=cancel_reply_kb(),
    )
    await callback.answer()


@router.message(AddTaskTpl.waiting_title)
async def tpl_task_add_title(message: Message, state: FSMContext):
    if message.text and message.text.strip() == "❌ Отмена":
        await state.clear()
        return await message.answer("Отменено.", reply_markup=admin_main_kb())
    await state.update_data(title=message.text.strip())
    await state.set_state(AddTaskTpl.waiting_phase)
    await message.answer(
        "Фаза (например: Приём, В течение смены, Передача, Мойка):\nИли «❌ Отмена».",
        reply_markup=cancel_reply_kb(),
    )


@router.message(AddTaskTpl.waiting_phase)
async def tpl_task_add_phase(message: Message, state: FSMContext):
    if message.text and message.text.strip() == "❌ Отмена":
        await state.clear()
        return await message.answer("Отменено.", reply_markup=admin_main_kb())
    await state.update_data(phase=message.text.strip())
    await state.set_state(AddTaskTpl.waiting_type)
    await message.answer(
        "Тип пункта:",
        reply_markup=task_type_kb(),
    )


@router.callback_query(F.data.startswith("tpl_type:"), AddTaskTpl.waiting_type)
async def tpl_task_add_type(callback: CallbackQuery, state: FSMContext):
    is_checklist = callback.data.split(":")[1] == "checklist"
    data = await state.get_data()
    async with async_session() as session:
        last = (
            await session.execute(
                select(TaskTemplate)
                .where(TaskTemplate.shift_id == data["shift_id"])
                .order_by(TaskTemplate.sort_order.desc())
            )
        ).scalars().first()
        order = (last.sort_order + 10) if last else 10
        task = TaskTemplate(
            shift_id=data["shift_id"],
            phase=data["phase"],
            title=data["title"],
            sort_order=order,
            is_checklist=is_checklist,
            is_active=True,
        )
        session.add(task)
        await session.commit()
        shift_id = data["shift_id"]
        tasks = (
            await session.execute(
                select(TaskTemplate)
                .where(TaskTemplate.shift_id == shift_id)
                .order_by(TaskTemplate.sort_order)
            )
        ).scalars().all()
    await state.clear()
    kind = "чек-лист" if is_checklist else "напоминание"
    await callback.message.edit_text(f"✅ Пункт добавлен ({kind}).")
    await callback.message.answer(
        "Пункты смены:",
        reply_markup=template_tasks_kb(shift_id, tasks),
    )
    await callback.message.answer("Админ-панель:", reply_markup=admin_main_kb())
    await callback.answer()


@router.callback_query(F.data.startswith("tpl_task:"))
async def tpl_task_view(callback: CallbackQuery, db_user: User):
    if not db_user or db_user.role != "admin":
        return
    # avoid clash with tpl_task_add, tpl_task_title, etc.
    parts = callback.data.split(":")
    if len(parts) != 2 or not parts[1].isdigit():
        return
    task_id = int(parts[1])
    async with async_session() as session:
        task = await session.get(TaskTemplate, task_id)
        if not task:
            return await callback.answer("Не найдено", show_alert=True)
        kind = "✅ чек-лист" if task.is_checklist else "📌 напоминание"
        text = (
            f"<b>{task.title}</b>\n"
            f"Фаза: {task.phase}\n"
            f"Тип: {kind}\n"
            f"Порядок: {task.sort_order}"
        )
        kb = template_task_menu_kb(task.id, task.shift_id, task.is_checklist)
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data.startswith("tpl_task_title:"))
async def tpl_task_title_start(callback: CallbackQuery, state: FSMContext):
    task_id = int(callback.data.split(":")[1])
    await state.set_state(EditTaskTpl.waiting_title)
    await state.update_data(task_id=task_id)
    await callback.message.answer(
        "Новый текст пункта:\nИли «❌ Отмена».",
        reply_markup=cancel_reply_kb(),
    )
    await callback.answer()


@router.message(EditTaskTpl.waiting_title)
async def tpl_task_title_save(message: Message, state: FSMContext):
    if message.text and message.text.strip() == "❌ Отмена":
        await state.clear()
        return await message.answer("Отменено.", reply_markup=admin_main_kb())
    data = await state.get_data()
    async with async_session() as session:
        task = await session.get(TaskTemplate, data["task_id"])
        if task:
            task.title = message.text.strip()
            await session.commit()
            sid, tid, chk = task.shift_id, task.id, task.is_checklist
            title = task.title
        else:
            sid = tid = chk = title = None
    await state.clear()
    await message.answer("✅ Текст обновлён.", reply_markup=admin_main_kb())
    if tid:
        await message.answer(
            f"<b>{title}</b>",
            reply_markup=template_task_menu_kb(tid, sid, chk),
            parse_mode="HTML",
        )


@router.callback_query(F.data.startswith("tpl_task_phase:"))
async def tpl_task_phase_start(callback: CallbackQuery, state: FSMContext):
    task_id = int(callback.data.split(":")[1])
    await state.set_state(EditTaskTpl.waiting_phase)
    await state.update_data(task_id=task_id)
    await callback.message.answer(
        "Новая фаза (Приём / В течение смены / Передача / …):\nИли «❌ Отмена».",
        reply_markup=cancel_reply_kb(),
    )
    await callback.answer()


@router.message(EditTaskTpl.waiting_phase)
async def tpl_task_phase_save(message: Message, state: FSMContext):
    if message.text and message.text.strip() == "❌ Отмена":
        await state.clear()
        return await message.answer("Отменено.", reply_markup=admin_main_kb())
    data = await state.get_data()
    async with async_session() as session:
        task = await session.get(TaskTemplate, data["task_id"])
        if task:
            task.phase = message.text.strip()
            await session.commit()
            sid, tid, chk = task.shift_id, task.id, task.is_checklist
            title = task.title
        else:
            sid = tid = chk = title = None
    await state.clear()
    await message.answer("✅ Фаза обновлена.", reply_markup=admin_main_kb())
    if tid:
        await message.answer(
            f"<b>{title}</b>",
            reply_markup=template_task_menu_kb(tid, sid, chk),
            parse_mode="HTML",
        )


@router.callback_query(F.data.startswith("tpl_task_toggle:"))
async def tpl_task_toggle(callback: CallbackQuery, db_user: User):
    if not db_user or db_user.role != "admin":
        return
    task_id = int(callback.data.split(":")[1])
    async with async_session() as session:
        task = await session.get(TaskTemplate, task_id)
        if not task:
            return await callback.answer("Не найдено", show_alert=True)
        task.is_checklist = not task.is_checklist
        await session.commit()
        kind = "✅ чек-лист" if task.is_checklist else "📌 напоминание"
        text = (
            f"<b>{task.title}</b>\n"
            f"Фаза: {task.phase}\n"
            f"Тип: {kind}\n"
            f"Порядок: {task.sort_order}"
        )
        kb = template_task_menu_kb(task.id, task.shift_id, task.is_checklist)
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer("Тип изменён")


@router.callback_query(F.data.startswith("tpl_task_up:"))
@router.callback_query(F.data.startswith("tpl_task_down:"))
async def tpl_task_move(callback: CallbackQuery, db_user: User):
    if not db_user or db_user.role != "admin":
        return
    direction = "up" if callback.data.startswith("tpl_task_up:") else "down"
    task_id = int(callback.data.split(":")[1])
    async with async_session() as session:
        task = await session.get(TaskTemplate, task_id)
        if not task:
            return await callback.answer("Не найдено", show_alert=True)
        tasks = (
            await session.execute(
                select(TaskTemplate)
                .where(TaskTemplate.shift_id == task.shift_id)
                .order_by(TaskTemplate.sort_order, TaskTemplate.id)
            )
        ).scalars().all()
        ids = [x.id for x in tasks]
        try:
            idx = ids.index(task_id)
        except ValueError:
            return await callback.answer("Ошибка", show_alert=True)
        swap_with = idx - 1 if direction == "up" else idx + 1
        if swap_with < 0 or swap_with >= len(tasks):
            return await callback.answer("Уже крайний")
        other = tasks[swap_with]
        task.sort_order, other.sort_order = other.sort_order, task.sort_order
        await session.commit()
        shift_id = task.shift_id
        tasks = (
            await session.execute(
                select(TaskTemplate)
                .where(TaskTemplate.shift_id == shift_id)
                .order_by(TaskTemplate.sort_order, TaskTemplate.id)
            )
        ).scalars().all()
    await callback.message.edit_text(
        "📋 Пункты (порядок обновлён):",
        reply_markup=template_tasks_kb(shift_id, tasks),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("tpl_task_del:"))
async def tpl_task_del(callback: CallbackQuery, db_user: User):
    if not db_user or db_user.role != "admin":
        return
    task_id = int(callback.data.split(":")[1])
    await callback.message.edit_text(
        "Удалить этот пункт из шаблона?",
        reply_markup=confirm_delete_kb("task", task_id),
    )
    await callback.answer()




# ─── своя задача ──────────────────────────────────────────

@router.message(F.text == "📌 Своя задача")
async def custom_task_start(message: Message, state: FSMContext, db_user: User):
    if not db_user or db_user.role != "admin":
        return
    await state.set_state(CustomTask.waiting_title)
    await message.answer(
        "Название задачи (свободный текст):\nИли нажми «❌ Отмена».",
        reply_markup=cancel_reply_kb(),
    )


@router.message(CustomTask.waiting_title)
async def custom_task_title(message: Message, state: FSMContext):
    if message.text and message.text.strip() == "❌ Отмена":
        return await _cancel_message(message, state)
    await state.update_data(title=message.text.strip())
    await state.set_state(CustomTask.waiting_worker)

    async with async_session() as session:
        result = await session.execute(select(User).where(User.role == "worker"))
        workers = result.scalars().all()

    if not workers:
        await state.clear()
        return await message.answer("Нет работников.", reply_markup=admin_main_kb())

    await message.answer(
        "Кому назначить?\nИли «❌ Отмена».",
        reply_markup=worker_pick_kb(workers),
    )



@router.callback_query(F.data.startswith("ct_worker:"), CustomTask.waiting_worker)
async def custom_task_worker(callback: CallbackQuery, state: FSMContext):
    wid = int(callback.data.split(":")[1])
    data = await state.get_data()

    async with async_session() as session:
        # привязываем к сегодняшнему assignment, если есть; иначе создаём «свободную»
        work_day = today()
        result = await session.execute(
            select(ShiftAssignment)
            .where(
                ShiftAssignment.worker_id == wid,
                ShiftAssignment.work_date == work_day,
            )
            .order_by(ShiftAssignment.id.desc())
        )
        assignment = result.scalars().first()

        if not assignment:
            # берём первую смену как fallback или создаём без shift — упростим: без assignment
            # создадим assignment на shift1 если нет
            shift = (
                await session.execute(select(ShiftTemplate).order_by(ShiftTemplate.sort_order))
            ).scalars().first()
            assignment = ShiftAssignment(
                work_date=work_day,
                shift_id=shift.id,
                worker_id=wid,
            )
            session.add(assignment)
            await session.flush()

        task = TaskInstance(
            assignment_id=assignment.id,
            template_id=None,
            worker_id=wid,
            phase="Доп. задача",
            title=data["title"],
            sort_order=9999,
            status="pending",
        )
        session.add(task)
        await session.commit()
        worker = await session.get(User, wid)

    await state.clear()
    await callback.message.edit_text(f"✅ Задача назначена → {worker.full_name}")
    await callback.message.answer("Админ-панель:", reply_markup=admin_main_kb())
    await callback.answer()

    try:
        await callback.bot.send_message(
            worker.telegram_id,
            f"📌 Новая задача от админа:\n<b>{data['title']}</b>\n\nСмотри в «📋 Мой чек-лист»",
            parse_mode="HTML",
        )
    except Exception:
        pass


# ─── отмена ───────────────────────────────────────────────

async def _cancel_message(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Отменено.", reply_markup=admin_main_kb())


@router.message(F.text == "❌ Отмена")
async def cancel_text(message: Message, state: FSMContext, db_user: User):
    """Отмена с reply-кнопки на любом шаге ввода."""
    if not db_user or db_user.role != "admin":
        return
    await _cancel_message(message, state)


@router.callback_query(F.data == "cancel")
async def cancel_handler(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    try:
        await callback.message.edit_text("Отменено.")
    except Exception:
        pass
    await callback.message.answer("Админ-панель:", reply_markup=admin_main_kb())
    await callback.answer()
