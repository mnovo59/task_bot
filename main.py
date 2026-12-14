import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import CommandStart
from aiogram.types import Message

from bot.handlers import admin, worker
from bot.keyboards.admin_kb import admin_main_kb
from bot.keyboards.worker_kb import worker_main_kb
from bot.middlewares.role import RoleMiddleware
from config import settings
from data.seed_tasks import seed_if_needed
from database.db import init_db
from database.models import User

logging.basicConfig(level=logging.INFO)

bot = Bot(token=settings.BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()

dp.message.middleware(RoleMiddleware())
dp.callback_query.middleware(RoleMiddleware())

dp.include_router(admin.router)
dp.include_router(worker.router)


@dp.message(CommandStart())
async def cmd_start(message: Message, db_user: User | None):
    if not db_user:
        await message.answer(
            "Ты не зарегистрирован в системе.\n"
            "Обратись к администратору — он добавит тебя по Telegram ID."
        )
        return

    if db_user.role == "admin":
        await message.answer(
            f"Привет, {db_user.full_name}!\n"
            f"Ты вошёл как <b>Администратор</b>.\n\n"
            f"Главное: <b>📅 Назначить смену</b> — день, смена, работники.\n"
            f"Чек-лист создаётся только на приёмку и передачу,\n"
            f"остальное работники видят как напоминания.",
            reply_markup=admin_main_kb(),
        )
    else:
        zone = f"\nЗона: <b>{db_user.zone}</b>" if db_user.zone else ""
        await message.answer(
            f"Привет, {db_user.full_name}!{zone}\n"
            f"Ты вошёл как <b>Работник</b>.\n\n"
            f"• <b>📋 Чек-лист смены</b> — приёмка и передача (отмечай)\n"
            f"• <b>📌 Напоминания</b> — что держать в голове в течение смены\n"
            f"• <b>📝 Передача смены</b> — заметка следующей смене",
            reply_markup=worker_main_kb(),
        )


async def main():
    await init_db()
    await seed_if_needed()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
