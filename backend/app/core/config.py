# backend/app/core/config.py
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # extra="ignore": .env is shared with tools like `neon env pull` that add their own variables
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "AeroOps AI"
    environment: str = "development"  # development | production
    log_level: str = "INFO"

    # Auth
    jwt_secret: str = "CHANGE_ME_IN_ENV"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60

    # Database
    database_url: str = "postgresql+psycopg://aeroops:aeroops@localhost:5432/aeroops"

    # External APIs
    opensky_username: str | None = None
    opensky_password: str | None = None
    aviation_weather_base_url: str = "https://aviationweather.gov/api/data"

    # Flight data APIs (Phase 0 comparison; see scripts/compare_flight_apis.py)
    aerodatabox_api_key: str | None = None
    aerodatabox_host: str = "aerodatabox.p.rapidapi.com"
    aviationstack_api_key: str | None = None
    aviationstack_base_url: str = "https://api.aviationstack.com/v1"

    # Telegram bot (@PlaneAheadBot), token from @BotFather
    telegram_bot_token: str | None = None

    # PlaneAhead bot storage. Unset: use DATABASE_URL (written by `neon init` / `neon env pull`).
    planeahead_database_url: str | None = None

    @property
    def bot_database_url(self) -> str:
        """SQLAlchemy URL for the bot: explicit setting, else Neon's DATABASE_URL, else local SQLite."""
        url = self.planeahead_database_url or self.database_url
        if "localhost" in url and not self.planeahead_database_url:
            return "sqlite:///./planeahead_dev.db"  # no Neon configured: local file
        for prefix in ("postgresql://", "postgres://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix):]
        return url

    # LLM
    #anthropic_api_key: str | None = None
    #llm_model: str = "claude-sonnet-4-6"
    
    google_api_key: str | None = None
    llm_model: str = "gemini-3.1-flash-lite"


settings = Settings()