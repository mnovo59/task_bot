from datetime import datetime

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select

from database.db import async_session
from database.models import Task, User

scheduler = AsyncIOScheduler()


async def check_recurring_tasks(bot):
    now = datetime.now()
    current_time = now.strftime("%H:%M")

    async with async_session() as session:
        result = await session.execute(
            select(Task).where(
                Task.is_recurring == True,
                Task.recurrence_time == current_time
            )
        )
        templates = result.scalars().all()

        for template in templates:
            should_run = False
            if template.recurrence_type == "daily":
                should_run = True
            elif template.recurrence_type == "weekly" and now.weekday() == 0:  # понедельник
                should_run = True
            elif template.recurrence_type == "monthly" and now.day == 1:
                should_run = True

            if not should_run:
                continue

            worker = await session.get(User, template.assigned_to)
            if not worker or not worker.is_on_shift:
                continue

            # Создаём новую задачу
            new_task = Task(
                title=template.title,
                description=template.description,
                created_by=template.created_by,
                assigned_to=template.assigned_to,
                is_recurring=False,
            )
            session.add(new_task)
            await session.commit()
            await session.refresh(new_task)

            try:
                await bot.send_message(
                    worker.telegram_id,
                    f"🔄 Повторяющаяся задача:\n\n"
                    f"<b>{new_task.title}</b>\n"
                    f"{new_task.description or ''}",
                    parse_mode="HTML"
                )
            except Exception:
                pass


def setup_scheduler(bot):
    scheduler.add_job(check_recurring_tasks, "interval", minutes=1, args=[bot])
    scheduler.start()
