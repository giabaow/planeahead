import pytest
from unittest.mock import AsyncMock, patch
from app.agents.graph import route_after_checks
from app.models.schemas import AgentFinding, SeverityClass, HazardType


def _finding(severity, hard_block):
    return AgentFinding(
        agent_name="test",
        severity_class=severity,
        hazard_type=HazardType.BELOW_MINIMA if severity == SeverityClass.SAFETY else None,
        hard_block=hard_block,
        summary="test",
    )


def test_route_blocked_when_weather_hard_block():
    state = {
        "weather_finding": _finding(SeverityClass.SAFETY, True),
        "maintenance_finding": None,
    }
    assert route_after_checks(state) == "blocked"


def test_route_blocked_when_maintenance_hard_block():
    state = {
        "weather_finding": _finding(SeverityClass.OPERATIONAL, False),
        "maintenance_finding": _finding(SeverityClass.SAFETY, True),
    }
    assert route_after_checks(state) == "blocked"


def test_route_continues_when_all_operational():
    state = {
        "weather_finding": _finding(SeverityClass.OPERATIONAL, False),
        "maintenance_finding": _finding(SeverityClass.OPERATIONAL, False),
    }
    assert route_after_checks(state) == "continue"