# SurveyGuard Backend 🛡️

The FastAPI + SQLAlchemy backend for **SurveyGuard**.

Please refer to the main [Project README](../README.md) for full project documentation, features, architecture, and deployment details.

## Interface

- `main:app` is the FastAPI entry point. It mounts the authentication, survey, AI, response, fraud, anonymization, analytics, dataset, collector, and public survey routers. `GET /` returns an API availability message. [main.py:app] [main.py:read_root]
- [Application package](./app/README.md) defines API contracts, persistence, and background jobs.
- [Alembic environment](./alembic/README.md) configures and indexes schema revisions.
- [Operator scripts](./scripts/README.md) support sample data and fraud model evaluation.

## Invariants

- CORS allows credentials and takes its allowed origins from `CORS_ORIGINS`. [main.py:settings] [main.py:app]
- Run `uv run python -m app.schema_upgrade` before starting the API or workers. The idempotent release command creates tables, adds compatibility columns and indexes, and backfills missing collector references on MySQL. [app/schema_upgrade.py:upgrade_schema]

## Side Effects

- Schema changes run explicitly; Compose runs the schema service before API and workers. Add `--register-presidio` to register recognizers. API startup does not change the schema. `/ready` checks database connectivity. [app/schema_upgrade.py:main] [main.py:readiness]

## Dataset privacy

See the [privacy engine guide](app/services/anonymization/README.md) for CSV and Excel profiling, policy configuration, release checks, and the hospital dataset example.

## Verification

From `backend`, run the suite with a temporary database and analytics directory so it can exercise routes and Parquet export without writing to your application data.

```bash
test_dir=$(mktemp -d)
DATABASE_URL="sqlite:///$test_dir/test.sqlite" \
  ANALYTICS_DATA_DIR="$test_dir/analytics" \
  uv run python -m pytest
```

## Quick Start

```bash
uv sync
uv run python -m pytest tests/services/test_dataset_upload.py -v
```

## Synthetic survey responses

From `backend/`, use the existing virtual environment to upgrade the database and index the JSONL files before starting the API and Celery worker.

```bash
.venv/bin/python -m app.schema_upgrade
.venv/bin/python -m app.services.synthetic.personas --source ../Personas
```

The importer reads files line by line, reports malformed rows by filename and line number, and skips unchanged files. It deduplicates normalized persona descriptions across files. Run the same command after updating the source files. Set `SYNTHETIC_PERSONA_INDEX` or pass `--index` to use another location, and give the worker that same path. The default keyword index is `backend/data/synthetic/personas.sqlite3`. It uses SQLite FTS5 because the project has no usable vector index or compatible local embedding model.

Open a survey in the admin portal, select **Synthetic Responses**, enter an audience and count, and click **Generate synthetic responses**. Select an earlier run to reopen it, or bookmark its URL. Completed responses can be previewed and downloaded as synthetic CSV while the run continues. The run preserves the survey definition and selected personas. Completed synthetic interviews stay in dedicated tables with their run and persona identifiers.

| Setting | Default | Purpose |
| --- | --- | --- |
| `SYNTHETIC_MAX_RESPONSES` | `100` | Maximum completed responses requested per run |
| `SYNTHETIC_PERSONA_INDEX` | `data/synthetic/personas.sqlite3` | Worker path to the imported keyword index |
| `SYNTHETIC_OLLAMA_URL` | `http://127.0.0.1:11434` | Ollama endpoint reachable from the worker |
| `SYNTHETIC_MODEL` | `hf.co/unsloth/gemma-3-4b-it-GGUF:Q4_K_M` | Exact installed Ollama model tag |
| `SYNTHETIC_REQUEST_TIMEOUT` | `60` | HTTP request timeout in seconds |
| `SYNTHETIC_GENERATION_CONCURRENCY` | `1` | Inference slots shared by workers using the same Redis |

With Docker Compose, build the index on the host at the default path before starting the worker. Compose mounts that directory read-only in the worker and defaults its Ollama URL to `http://host.docker.internal:11434`. Configure Ollama to listen on an interface reachable from the container, or set `SYNTHETIC_OLLAMA_URL` to an existing reachable service. The worker checks Ollama's installed model list before inference.
