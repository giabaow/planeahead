
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.logging import configure_logging, log
from app.core.config import settings
from app.services.db import init_db
from app.api import health, auth, agents, flights, crew

configure_logging()

app = FastAPI(title=settings.app_name)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],  # Vite dev server, Phase 5
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(agents.router)
app.include_router(flights.router)
app.include_router(crew.router)

@app.on_event("startup")
def on_startup():
    init_db()
    log.info("app_started", environment=settings.environment)