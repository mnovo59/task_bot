from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from database.models import Base

engine = create_async_engine("sqlite+aiosqlite:///tasks.db", echo=False)
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        try:
            await conn.execute(
                text("ALTER TABLE task_templates ADD COLUMN is_checklist BOOLEAN DEFAULT 0")
            )
            await conn.execute(
                text(
                    """
                    UPDATE task_templates
                    SET is_checklist = 1
                    WHERE phase IN ('Приём', 'Передача', 'Финал и передача')
                    """
                )
            )
        except Exception:
            pass
