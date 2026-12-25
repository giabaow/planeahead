"""Storage for tracked flights (Phase 1 slice 1).

Database: Neon Postgres (DATABASE_URL from `neon env pull`), or a local SQLite file
when Neon isn't configured. Tables are prefixed pa_ to stay apart from old AeroOps tables.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import BigInteger, Column, DateTime
from sqlmodel import Field, Session, SQLModel, create_engine, select

from app.core.config import settings


class TrackedFlight(SQLModel, table=True):
    __tablename__ = "pa_tracked_flight"

    id: int | None = Field(default=None, primary_key=True)
    # Telegram chat ids go beyond 32-bit integers
    chat_id: int = Field(sa_column=Column(BigInteger, index=True, nullable=False))
    flight_number: str
    flight_date: str                        # local departure date, YYYY-MM-DD
    route: str = ""                         # e.g. "FRA → BER"
    # timestamptz: values stay UTC whatever the database session's timezone is
    sched_dep_utc: datetime = Field(sa_column=Column(DateTime(timezone=True), nullable=False))
    sched_dep_local: str = ""               # "15:45" at the departure airport
    active: bool = Field(default=True, index=True)
    last_checked_at: datetime | None = Field(default=None, sa_column=Column(DateTime(timezone=True)))
    last_delay_min: int | None = None
    notified_delay_min: int | None = None   # delay we last warned about (None = no warning sent)
    notified_cancelled: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC),
                                 sa_column=Column(DateTime(timezone=True), nullable=False))


engine = create_engine(settings.bot_database_url, pool_pre_ping=True)  # Neon closes idle connections


def init() -> None:
    SQLModel.metadata.create_all(engine, tables=[TrackedFlight.__table__])


def session() -> Session:
    return Session(engine, expire_on_commit=False)


def as_utc(dt: datetime) -> datetime:
    """SQLite drops tzinfo; everything we store is UTC."""
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def active_for_chat(s: Session, chat_id: int) -> list[TrackedFlight]:
    return list(s.exec(select(TrackedFlight).where(
        TrackedFlight.chat_id == chat_id, TrackedFlight.active == True  # noqa: E712
    ).order_by(TrackedFlight.sched_dep_utc)))


def all_active(s: Session) -> list[TrackedFlight]:
    return list(s.exec(select(TrackedFlight).where(TrackedFlight.active == True)))  # noqa: E712
