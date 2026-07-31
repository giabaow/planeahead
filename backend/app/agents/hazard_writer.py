# backend/app/agents/hazard_writer.py
import uuid
from datetime import datetime
from sqlmodel import Session
from app.services.db import engine
from app.models.db import HazardReport
from app.models.schemas import AgentFinding


def write_hazard_report(finding: AgentFinding) -> None:
    """Ghi 1 finding co severity_class=safety vao bang hazard_reports.
    Day la noi Section A.5 (Phase 0 Addendum) tro thanh code that."""
    with Session(engine) as session:
        report = HazardReport(
            id=str(uuid.uuid4()),
            source_agent=finding.agent_name,
            flight_id=finding.flight_id,
            aircraft_id=finding.aircraft_id,
            severity_class=finding.severity_class.value,
            hazard_type=finding.hazard_type.value if finding.hazard_type else "unknown",
            description=finding.summary,
            hard_block=finding.hard_block,
            created_at=datetime.utcnow(),
        )
        session.add(report)
        session.commit()