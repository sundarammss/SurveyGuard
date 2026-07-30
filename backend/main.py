from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
from sqlalchemy import text

from app.config import get_settings
from app.database import engine, Base
from app.routers import auth, surveys, ai, responses, fraud, anonymization, analytics, datasets


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Create all tables on startup (prototype convenience)
    Base.metadata.create_all(bind=engine)

    # -----------------------------------------------------------------------
    # Safe schema migration: add dataset_row_id to anonymized_responses.
    # create_all() only creates new tables — it won't ALTER existing ones.
    # This block is idempotent (safe to run on every restart).
    # -----------------------------------------------------------------------
    try:
        with engine.connect() as conn:
            # 1. Add the column if it doesn't exist yet
            conn.execute(text(
                "ALTER TABLE anonymized_responses "
                "ADD COLUMN IF NOT EXISTS dataset_row_id INT NULL"
            ))
            # 2. Add the unique index if it doesn't exist yet
            # MySQL: CREATE INDEX ... IF NOT EXISTS is not supported before 8.0.34,
            # so we use a conditional INSERT into information_schema as a guard.
            result = conn.execute(text(
                "SELECT COUNT(*) FROM information_schema.TABLE_CONSTRAINTS "
                "WHERE TABLE_SCHEMA = DATABASE() "
                "AND TABLE_NAME = 'anonymized_responses' "
                "AND CONSTRAINT_NAME = 'uq_run_dataset_row'"
            ))
            if result.scalar() == 0:
                conn.execute(text(
                    "ALTER TABLE anonymized_responses "
                    "ADD CONSTRAINT uq_run_dataset_row UNIQUE (run_id, dataset_row_id)"
                ))
            # 3. Add a plain index on dataset_row_id for fast look-ups
            result2 = conn.execute(text(
                "SELECT COUNT(*) FROM information_schema.STATISTICS "
                "WHERE TABLE_SCHEMA = DATABASE() "
                "AND TABLE_NAME = 'anonymized_responses' "
                "AND INDEX_NAME = 'ix_anonymized_responses_dataset_row_id'"
            ))
            if result2.scalar() == 0:
                conn.execute(text(
                    "CREATE INDEX ix_anonymized_responses_dataset_row_id "
                    "ON anonymized_responses (dataset_row_id)"
                ))

            # -----------------------------------------------------------------------
            # Paradata migration for responses table
            # -----------------------------------------------------------------------
            paradata_cols = [
                ("gps_start_lat", "FLOAT NULL"),
                ("gps_start_lng", "FLOAT NULL"),
                ("gps_end_lat", "FLOAT NULL"),
                ("gps_end_lng", "FLOAT NULL"),
                ("gps_available", "BOOLEAN NOT NULL DEFAULT FALSE"),
                ("total_duration_ms", "INT NULL"),
                ("question_timings_json", "TEXT NULL"),
            ]
            for col_name, col_type in paradata_cols:
                conn.execute(text(
                    f"ALTER TABLE responses ADD COLUMN IF NOT EXISTS {col_name} {col_type}"
                ))

            conn.commit()
    except Exception as exc:
        import logging
        logging.getLogger(__name__).warning(
            "Schema migration for dataset_row_id skipped or failed: %s", exc
        )

    # Register custom Presidio recognizers once at startup.
    # Failure is non-fatal: the India-specific regex pass in pii_engine.py
    # still catches these patterns even without Presidio recognising them.
    from app.services.anonymization.pii_engine import register_custom_presidio_recognizers
    register_custom_presidio_recognizers()

    yield


app = FastAPI(title="SurveyGuard API", lifespan=lifespan)

settings = get_settings()

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(surveys.router)
app.include_router(ai.router)
app.include_router(responses.router)
app.include_router(fraud.router)
app.include_router(anonymization.router)
app.include_router(analytics.router)
app.include_router(datasets.router)
app.include_router(datasets.alias_router)

@app.get("/")
def read_root():
    return {"message": "SurveyGuard API is running"}

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
