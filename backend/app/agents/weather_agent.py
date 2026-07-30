# backend/app/agents/weather_agent.py
from app.services.weather_client import get_metar
from app.agents.base.base_agent import reason_to_finding
from app.core.safety_thresholds import MIN_VISIBILITY_SM, MAX_WIND_GUST_KT, MIN_CEILING_FT
from app.models.schemas import AgentFinding, SeverityClass, HazardType

SYSTEM_PROMPT = """You are the Weather Agent in an airline operations \
safety system. You are given a real METAR weather observation for an \
airport. Decide whether conditions are within safe operating minima:
- visibility >= 3 statute miles
- wind gusts <= 35 knots
- cloud ceiling >= 1000 feet
If ANY threshold is breached, set severity_class to "safety", hazard_type \
to "below_minima", and hard_block to true. Otherwise set severity_class \
to "operational" and hard_block to false. Always explain your reasoning \
in the summary field in plain, controller-readable language."""


async def run_weather_agent(icao_code: str, flight_id: str | None = None) -> AgentFinding:
    metar = await get_metar(icao_code)

    if metar is None:
        # No data is itself worth flagging — a controller should know
        # the system couldn't verify conditions, not silently assume "fine."
        return AgentFinding(
            agent_name="weather_agent",
            flight_id=flight_id,
            severity_class=SeverityClass.OPERATIONAL,
            summary=f"No METAR data available for {icao_code}.",
            confidence=0.0,
        )

    context_text = (
        f"Airport: {icao_code}\n"
        f"Raw METAR: {metar.get('rawOb', 'n/a')}\n"
        f"Visibility: {metar.get('visib', 'n/a')} statute miles\n"
        f"Wind: {metar.get('wdir', 'n/a')} deg at {metar.get('wspd', 'n/a')} kt, "
        f"gust {metar.get('wgst', 'n/a')} kt\n"
        f"Temperature: {metar.get('temp', 'n/a')} C\n"
    )

    return await reason_to_finding(
        agent_name="weather_agent",
        system_prompt=SYSTEM_PROMPT,
        context_text=context_text,
        flight_id=flight_id,
    )