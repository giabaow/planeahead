# backend/app/agents/crew_assignment_agent.py
from sqlmodel import Session, select
from app.services.db import engine
from app.models.db import CrewMember
from app.agents.base.base_agent import reason_to_finding
from app.models.schemas import AgentFinding, SeverityClass, HazardType

SYSTEM_PROMPT = """You are the Crew Assignment Agent. You are given a crew \
member who is at risk of exceeding legal duty-hour limits, and a list of \
available replacement crew members with the same role at the same base \
airport. Recommend the best replacement and explain why in the summary \
field, in plain language a scheduler can quickly evaluate."""


async def run_crew_assignment_agent(
    crew_member_id: str, flight_id: str | None = None
):
    with Session(engine) as session:
        crew = session.exec(
            select(CrewMember).where(CrewMember.id == crew_member_id)
        ).first()
        if crew is None:
            return AgentFinding(
                agent_name="crew_assignment_agent",
                severity_class=SeverityClass.OPERATIONAL,
                summary=f"No crew record found for {crew_member_id}.",
                confidence=0.0,
            ), None

        is_breach = crew.duty_hours_used >= crew.duty_hours_limit

        if not is_breach:
            return AgentFinding(
                agent_name="crew_assignment_agent",
                severity_class=SeverityClass.OPERATIONAL,
                summary=f"{crew.name} is within duty-hour limits ({crew.duty_hours_used}/{crew.duty_hours_limit}h).",
                confidence=1.0,
            ), None

        candidates = session.exec(
            select(CrewMember).where(
                CrewMember.role == crew.role,
                CrewMember.base_airport == crew.base_airport,
                CrewMember.id != crew.id,
                CrewMember.duty_hours_used < CrewMember.duty_hours_limit,
            )
        ).all()

    context_text = (
        f"Crew member at risk: {crew.name} ({crew.role}), "
        f"{crew.duty_hours_used}/{crew.duty_hours_limit} duty hours used — LIMIT BREACHED.\n\n"
        f"Available replacements:\n" +
        "\n".join(f"- {c.name}: {c.duty_hours_used}/{c.duty_hours_limit}h used" for c in candidates)
    )

    finding = await reason_to_finding(
        agent_name="crew_assignment_agent",
        system_prompt=SYSTEM_PROMPT,
        context_text=context_text,
        flight_id=flight_id,
    )

    finding.severity_class = SeverityClass.SAFETY
    finding.hazard_type = HazardType.DUTY_HOUR_BREACH
    finding.hard_block = True

    replacement_id = candidates[0].id if candidates else None
    return finding, replacement_id