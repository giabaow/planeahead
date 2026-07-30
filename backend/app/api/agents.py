# backend/app/api/agents.py
from fastapi import APIRouter, Depends
from app.auth.dependencies import get_current_user
from app.agents.weather_agent import run_weather_agent
from app.models.schemas import AgentFinding

router = APIRouter(prefix="/api/agents", tags=["agents"])


@router.get("/weather/{icao_code}", response_model=AgentFinding)
async def check_weather(icao_code: str, user: dict = Depends(get_current_user)):
    return await run_weather_agent(icao_code.upper())