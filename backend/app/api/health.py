# backend/app/api/health.py
from fastapi import APIRouter
from datetime import datetime
from datetime import datetime, timezone

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
def health():
    return {
        "status": "ok",
        "time": datetime.now(timezone.utc).isoformat()
    }