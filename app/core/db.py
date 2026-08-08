"""Database engine, session factory and ORM tables.

`DATABASE_URL` selects the backend (Postgres in production); it defaults to a
local SQLite file so the MVP runs with no infrastructure.
"""

from __future__ import annotations

import os
from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from sqlalchemy.pool import StaticPool

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./atithi.db")

_is_sqlite = DATABASE_URL.startswith("sqlite")
_engine_kwargs: dict = {
    "connect_args": {"check_same_thread": False} if _is_sqlite else {},
}
if _is_sqlite and (":memory:" in DATABASE_URL or DATABASE_URL == "sqlite://"):
    # One shared connection, otherwise each session gets an empty database.
    _engine_kwargs["poolclass"] = StaticPool

engine = create_engine(DATABASE_URL, future=True, **_engine_kwargs)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, future=True)


class Base(DeclarativeBase):
    pass


class TicketRow(Base):
    __tablename__ = "tickets"

    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    seq: Mapped[int] = mapped_column(Integer, autoincrement=True, unique=True)
    patient_phone: Mapped[str] = mapped_column(String(24), index=True)
    patient_name: Mapped[str] = mapped_column(String(120))
    room: Mapped[str] = mapped_column(String(32))
    ward: Mapped[str] = mapped_column(String(64))
    message: Mapped[str] = mapped_column(Text)
    intent: Mapped[str] = mapped_column(String(48))
    track: Mapped[str] = mapped_column(String(32))
    department: Mapped[str] = mapped_column(String(32), index=True)
    priority: Mapped[str] = mapped_column(String(16), index=True)
    language: Mapped[str] = mapped_column(String(8))
    status: Mapped[str] = mapped_column(String(16), index=True)
    assignee: Mapped[str] = mapped_column(String(120))
    reply: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    escalated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    escalated_to: Mapped[str | None] = mapped_column(String(120))
    notes: Mapped[str] = mapped_column(Text, default="")


class OutboundRow(Base):
    __tablename__ = "outbound_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    to: Mapped[str] = mapped_column("recipient", String(24), index=True)
    body: Mapped[str] = mapped_column(Text)
    ticket_id: Mapped[str | None] = mapped_column(String(16), index=True)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    provider_sid: Mapped[str | None] = mapped_column(String(64))
    delivery_status: Mapped[str] = mapped_column(String(24), default="logged")


class AuditRow(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    actor: Mapped[str] = mapped_column(String(120), index=True)
    action: Mapped[str] = mapped_column(String(48))
    ticket_id: Mapped[str | None] = mapped_column(String(16), index=True)
    detail: Mapped[str] = mapped_column(Text, default="")


def init_db() -> None:
    Base.metadata.create_all(engine)
