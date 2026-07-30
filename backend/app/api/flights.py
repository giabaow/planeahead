# backend/app/api/flights.py
from fastapi import APIRouter, Depends, Query
from sqlmodel import Session, select
from app.auth.dependencies import get_current_user
from app.services.db import get_session
from app.services.opensky_client import get_live_states
from app.models.db import HazardReport

router = APIRouter(prefix="/api/flights", tags=["flights"])


@router.get("/live")
async def live_flights(
    min_lat: float = Query(45.0),
    max_lat: float = Query(55.0),
    min_lon: float = Query(10.0),
    max_lon: float = Query(25.0),
    user: dict = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    states = await get_live_states(min_lat, max_lat, min_lon, max_lon)

    # Which aircraft currently have an open safety hazard? One query,
    # then a fast in-memory lookup — much cheaper than one DB query per aircraft.
    hazards = session.exec(
        select(HazardReport.aircraft_id).where(HazardReport.cleared_at.is_(None))
    ).all()
    hazard_aircraft_ids = set(hazards)

    for s in states:
        s["has_open_hazard"] = s["icao24"] in hazard_aircraft_ids

    return {"count": len(states), "aircraft": states}