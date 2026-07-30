# backend/app/models/db.py
from datetime import UTC, datetime
from sqlmodel import Field, SQLModel


class User(SQLModel, table=True):
    id: str = Field(primary_key=True)
    email: str = Field(unique=True, index=True)
    password_hash: str
    role: str  # controller | scheduler | duty_manager | admin | viewer
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class Flight(SQLModel, table=True):
    id: str = Field(primary_key=True)
    flight_number: str
    origin: str
    destination: str
    sched_departure: datetime
    sched_arrival: datetime
    status: str = "scheduled"
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class HazardReport(SQLModel, table=True):
    id: str = Field(primary_key=True)
    source_agent: str
    flight_id: str | None = Field(default=None, foreign_key="flight.id")
    aircraft_id: str | None = None
    severity_class: str = "safety"
    hazard_type: str
    description: str
    hard_block: bool = False
    cleared_by: str | None = None
    cleared_at: datetime | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC)
)