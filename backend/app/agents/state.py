# backend/app/agents/state.py
from typing import TypedDict, Optional
from app.models.schemas import AgentFinding
from typing import TypedDict, Optional
from app.models.schemas import AgentFinding


class PipelineState(TypedDict):
    flight_id: Optional[str]
    icao_code: str
    weather_finding: Optional[AgentFinding]
    delay_finding: Optional[AgentFinding]
    blocked: bool  # True if a safety hard-block stopped the pipeline


class PipelineState(TypedDict):
    flight_id: Optional[str]
    icao_code: str
    aircraft_id: Optional[str]
    weather_finding: Optional[AgentFinding]
    maintenance_finding: Optional[AgentFinding]
    delay_finding: Optional[AgentFinding]
    blocked: bool