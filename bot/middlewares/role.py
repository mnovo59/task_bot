from typing import Any, Awaitable, Callable, Dict

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject
from sqlalchemy import select

from config import settings
from database.db import async_session
from database.models import User


class RoleMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        user = data.get("event_from_user")
        if not user:
            return await handler(event, data)

        async with async_session() as session:
            result = await session.execute(select(User).where(User.telegram_id == user.id))
            db_user = result.scalar_one_or_none()

            if not db_user:
                # Автоматически создаём админа, если его ID в списке
                if user.id in settings.ADMIN_IDS:
                    db_user = User(
                        telegram_id=user.id,
                        full_name=user.full_name or "Админ",
                        role="admin",
                        is_on_shift=True,
                    )
                    session.add(db_user)
                    await session.commit()
                    await session.refresh(db_user)
                else:
                    data["db_user"] = None
                    return await handler(event, data)

            data["db_user"] = db_user
        return await handler(event, data)
