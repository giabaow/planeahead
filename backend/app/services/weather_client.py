# backend/app/services/weather_client.py
import httpx
from app.core.config import settings


async def get_metar(icao_code: str) -> dict | None:
    """Fetch the current METAR (raw weather observation) for an airport.
    Returns None if the airport code is invalid or the API has no data —
    we handle that gracefully rather than crashing the agent."""
    url = f"{settings.aviation_weather_base_url}/metar"
    params = {"ids": icao_code, "format": "json"}
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(url, params=params)
        response.raise_for_status()
        data = response.json()
        return data[0] if data else None