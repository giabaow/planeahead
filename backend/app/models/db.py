# backend/app/models/db.py
from datetime import UTC, datetime
from sqlmodel import Field, SQLModel
from datetime import date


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

class Aircraft(SQLModel, table=True):
    id: str = Field(primary_key=True)  # dùng icao24 làm id luôn, cho đơn giản
    tail_number: str
    model: str
    last_check_date: date
    next_check_due: date
    status: str = "airworthy"  # airworthy | overdue | grounde

class CrewMember(SQLModel, table=True):
    id: str = Field(primary_key=True)
    name: str
    role: str
    base_airport: str
    duty_hours_used: float = 0.0
    duty_hours_limit: float = 100.0


class CrewReassignmentProposal(SQLModel, table=True):
    id: str = Field(primary_key=True)
    flight_id: str | None = None
    aircraft_id: str | None = None
    proposed_by_agent: str = "crew_assignment_agent"
    crew_member_id: str
    reason: str
    status: str = "pending"
    approved_by: str | None = None
    decided_at: datetime | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

class DailyOpsSummary(SQLModel, table=True):
    id: str = Field(primary_key=True)
    report_date: date
    source_agent: str
    hazard_type: str
    count: int
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))