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
from database.db import init_db
from database.models import User
from scheduler import setup_scheduler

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
        await message.answer("Ты не зарегистрирован в системе. Обратись к администратору.")
        return

    if db_user.role == "admin":
        await message.answer(
            f"Привет, {db_user.full_name}!\nТы вошёл как <b>Администратор</b>.",
            reply_markup=admin_main_kb()
        )
    else:
        await message.answer(
            f"Привет, {db_user.full_name}!\nТы вошёл как <b>Работник</b>.",
            reply_markup=worker_main_kb(db_user.is_on_shift)
        )


async def main():
    await init_db()
    setup_scheduler(bot)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
