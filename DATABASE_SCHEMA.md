# SurveyGuard Database Schema

This document describes the database model used by SurveyGuard. The schema is
implemented with SQLAlchemy in `backend/app/models/` and is created or evolved
by:

- `Base.metadata.create_all()` during application startup (prototype
  convenience for missing tables).
- Alembic migrations in `backend/alembic/versions/`.
- Idempotent startup migrations in `backend/main.py` for fields added after
  the original schema.

The production configuration is intended for MySQL-compatible databases. Tests
replace the configured engine with an in-memory SQLite database.

## 1. Schema at a glance

SurveyGuard stores four related kinds of data:

1. **Identity and survey definition**: users, surveys, questions, and branch
   rules.
2. **Collection and submitted data**: collectors, responses, and answers.
3. **Fraud analysis**: one fraud score for each response.
4. **Anonymization**: asynchronous runs and their anonymized outputs, either
   from survey responses or uploaded external datasets.

```mermaid
erDiagram
    USERS ||--o{ SURVEYS : creates
    USERS ||--o{ SURVEY_COLLECTORS : creates
    USERS ||--o{ RESPONSES : submits
    USERS ||--o{ UPLOADED_DATASETS : uploads
    USERS ||--o{ ANONYMIZATION_RUNS : starts

    SURVEYS ||--o{ QUESTIONS : contains
    SURVEYS ||--o{ BRANCH_RULES : defines
    SURVEYS ||--o{ SURVEY_COLLECTORS : exposes
    SURVEYS ||--o{ RESPONSES : receives

    QUESTIONS ||--o{ ANSWERS : answered_by
    RESPONSES ||--o{ ANSWERS : contains
    RESPONSES ||--o| FRAUD_SCORES : scored_as
    RESPONSES ||--o| ANONYMIZED_RECORDS : summarized_as
    SURVEY_COLLECTORS ||--o{ RESPONSES : collects

    UPLOADED_DATASETS ||--o{ UPLOADED_DATASET_ROWS : contains
    UPLOADED_DATASETS ||--o{ DATASET_COLUMN_MAPPINGS : maps
    UPLOADED_DATASETS ||--o{ ANONYMIZATION_RUNS : source
    ANONYMIZATION_RUNS ||--o{ ANONYMIZED_RESPONSES : produces
    RESPONSES ||--o{ ANONYMIZED_RESPONSES : source
```

`ANONYMIZED_RESPONSES` can also refer to an uploaded dataset row. That
relationship is intentionally represented by a plain integer rather than a
database foreign key; see [Anonymization storage](#8-anonymization-storage).

## 2. Common column conventions

- Integer primary keys are auto-incrementing.
- `created_at`, `submitted_at`, and run timestamps are stored as
  `DateTime`. Application-created timestamps use UTC.
- Nullable columns represent optional collection metadata, legacy records, or
  fields that are only applicable to one source type.
- SQLAlchemy `Text` columns containing JSON are serialized JSON strings.
  SQLAlchemy `JSON` columns are used for uploaded dataset metadata and raw
  rows.
- Status and type fields are strings rather than database enums. Their
  accepted values are enforced by application logic.

## 3. Identity and survey-definition tables

### `users`

Stores authenticated people who create surveys, submit enumerator responses,
upload datasets, or start anonymization jobs.

| Column | Type | Null | Description |
|---|---|---:|---|
| `id` | `INTEGER` PK | No | User identifier. |
| `name` | `VARCHAR(255)` | No | Display name. |
| `email` | `VARCHAR(255)` unique, indexed | No | Login identity. |
| `password_hash` | `VARCHAR(255)` | No | Password hash; plaintext passwords are not stored. |
| `role` | `VARCHAR(50)` | No | Role such as `admin`, `organization`, or `enumerator`. The seed data includes all three roles. |

### `surveys`

Stores the reusable survey definition and its owner.

| Column | Type | Null | Description |
|---|---|---:|---|
| `id` | `INTEGER` PK | No | Survey identifier. |
| `title` | `VARCHAR(255)` | No | Survey title. |
| `description` | `TEXT` | Yes | Optional survey description. |
| `created_by` | `INTEGER` FK → `users.id` | No | User who created the survey. |
| `created_at` | `DATETIME` | Yes | Creation timestamp. |
| `is_active` | `BOOLEAN` | Yes | Whether the survey is active; defaults to `true`. |

Deleting a survey through the ORM cascades to its questions, branch rules,
responses, and collectors.

### `questions`

Stores the ordered questions belonging to a survey.

| Column | Type | Null | Description |
|---|---|---:|---|
| `id` | `INTEGER` PK | No | Question identifier. |
| `survey_id` | `INTEGER` FK → `surveys.id` | No | Owning survey. |
| `text` | `TEXT` | No | Question text. |
| `type` | `VARCHAR(50)` | No | `single_select`, `multi_select`, or `free_text`. |
| `options_json` | `TEXT` | Yes | JSON-encoded options for choice questions. |
| `order` | `INTEGER` | No | Display order within the survey; defaults to `0`. |
| `ai_generated` | `BOOLEAN` | Yes | Marks questions produced by the AI workflow. |
| `validation_status` | `VARCHAR(50)` | Yes | Typically `pending`, `valid`, or `invalid`. |

Questions are returned in `order` through the ORM relationship.

### `branch_rules`

Represents conditional navigation from one question to another.

| Column | Type | Null | Description |
|---|---|---:|---|
| `id` | `INTEGER` PK | No | Rule identifier. |
| `survey_id` | `INTEGER` FK → `surveys.id` | No | Survey containing the rule. |
| `from_question_id` | `INTEGER` FK → `questions.id` | No | Question whose answer is evaluated. |
| `condition_json` | `TEXT` | No | JSON condition, such as operator and comparison value. |
| `to_question_id` | `INTEGER` FK → `questions.id` | No | Question shown when the condition matches. |

Both question foreign keys point to the same table, so the model exposes
separate `from_question` and `to_question` relationships.

## 4. Collection and response tables

### `survey_collectors`

Defines a channel through which a survey accepts responses.

| Column | Type | Null | Description |
|---|---|---:|---|
| `id` | `INTEGER` PK | No | Collector identifier. |
| `survey_id` | `INTEGER` FK → `surveys.id` | No | Survey being collected. |
| `collector_type` | `VARCHAR(50)` | No | `enumerator_app` or `public_link`. |
| `status` | `VARCHAR(50)` | No | `active` or `closed`; defaults to `active`. |
| `public_token` | `VARCHAR(128)` unique, indexed | Yes | Random public-link token; null for enumerator-app collectors. |
| `response_limit` | `INTEGER` | Yes | Maximum responses; null means unlimited. |
| `expires_at` | `DATETIME` | Yes | Optional collector expiry. |
| `created_at` | `DATETIME` | Yes | Creation timestamp. |
| `created_by` | `INTEGER` FK → `users.id` | No | User who created the collector. |

### `responses`

Stores one completed survey submission. A response can come from an
authenticated enumerator or an anonymous public link.

| Column | Type | Null | Description |
|---|---|---:|---|
| `id` | `INTEGER` PK | No | Response identifier. |
| `survey_id` | `INTEGER` FK → `surveys.id` | No | Survey answered. |
| `enumerator_id` | `INTEGER` FK → `users.id` | Yes | Enumerator for app submissions; null for public submissions. |
| `collector_id` | `INTEGER` FK → `survey_collectors.id` | Yes | Collection channel; nullable for legacy rows. |
| `respondent_session_id` | `VARCHAR(255)` | Yes | Browser-generated public respondent identifier; not a security credential. |
| `submitted_at` | `DATETIME` | Yes | Submission timestamp. |
| `duration_seconds` | `FLOAT` | Yes | Total response duration. |
| `gps_lat`, `gps_lng` | `FLOAT` | Yes | Submission GPS position. |
| `gps_start_lat`, `gps_start_lng` | `FLOAT` | Yes | GPS position at start. |
| `gps_end_lat`, `gps_end_lng` | `FLOAT` | Yes | GPS position at end. |
| `gps_available` | `BOOLEAN` | No | Whether GPS was available; defaults to `false`. |
| `total_duration_ms` | `INTEGER` | Yes | Client-recorded total duration in milliseconds. |
| `question_timings_json` | `TEXT` | Yes | JSON map/list of per-question timings. |

The GPS, duration, and question timing fields are **paradata** used by fraud
feature extraction. They are kept on the response rather than in a separate
table because each value describes the submission as a whole.

### `answers`

Stores the response to one question. This is the junction table between
`responses` and `questions`.

| Column | Type | Null | Description |
|---|---|---:|---|
| `id` | `INTEGER` PK | No | Answer identifier. |
| `response_id` | `INTEGER` FK → `responses.id` | No | Parent response. |
| `question_id` | `INTEGER` FK → `questions.id` | No | Question answered. |
| `value` | `TEXT` | Yes | Submitted value. Multi-select or structured values are serialized by the API. |
| `answer_duration_seconds` | `FLOAT` | Yes | Time spent on this question. |

Responses cascade-delete their answers through the ORM.

## 5. Fraud-analysis table

### `fraud_scores`

Stores the result of fraud detection for a response.

| Column | Type | Null | Description |
|---|---|---:|---|
| `id` | `INTEGER` PK | No | Score identifier. |
| `response_id` | `INTEGER` FK → `responses.id`, unique | No | The scored response. |
| `score` | `FLOAT` | No | Numeric fraud/anomaly score. |
| `features_json` | `TEXT` | Yes | JSON-serialized features used by the detector. |
| `explanation` | `TEXT` | Yes | Human-readable explanation. |
| `status` | `VARCHAR(50)` | Yes | `pending`, `reviewed`, `confirmed_fraud`, or `dismissed`. |

The unique foreign key makes this a one-to-zero-or-one relationship:
`Response.fraud_score`.

## 6. Uploaded dataset tables

Uploaded CSV or Excel files are normalized into metadata, row, and mapping
records. The original file itself is not represented as a database BLOB.

### `uploaded_datasets`

Stores the upload and its processing lifecycle.

| Column | Type | Null | Description |
|---|---|---:|---|
| `id` | `INTEGER` PK | No | Dataset identifier. |
| `filename` | `VARCHAR(255)` | No | Original uploaded filename. |
| `uploaded_by` | `INTEGER` FK → `users.id` | No | Uploading user. |
| `row_count` | `INTEGER` | No | Number of imported rows. |
| `column_names` | `JSON` | No | JSON array of source column names. |
| `status` | `VARCHAR(50)` | No | `pending_mapping`, `ready`, or `purged`. |
| `created_at` | `DATETIME` | Yes | Upload timestamp. |
| `purged_at` | `DATETIME` | Yes | Time raw data was purged, if applicable. |

### `uploaded_dataset_rows`

Stores each imported row as a JSON object keyed by source column name.

| Column | Type | Null | Description |
|---|---|---:|---|
| `id` | `INTEGER` PK | No | Internal row identifier. |
| `dataset_id` | `INTEGER` FK → `uploaded_datasets.id` | No | Parent dataset; indexed. |
| `row_index` | `INTEGER` | No | Original zero/one-based import position as supplied by the importer. |
| `raw_data` | `JSON` | No | Raw row object, `{column_name: value}`. |

Rows are deleted with their dataset through the configured database cascade.
Because this table contains un-anonymized source data, purging is a
privacy-sensitive operation.

### `dataset_column_mappings`

Associates each source column with the anonymization pipeline’s semantic role.

| Column | Type | Null | Description |
|---|---|---:|---|
| `id` | `INTEGER` PK | No | Mapping identifier. |
| `dataset_id` | `INTEGER` FK → `uploaded_datasets.id` | No | Parent dataset; indexed. |
| `column_name` | `VARCHAR(255)` | No | Source column name. |
| `role` | `VARCHAR(50)` | No | `direct_identifier`, `quasi_identifier`, `sensitive`, `free_text`, `gps_lat`, `gps_lon`, `date`, `duration_seconds`, or `ignore`. |

There is no database-level unique constraint on `(dataset_id, column_name)`;
the dataset upload/mapping service is responsible for preventing duplicate
mapping definitions.

## 7. Anonymization storage

### `anonymization_runs`

Tracks one asynchronous anonymization job. A run has exactly one intended
source type:

- `survey_response`: `survey_id` is populated and `dataset_id` is null.
- `uploaded_dataset`: `dataset_id` is populated and `survey_id` is null.

| Column | Type | Null | Description |
|---|---|---:|---|
| `id` | `INTEGER` PK | No | Run identifier. |
| `survey_id` | `INTEGER` FK → `surveys.id` | Yes | Survey source for survey-response runs. |
| `source_type` | `VARCHAR(50)` | No | `survey_response` or `uploaded_dataset`. |
| `dataset_id` | `INTEGER` FK → `uploaded_datasets.id` | Yes | Dataset source for upload runs. |
| `dataset_mapping_json` | `TEXT` | Yes | Legacy uploaded-dataset column mapping snapshot. |
| `privacy_policy` | `JSON` | Yes | Policy snapshot for a schema-driven upload job. |
| `privacy_report` | `JSON` | Yes | Aggregate validation, suppression and utility metrics, or the terminal job failure. |
| `status` | `VARCHAR(50)` | No | `queued`, `running`, `completed`, or `failed`. |
| `k_threshold` | `INTEGER` | No | Required k-anonymity threshold; defaults to `3`. |
| `l_diversity_threshold` | `INTEGER` | Yes | Optional l-diversity threshold. |
| `progress_pct` | `FLOAT` | No | Completion percentage; defaults to `0.0`. |
| `total_records` | `INTEGER` | Yes | Work-item count when known. |
| `processed_records` | `INTEGER` | No | Completed work items; defaults to `0`. |
| `started_at`, `completed_at` | `DATETIME` | Yes | Job lifecycle timestamps. |
| `error_message` | `TEXT` | Yes | Failure details for failed runs. |
| `created_by` | `INTEGER` FK → `users.id` | No | User who initiated the run. |
| `created_at` | `DATETIME` | Yes | Run creation timestamp. |

### `anonymized_responses`

Stores one anonymized output per source record and run. Despite its historical
name, it stores outputs from both survey responses and uploaded dataset rows.

| Column | Type | Null | Description |
|---|---|---:|---|
| `id` | `INTEGER` PK | No | Output identifier. |
| `run_id` | `INTEGER` FK → `anonymization_runs.id` | No | Producing run. |
| `original_response_id` | `INTEGER` FK → `responses.id` | Yes | Source response for a survey run. |
| `dataset_row_id` | `INTEGER` indexed integer, no FK | Yes | Source row ID for a dataset run. |
| `anonymized_payload` | `TEXT` | No | JSON containing generalized and PII-redacted values. |
| `equivalence_class_key` | `VARCHAR(64)` indexed | No | SHA-256-derived key for k-anonymity grouping. |
| `created_at` | `DATETIME` | Yes | Output creation timestamp. |

The application treats `original_response_id` and `dataset_row_id` as
mutually exclusive source identifiers. Database uniqueness constraints enforce
one output per source within a run:

- `UNIQUE(run_id, original_response_id)` for survey responses.
- `UNIQUE(run_id, dataset_row_id)` for dataset rows.

`dataset_row_id` deliberately has no foreign key to
`uploaded_dataset_rows.id`. Dataset row IDs and response IDs share this table,
and the implementation avoids cross-table foreign-key ambiguity. The
anonymization service is responsible for interpreting `dataset_row_id`
according to the run’s `source_type`.

### `anonymized_records` (legacy/response-level output)

This table is retained by the response anonymization API and is separate from
the run-oriented `anonymized_responses` table.

| Column | Type | Null | Description |
|---|---|---:|---|
| `id` | `INTEGER` PK | No | Record identifier. |
| `response_id` | `INTEGER` FK → `responses.id` | No | Source response. |
| `generalized_fields_json` | `TEXT` | Yes | JSON generalized fields. |
| `risk_metric` | `FLOAT` | Yes | Anonymization risk metric. |

The ORM exposes this as a one-to-zero-or-one relationship from `Response`.

## 8. Relationship and lifecycle rules

### Survey authoring and collection

1. A `User` creates a `Survey`.
2. The survey owns `Question`, `BranchRule`, and `SurveyCollector` records.
3. A collector accepts responses. Authenticated submissions set
   `enumerator_id`; public-link submissions leave it null and set
   `respondent_session_id` when supplied.
4. Each response has many `Answer` records, each tied to a question.

### Analysis

- Fraud scoring is attached directly to the response and is unique per
  response.
- Anonymization runs are independent jobs. A run produces many
  `anonymized_responses`, and the job status/progress remains queryable while
  Celery processes records.
- Uploaded datasets use `uploaded_dataset_rows` as the raw source and
  `dataset_column_mappings` to determine how each column is anonymized.

### Deletion and cascading

SQLAlchemy relationships configure ORM-level `delete-orphan` cascades for
survey-owned questions, branch rules, responses, collectors, response
answers, uploaded dataset rows/mappings, and run outputs. Database-level
`ON DELETE CASCADE` is explicitly present in the dataset migrations for rows
and mappings. Applications should use the service/ORM deletion paths rather
than relying on a database client to infer all cascades.

## 9. Migration history and schema caveats

The schema evolved in these stages:

1. `32d717c89bd6_add_anonymization_tables.py` added
   `anonymization_runs` and `anonymized_responses`.
2. `45e818d91f21_add_dataset_upload_tables.py` added the three uploaded
   dataset tables and made anonymization runs support either surveys or
   datasets.
3. `backend/main.py` adds `dataset_row_id`, paradata columns, collector
   columns, and the public collector table for installations that predate
   those changes.

For a fresh installation, importing all models before
`Base.metadata.create_all()` is important so that every mapped table is
registered. For an existing installation, use Alembic and the startup
migrations rather than assuming `create_all()` will alter existing tables.
