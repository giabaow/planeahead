# backend/app/agents/crew_proposal_writer.py
import uuid
from sqlmodel import Session
from app.services.db import engine
from app.models.db import CrewReassignmentProposal


def write_crew_proposal(
    crew_member_id: str, replacement_id: str, reason: str,
    flight_id: str | None = None, aircraft_id: str | None = None,
) -> str:
    proposal_id = str(uuid.uuid4())
    with Session(engine) as session:
        proposal = CrewReassignmentProposal(
            id=proposal_id,
            flight_id=flight_id,
            aircraft_id=aircraft_id,
            crew_member_id=replacement_id,
            reason=reason,
            status="pending",
        )
        session.add(proposal)
        session.commit()
    return proposal_id