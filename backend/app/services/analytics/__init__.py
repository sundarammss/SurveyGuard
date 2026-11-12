"""analytics — SurveyGuard Parquet analytical pipeline package.

Modules:
    export   — MySQL → typed analytical rows → atomically published Parquet
    service  — transactional-outbox claim / retry / checkpoint orchestration
    tasks    — Celery entry points (registered in app.celery_app include list)
    queries  — DuckDB read layer over the published Parquet dataset
"""
