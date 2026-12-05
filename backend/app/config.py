from functools import lru_cache
from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    DATABASE_URL: str = "mysql+pymysql://root:shanmugasm85@localhost/surveyguard"
    SECRET_KEY: str = "surveyguard-dev-secret-key-change-in-prod"
    # LiteLLM + OpenRouter configuration
    LLM_MODEL: str = "openrouter/meta-llama/llama-3.3-8b-instruct:free"
    LLM_API_KEY: str = Field(default="", alias="OPENROUTER_API_KEY")
    LLM_API_BASE: str = "https://openrouter.ai/api/v1"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    CORS_ORIGINS: list[str] = ["http://localhost:5173"]
    # Celery / Redis
    REDIS_URL: str = "redis://localhost:6379/0"
    SYNTHETIC_OLLAMA_URL: str = "http://127.0.0.1:11434"
    SYNTHETIC_MODEL: str = "hf.co/unsloth/gemma-3-4b-it-GGUF:Q4_K_M"
    SYNTHETIC_REQUEST_TIMEOUT: float = Field(default=60, gt=0)
    SYNTHETIC_GENERATION_CONCURRENCY: int = Field(default=1, ge=1)
    SYNTHETIC_MAX_RESPONSES: int = Field(default=100, ge=1)
    SYNTHETIC_PERSONA_INDEX: str = "data/synthetic/personas.sqlite3"
    # Presidio containers (called over HTTP — containers started separately)
    PRESIDIO_ANALYZER_URL: str = "http://localhost:5002"
    PRESIDIO_ANONYMIZER_URL: str = "http://localhost:5001"
    # Root directory for published Parquet analytics files (DuckDB reads these)
    ANALYTICS_DATA_DIR: str = "data/analytics"
    # Celery-backed analytics export: rows claimed per task run / before
    # a stale 'processing' row is reclaimed after a worker crash.
    ANALYTICS_EXPORT_BATCH_SIZE: int = 2000
    ANALYTICS_EXPORT_MAX_ATTEMPTS: int = 5
    ANALYTICS_EXPORT_STALE_MINUTES: int = 10

    model_config = {"env_file": ".env", "populate_by_name": True}


@lru_cache()
def get_settings() -> Settings:
    return Settings()
