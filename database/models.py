from datetime import date, datetime
from typing import Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="worker")  # admin / worker
    zone: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)  # персональная зона
    is_on_shift: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    shift_assignments: Mapped[list["ShiftAssignment"]] = relationship(back_populates="worker")
    tasks: Mapped[list["TaskInstance"]] = relationship(back_populates="worker")


class ShiftTemplate(Base):
    """Шаблон смены: 1-я, 2-я, 3-я."""

    __tablename__ = "shift_templates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)  # shift1 / shift2 / shift3
    name: Mapped[str] = mapped_column(String(100))
    time_range: Mapped[str] = mapped_column(String(50))  # "10:00–22:00"
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    task_templates: Mapped[list["TaskTemplate"]] = relationship(back_populates="shift")
    assignments: Mapped[list["ShiftAssignment"]] = relationship(back_populates="shift_template")


class TaskTemplate(Base):
    """Шаблон пункта чек-листа."""

    __tablename__ = "task_templates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    shift_id: Mapped[int] = mapped_column(ForeignKey("shift_templates.id"))
    phase: Mapped[str] = mapped_column(String(50))  # Приём / В течение смены / ...
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    # True = пункт чек-листа (отмечается); False = напоминание на смену
    is_checklist: Mapped[bool] = mapped_column(Boolean, default=False)
    # Доп. условия (только для 3-й смены)
    weekday: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # 0=пн … 6=вс (среда=2, суббота=5)
    day_of_month: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # 25
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    shift: Mapped["ShiftTemplate"] = relationship(back_populates="task_templates")


class ShiftAssignment(Base):
    """Кто работает на какой смене в конкретный день."""

    __tablename__ = "shift_assignments"
    __table_args__ = (
        UniqueConstraint("work_date", "shift_id", "worker_id", name="uq_shift_day_worker"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    work_date: Mapped[date] = mapped_column(Date, index=True)
    shift_id: Mapped[int] = mapped_column(ForeignKey("shift_templates.id"))
    worker_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # заметка при передаче

    shift_template: Mapped["ShiftTemplate"] = relationship(back_populates="assignments")
    worker: Mapped["User"] = relationship(back_populates="shift_assignments")
    tasks: Mapped[list["TaskInstance"]] = relationship(back_populates="assignment")


class TaskInstance(Base):
    """Конкретный пункт чек-листа, назначенный работнику на день."""

    __tablename__ = "task_instances"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    assignment_id: Mapped[int] = mapped_column(ForeignKey("shift_assignments.id"))
    template_id: Mapped[Optional[int]] = mapped_column(ForeignKey("task_templates.id"), nullable=True)
    worker_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    phase: Mapped[str] = mapped_column(String(50))
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending / completed / skipped
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    assignment: Mapped["ShiftAssignment"] = relationship(back_populates="tasks")
    worker: Mapped["User"] = relationship(back_populates="tasks")
