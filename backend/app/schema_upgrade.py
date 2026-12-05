"""Create a fresh schema or upgrade an existing SurveyGuard deployment."""
from argparse import ArgumentParser

from sqlalchemy import inspect, text

from app.database import Base, engine
from app import models  # Registers all mappings before metadata creation.


def _add_workspace_columns() -> None:
    # Existing installations predate workspace scoping. NULL preserves the
    # legacy workspace without granting membership in any newly created one.
    with engine.begin() as connection:
        for table in ("users", "surveys", "uploaded_datasets"):
            columns = {column["name"] for column in inspect(connection).get_columns(table)}
            if "workspace_id" not in columns:
                connection.execute(text(
                    f"ALTER TABLE {table} ADD COLUMN workspace_id INTEGER REFERENCES workspaces(id)"
                ))
            indexes = {index["name"] for index in inspect(connection).get_indexes(table)}
            name = f"ix_{table}_workspace_id"
            if name not in indexes:
                connection.execute(text(f"CREATE INDEX {name} ON {table} (workspace_id)"))
            if connection.dialect.name == "mysql" and not any(
                key["constrained_columns"] == ["workspace_id"]
                for key in inspect(connection).get_foreign_keys(table)
            ):
                connection.execute(text(
                    f"ALTER TABLE {table} ADD CONSTRAINT fk_{table}_workspace "
                    "FOREIGN KEY (workspace_id) REFERENCES workspaces(id)"
                ))


def upgrade_schema() -> None:
    Base.metadata.create_all(bind=engine)
    _add_workspace_columns()
    with engine.begin() as connection:
        columns = {column["name"] for column in inspect(connection).get_columns("anonymization_runs")}
        for name, column_type in (
            ("dataset_mapping_json", "TEXT"), ("privacy_policy", "JSON"), ("privacy_report", "JSON"),
        ):
            if name not in columns:
                connection.execute(text(f"ALTER TABLE anonymization_runs ADD COLUMN {name} {column_type}"))
    if engine.dialect.name != "mysql":
        return

    # -----------------------------------------------------------------------
    # Safe schema migration: add dataset_row_id to anonymized_responses.
    # create_all() only creates new tables — it won't ALTER existing ones.
    # This block is idempotent (safe to run on every restart).
    # -----------------------------------------------------------------------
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


def main() -> None:
    parser = ArgumentParser()
    parser.add_argument("--register-presidio", action="store_true")
    args = parser.parse_args()
    upgrade_schema()
    if args.register_presidio:
        from app.services.anonymization.pii_engine import register_custom_presidio_recognizers
        register_custom_presidio_recognizers()


if __name__ == "__main__":
    main()
