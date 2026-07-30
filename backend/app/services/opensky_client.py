# backend/app/services/opensky_client.py
import httpx
from app.core.config import settings
from app.core.logging import log

OPENSKY_URL = "https://opensky-network.org/api/states/all"


async def get_live_states(min_lat: float, max_lat: float, min_lon: float, max_lon: float) -> list[dict]:
    """Fetch live aircraft positions inside a bounding box.
    Returns a list of simple dicts, not OpenSky's raw array-of-arrays
    format — we translate it here so nothing downstream has to know
    OpenSky's specific field ordering."""

    params = {
        "lamin": min_lat, "lamax": max_lat,
        "lomin": min_lon, "lomax": max_lon,
    }
    auth = None
    if settings.opensky_username and settings.opensky_password:
        auth = (settings.opensky_username, settings.opensky_password)

    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            resp = await client.get(OPENSKY_URL, params=params, auth=auth)
            resp.raise_for_status()
        except httpx.HTTPError as e:
            log.warning("opensky_fetch_failed", error=str(e))
            return []

    data = resp.json()
    states = data.get("states") or []

    # OpenSky returns each aircraft as a plain array; the index of each
    # value is fixed by their API docs. We turn it into named fields so
    # the rest of our code never has to remember "index 5 is heading."
    result = []
    for s in states:
        if s[6] is None or s[5] is None:  # lat/lon missing — skip, can't plot it
            continue
        result.append({
            "icao24": s[0],
            "callsign": (s[1] or "").strip(),
            "longitude": s[5],
            "latitude": s[6],
            "altitude_m": s[7],
            "velocity_ms": s[9],
            "heading_deg": s[10],
            "on_ground": s[8],
        })
    return result