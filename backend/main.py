from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
from sqlalchemy import text

from app.config import get_settings
from app.database import engine, Base
from app.routers import auth, surveys, ai, responses, fraud, anonymization, analytics, datasets
from app.routers import collectors as collectors_router
from app.routers import public_survey as public_survey_router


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
            def _add_col_if_missing(table: str, column: str, col_type: str):
                res = conn.execute(text(
                    "SELECT COUNT(*) FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA = DATABASE() "
                    "AND TABLE_NAME = :tbl AND COLUMN_NAME = :col"
                ), {"tbl": table, "col": column})
                if res.scalar() == 0:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {col_type}"))

            # 1. Add dataset_row_id to anonymized_responses if missing
            _add_col_if_missing("anonymized_responses", "dataset_row_id", "INT NULL")

            # 2. Add the unique index if it doesn't exist yet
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
                _add_col_if_missing("responses", col_name, col_type)

            # ------------------------------------------------------------------
            # Collector schema migration
            # ------------------------------------------------------------------
            # 1. Create survey_collectors table if absent
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS survey_collectors (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    survey_id INT NOT NULL,
                    collector_type VARCHAR(50) NOT NULL,
                    status VARCHAR(50) NOT NULL DEFAULT 'active',
                    public_token VARCHAR(128) NULL,
                    response_limit INT NULL,
                    expires_at DATETIME NULL,
                    created_at DATETIME NOT NULL,
                    created_by INT NOT NULL,
                    UNIQUE KEY uq_collector_token (public_token),
                    INDEX ix_collector_survey (survey_id),
                    FOREIGN KEY (survey_id) REFERENCES surveys(id),
                    FOREIGN KEY (created_by) REFERENCES users(id)
                )
            """))

            # 2. Add collector_id + respondent_session_id to responses if absent
            _add_col_if_missing("responses", "collector_id", "INT NULL")
            _add_col_if_missing("responses", "respondent_session_id", "VARCHAR(255) NULL")

            # 3. Make enumerator_id nullable (idempotent check)
            enum_nullable = conn.execute(text(
                "SELECT IS_NULLABLE FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA = DATABASE() "
                "AND TABLE_NAME = 'responses' AND COLUMN_NAME = 'enumerator_id'"
            )).scalar()
            if enum_nullable == "NO":
                conn.execute(text("ALTER TABLE responses MODIFY COLUMN enumerator_id INT NULL"))

            # ------------------------------------------------------------------
            # Data backfill: create one 'enumerator_app' collector per survey
            # that already has responses, then point those responses at it.
            # Only runs for rows where collector_id IS NULL (idempotent).
            # ------------------------------------------------------------------
            survey_rows = conn.execute(text(
                "SELECT DISTINCT survey_id FROM responses WHERE collector_id IS NULL"
            )).fetchall()

            for row in survey_rows:
                sid = row[0]
                creator_row = conn.execute(text(
                    "SELECT created_by FROM surveys WHERE id = :sid"
                ), {"sid": sid}).fetchone()
                if not creator_row:
                    continue
                created_by_id = creator_row[0]

                existing_coll = conn.execute(text(
                    "SELECT id FROM survey_collectors "
                    "WHERE survey_id = :sid AND collector_type = 'enumerator_app' LIMIT 1"
                ), {"sid": sid}).fetchone()

                if existing_coll:
                    coll_id = existing_coll[0]
                else:
                    conn.execute(text(
                        "INSERT INTO survey_collectors "
                        "(survey_id, collector_type, status, created_at, created_by) "
                        "VALUES (:sid, 'enumerator_app', 'active', NOW(), :cb)"
                    ), {"sid": sid, "cb": created_by_id})
                    coll_id = conn.execute(text("SELECT LAST_INSERT_ID()")).scalar()

                conn.execute(text(
                    "UPDATE responses SET collector_id = :coll_id "
                    "WHERE survey_id = :sid AND collector_id IS NULL"
                ), {"coll_id": coll_id, "sid": sid})

            conn.commit()
    except Exception as exc:
        import logging
        logging.getLogger(__name__).exception(
            "Schema migration failed: %s", exc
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
app.include_router(collectors_router.router)
app.include_router(public_survey_router.router)

@app.get("/")
def read_root():
    return {"message": "SurveyGuard API is running"}

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
