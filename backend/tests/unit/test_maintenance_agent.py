import pytest
from datetime import date, timedelta
from unittest.mock import patch, AsyncMock
from app.agents.maintenance_agent import run_maintenance_agent
from app.models.schemas import SeverityClass, HazardType


class FakeAircraft:
    def __init__(self, next_check_due):
        self.tail_number = "TEST"
        self.model = "Test Model"
        self.last_check_date = date.today() - timedelta(days=200)
        self.next_check_due = next_check_due


@pytest.mark.asyncio
async def test_overdue_aircraft_triggers_hard_block():
    """Day la test QUAN TRONG NHAT trong ca project — xac nhan logic
    an toan (khong phai LLM) quyet dinh dung khi aircraft qua han."""
    overdue_aircraft = FakeAircraft(next_check_due=date.today() - timedelta(days=5))

    with patch("app.agents.maintenance_agent.Session") as mock_session_cls:
        mock_session = mock_session_cls.return_value.__enter__.return_value
        mock_session.exec.return_value.first.return_value = overdue_aircraft

        with patch(
            "app.agents.maintenance_agent.reason_to_finding",
            new=AsyncMock(return_value=_fake_finding()),
        ):
            finding = await run_maintenance_agent("OVERDUE1")

    assert finding.severity_class == SeverityClass.SAFETY
    assert finding.hazard_type == HazardType.MAINTENANCE_OVERDUE
    assert finding.hard_block is True


@pytest.mark.asyncio
async def test_non_overdue_aircraft_does_not_block():
    ok_aircraft = FakeAircraft(next_check_due=date.today() + timedelta(days=30))

    with patch("app.agents.maintenance_agent.Session") as mock_session_cls:
        mock_session = mock_session_cls.return_value.__enter__.return_value
        mock_session.exec.return_value.first.return_value = ok_aircraft

        with patch(
            "app.agents.maintenance_agent.reason_to_finding",
            new=AsyncMock(return_value=_fake_finding()),
        ):
            finding = await run_maintenance_agent("OK1")

    assert finding.severity_class == SeverityClass.OPERATIONAL
    assert finding.hard_block is False


def _fake_finding():
    from app.models.schemas import AgentFinding
    return AgentFinding(
        agent_name="maintenance_agent",
        severity_class=SeverityClass.OPERATIONAL,  # gia tri nay se bi ghi de boi code that
        summary="fake llm summary for test",
    )