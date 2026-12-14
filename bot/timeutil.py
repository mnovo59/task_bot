"""Время бота — всегда Asia/Yekaterinburg (Екатеринбург, UTC+5)."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Yekaterinburg")


def now() -> datetime:
    """Текущие дата и время в Екатеринбурге (aware)."""
    return datetime.now(TZ)


def today() -> date:
    """Сегодняшняя дата по Екатеринбургу."""
    return now().date()


def now_naive() -> datetime:
    """Сейчас в Екатеринбурге без tzinfo — удобно писать в SQLite DateTime."""
    return now().replace(tzinfo=None)
