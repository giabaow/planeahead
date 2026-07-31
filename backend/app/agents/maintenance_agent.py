# backend/app/agents/maintenance_agent.py
from datetime import date
from sqlmodel import Session, select
from app.services.db import engine
from app.models.db import Aircraft
from app.agents.base.base_agent import reason_to_finding
from app.models.schemas import AgentFinding, SeverityClass, HazardType

SYSTEM_PROMPT = """You are the Maintenance Agent in an airline operations \
safety system. You are given real maintenance record data for an aircraft, \
including whether it is currently overdue for a mandatory check. Write a \
clear, plain-language summary for a controller explaining the situation. \
Do not change the severity classification — it has already been determined \
by the system based on hard maintenance-due-date rules."""


async def run_maintenance_agent(aircraft_id: str) -> AgentFinding:
    with Session(engine) as session:
        aircraft = session.exec(
            select(Aircraft).where(Aircraft.id == aircraft_id)
        ).first()

    if aircraft is None:
        return AgentFinding(
            agent_name="maintenance_agent",
            aircraft_id=aircraft_id,
            severity_class=SeverityClass.OPERATIONAL,
            summary=f"No maintenance record found for aircraft {aircraft_id}.",
            confidence=0.0,
        )

    # Quyet dinh cung bang code - KHONG de LLM tu quyet dinh phan nay.
    is_overdue = aircraft.next_check_due < date.today()
    days_overdue = (date.today() - aircraft.next_check_due).days if is_overdue else 0

    context_text = (
        f"Aircraft: {aircraft.tail_number} ({aircraft.model})\n"
        f"Last check: {aircraft.last_check_date}\n"
        f"Next check due: {aircraft.next_check_due}\n"
        f"Today: {date.today()}\n"
        f"Overdue: {is_overdue} ({days_overdue} days overdue if true)\n"
    )

    finding = await reason_to_finding(
        agent_name="maintenance_agent",
        system_prompt=SYSTEM_PROMPT,
        context_text=context_text,
        aircraft_id=aircraft_id,
    )

    if is_overdue:
        finding.severity_class = SeverityClass.SAFETY
        finding.hazard_type = HazardType.MAINTENANCE_OVERDUE
        finding.hard_block = True
    else:
        finding.severity_class = SeverityClass.OPERATIONAL
        finding.hard_block = False

    return finding