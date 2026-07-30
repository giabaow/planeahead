# backend/app/services/db.py
from sqlmodel import create_engine, Session
from app.core.config import settings

engine = create_engine(settings.database_url, echo=(settings.environment == "development"))


def get_session():
    with Session(engine) as session:
        yield session


def init_db() -> None:
    from sqlmodel import SQLModel
    SQLModel.metadata.create_all(engine)