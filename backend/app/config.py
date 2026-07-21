from functools import lru_cache
from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    DATABASE_URL: str = "mysql+pymysql://root:shanmugasm85@localhost/surveyguard"
    SECRET_KEY: str = "surveyguard-dev-secret-key-change-in-prod"
    LLM_MODEL: str = "gemini/gemini-2.0-flash"
    LLM_API_KEY: str = Field(default="", alias="GEMINI_API_KEY")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    CORS_ORIGINS: list[str] = ["http://localhost:5173"]
    # Celery / Redis
    REDIS_URL: str = "redis://localhost:6379/0"
    # Presidio containers (called over HTTP — containers started separately)
    PRESIDIO_ANALYZER_URL: str = "http://localhost:5002"
    PRESIDIO_ANONYMIZER_URL: str = "http://localhost:5001"

    model_config = {"env_file": ".env", "populate_by_name": True}


@lru_cache()
def get_settings() -> Settings:
    return Settings()
