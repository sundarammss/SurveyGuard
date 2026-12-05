# SurveyGuard privacy processing

SurveyGuard already supported two ingestion paths. Surveys stored responses, answers, and enumerator paradata. The upload path stored CSV and Excel rows, accepted predefined column roles, used Celery batches, and required independent export approval. Legacy uploads inferred numeric quasi-identifiers per batch, used a fixed bucket width, and suppressed violating groups without a configurable limit or utility report.

```mermaid
flowchart TD
  Survey[Survey responses and paradata] --> Preset[Survey preset and answer redaction]
  Upload[CSV or XLSX] --> Rows[Workspace-scoped rows]
  Rows --> Profile[Aggregate profile and suggested roles]
  Profile --> Policy[Administrator reviews and submits a policy]
  Rows --> Engine
  Policy --> Engine[Celery worker and schema-driven engine]
  Engine --> Checks[Generalize, check k and l, suppress within budget]
  Checks --> Report[Privacy report]
  Checks -->|Passed| Saved[Validated rows]
  Checks -->|Failed| Failed[Failed run]
  Preset --> Review
  Saved --> Review[Redaction review and independent approval]
  Review --> Revalidate[Validate the current release candidate]
  Revalidate -->|Passed| Export[Audited CSV or JSON download]
```

- [profiling.py](profiling.py) reports types, missing counts, distinct counts, possible identifier patterns, and suggested roles and transformations. Cardinality is distinct non-missing values divided by non-missing values. It withholds exact ranges for likely identifiers, sensitive values, coordinates, high-cardinality columns, and singleton domains. Treat suggestions and ranges as workspace-confidential metadata.
- [policy.py](policy.py) validates thresholds, column coverage, roles, transformations, and suppression settings. [engine.py](engine.py) checks value compatibility and enforces policies using typed quasi-identifier tuples.
- [survey_policy.py](survey_policy.py) shares the geographic and duration transformations with the schema engine. The preset keeps the GPS grid, five-minute duration, submission day, and existing answer payload. Releases omit source, enumerator and collector IDs, precise coordinates, and per-question timing traces. Optional per-question distinct diversity retains its existing semantics.
- [pii_engine.py](pii_engine.py) sends selected narrative cells to the deployment's private Presidio containers. The existing batch-local cache avoids repeat calls. Column removal and full-cell masking run locally.
- [tasks.py](tasks.py) reuses Celery and the Redis broker. It commits validated output and the report together and prevents a redelivered job from replacing terminal output. [release.py](release.py) checks the actual candidate after review, reapplies the suppression budget, and fingerprints the approved result.
- Existing survey routes and threshold-only upload requests retain their job and payload formats. Historical and legacy runs may lack a schema report. The synchronous survey APIs remain available.

## Policy and hospital example

Upload the synthetic hospital CSV below, then fetch its aggregate profile.

```csv
patient_id,age,pin_code,diagnosis
P001,21,600012,condition-a
P002,22,600016,condition-b
P003,25,600017,condition-a
P004,26,600020,condition-b
```

| Operation | Request |
| --- | --- |
| Upload without row previews | `POST /api/datasets/upload?include_preview=false` with multipart field `file` |
| Profile and classification suggestions | `GET /api/datasets/{dataset_id}/profile` |
| Validate, snapshot, and queue a policy | `POST /api/datasets/{dataset_id}/anonymization-runs` |
| List dataset jobs | `GET /api/anonymization-runs?dataset_id={dataset_id}` |
| Poll one job | `GET /api/anonymization-runs/{run_id}` |
| Read the terminal report | `GET /api/anonymization-runs/{run_id}/privacy-report` |
| Review rows and obtain a fingerprint | `GET /api/anonymization-runs/{run_id}/review` and `GET /api/anonymization-runs/{run_id}/release` |
| Record review | `POST /api/anonymization-runs/{run_id}/review/{row_id}` with `action`, `expected_hash`, and `reason` |
| Independent approval | `POST /api/anonymization-runs/{run_id}/release/approve` with the current `fingerprint` |
| Export | `GET /api/anonymization-runs/{run_id}/download?format=csv` or `?format=json` |

Send this body to the run-creation endpoint. It returns HTTP 202 and a run ID. Wrong columns, overlapping roles, and thresholds that exceed the row count return HTTP 422. The worker reports value-dependent incompatibilities.

```json
{
  "policy": {
    "identifiers": ["patient_id"],
    "quasi_identifiers": ["age", "pin_code"],
    "sensitive_attributes": ["diagnosis"],
    "k": 2,
    "l": 2,
    "generalization": {
      "age": {"method": "age", "interval": 10},
      "pin_code": {"method": "prefix", "length": 3}
    },
    "coarser_generalization": {
      "age": [{"method": "age", "interval": 20}]
    },
    "identifier_actions": {"patient_id": "remove"},
    "suppression": {"enabled": true, "max_suppression_ratio": 0.1}
  }
}
```

The result contains four rows with age 20–29, PIN 600***, and diagnosis, subject to review and independent approval. Each column needs a role or inclusion in `redact_text`. Use `non_sensitive_attributes` for approved pass-through columns. Free-text redaction can also apply to sensitive and non-sensitive columns. Direct identifiers default to removal. The mask action emits a constant marker for each non-missing value. Set l to null to disable that check. Pseudonymization is outside this implementation and would require managed keys and a defined linkage scope.

| Method | Parameter | Semantics |
| --- | --- | --- |
| `bucket` | Positive integer `interval` | Half-open numerical intervals anchored at zero |
| `age` | Positive integer `interval` | Inclusive ranges for nonnegative integer ages |
| `duration` | Positive integer `interval` in minutes | Nonnegative input seconds to half-open minute ranges |
| `prefix` | `length` | Retains up to that many characters and appends three asterisks |
| `date` | `unit` of day, month, or year | Uses the calendar date in an ISO datetime or Excel date cell |
| `geographic` | `precision` from 0 through 6 | Floors decimal-degree coordinates, including negative values |
| `hierarchy` | `mapping` of source cell text to labels | Covers every non-missing category and maps the original input at each level |

## Enforcement and metrics

The engine verifies that successive levels preserve or merge every observed partition. Each round globally advances the configured columns one level from their original values. It checks k and each sensitive attribute at every round and stops on success or after at most six rounds. Equal JSON numbers such as 1 and 1.0 count as the same value. Missing quasi-identifiers share a null group. Duplicate rows count toward k. Missing sensitive cells and standalone redaction markers contribute no distinct values.

The engine can discard whole violating groups within a fraction of the original record count. It checks both thresholds again on the exact retained rows. At release, the output columns must match the saved policy. Empty output, failed redaction, or an insufficient suppression budget prevent publication. Review exclusions count toward the same release budget. CSV also receives a check on serialized cell values because distinct JSON values can have the same CSV representation.

- The report's `before` describes raw grouping, `before_suppression` describes the last transformed candidate, and `after` describes the retained rows or final rejected candidate. Rejected jobs publish zero validated records.
- Class size metrics describe the minimum and average over equivalence classes. Sensitive minima report the smallest distinct count for each configured column. The overall minimum is the smallest of those. Separate k and l counts track each check, and overall violations count their union.
- Suppression counts each discarded row once and divides by original row count. A discarded row can appear in both reason counts. Required suppression is the number of rows that still violated thresholds when the ladder ended.
- Generalization levels are one-based. Redacted cells count successful free-text changes and full masks. Removed identifier columns and failed redaction cells have separate counters. Processing seconds measure the engine calculation.
- Normalized information loss is per column. A generalized value covering m observed inputs in a column with D distinct observed non-missing values has loss (m − 1) / (D − 1). The result averages that value over retained non-missing cells. Columns with fewer than two observed values or no retained values are omitted.

For n rows, c columns, q quasi-identifiers, s sensitive columns, and r rounds, profiling takes O(nc) time and enforcement takes O(nc + rn(q+s)) time, excluding cell length and Presidio latency. The worker stores source and candidate rows in O(nc) space and holds each ladder's observed-domain check in O(n) auxiliary space. Release ordering adds O(n log n) comparisons. The global ladder is easy to audit, while a lattice search could preserve more utility at a higher computational cost. Local recoding would complicate group explanations and validation.

## Privacy and deployment

k-anonymity and distinct l-diversity cover the configured groups and sensitive attributes. Linkage, background knowledge, correlations, and skewed distributions can still lead to disclosure. Users must review suggested classifications against their threat model. Presidio uses English recognition plus local format rules for email, Indian phone, Aadhaar, PAN, and other identifiers. Aadhaar matching has no checksum or identity verification. Names, addresses, multilingual text, obfuscated values, and domain-specific IDs may be missed.

Workspace administrators can access uploads, profiles, jobs, reports, and reviews. The UI disables raw upload previews. Existing API clients retain the legacy preview default. Explicit redaction review may reveal raw cells. Keep Presidio endpoints on private infrastructure and manage source retention separately. The upload limits bound per-job storage and memory, and many distinct narratives may reach the existing Celery time limit. Existing deployments run the additive `python -m app.schema_upgrade` release step before restarting the API and workers.
