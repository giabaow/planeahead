# backend/app/api/agents.py
from fastapi import APIRouter, Depends
from app.auth.dependencies import get_current_user
from app.agents.weather_agent import run_weather_agent
from app.models.schemas import AgentFinding
from app.agents.graph import pipeline_graph

router = APIRouter(prefix="/api/agents", tags=["agents"])


@router.get("/weather/{icao_code}", response_model=AgentFinding)
async def check_weather(icao_code: str, user: dict = Depends(get_current_user)):
    return await run_weather_agent(icao_code.upper())


@router.get("/pipeline/{icao_code}")
async def run_pipeline(
    icao_code: str,
    aircraft_id: str | None = None,
    user: dict = Depends(get_current_user),
):
    result = await pipeline_graph.ainvoke({
        "flight_id": None,
        "icao_code": icao_code.upper(),
        "aircraft_id": aircraft_id,
        "weather_finding": None,
        "maintenance_finding": None,
        "delay_finding": None,
        "blocked": False,
    })
    return {
        "blocked": result["blocked"],
        "weather_finding": result["weather_finding"],
        "maintenance_finding": result.get("maintenance_finding"),
        "delay_finding": result.get("delay_finding"),
    }


