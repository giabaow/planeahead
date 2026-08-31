import pytest
from unittest.mock import patch, AsyncMock
from app.agents.crew_assignment_agent import run_crew_assignment_agent
from app.models.schemas import SeverityClass, HazardType


class FakeCrew:
    def __init__(self, used, limit, role="captain", base="KJFK", id_="c1"):
        self.id = id_
        self.name = "Test Pilot"
        self.role = role
        self.base_airport = base
        self.duty_hours_used = used
        self.duty_hours_limit = limit


@pytest.mark.asyncio
async def test_breach_triggers_hard_block_and_finds_replacement():
    breached = FakeCrew(used=102, limit=100)
    replacement = FakeCrew(used=40, limit=100, id_="c2")

    with patch("app.agents.crew_assignment_agent.Session") as mock_session_cls:
        mock_session = mock_session_cls.return_value.__enter__.return_value
        mock_session.exec.return_value.first.return_value = breached
        mock_session.exec.return_value.all.return_value = [replacement]

        with patch(
            "app.agents.crew_assignment_agent.reason_to_finding",
            new=AsyncMock(return_value=_fake_finding()),
        ):
            finding, replacement_id = await run_crew_assignment_agent("c1")

    assert finding.severity_class == SeverityClass.SAFETY
    assert finding.hazard_type == HazardType.DUTY_HOUR_BREACH
    assert finding.hard_block is True
    assert replacement_id == "c2"


@pytest.mark.asyncio
async def test_no_breach_returns_operational_with_no_replacement():
    ok_crew = FakeCrew(used=40, limit=100)

    with patch("app.agents.crew_assignment_agent.Session") as mock_session_cls:
        mock_session = mock_session_cls.return_value.__enter__.return_value
        mock_session.exec.return_value.first.return_value = ok_crew

        finding, replacement_id = await run_crew_assignment_agent("c1")

    assert finding.severity_class == SeverityClass.OPERATIONAL
    assert replacement_id is None


def _fake_finding():
    from app.models.schemas import AgentFinding
    return AgentFinding(
        agent_name="crew_assignment_agent",
        severity_class=SeverityClass.OPERATIONAL,
        summary="fake summary",
    )