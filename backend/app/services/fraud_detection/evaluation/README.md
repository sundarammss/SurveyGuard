# Fraud detection evaluation

## Overview

Evaluates the Isolation Forest scoring pipeline on a population with labeled synthetic anomalies.

## Interface

- `run_evaluation` returns an `EvaluationReport` with precision, recall, F1, precision at 10, 20 and 50, and recall by injection type. The report offers `to_dict()` for serialization. [harness.py:run_evaluation] [harness.py:EvaluationReport]
- `generate_clean_responses` creates seeded mock responses, while `load_or_generate_clean_responses` uses existing survey responses when there are at least 30 by default. [synthetic_clean_data.py:generate_clean_responses] [synthetic_clean_data.py:load_or_generate_clean_responses]
- The mock response, answer, and question types support injectors for compressed timings, displaced GPS, repeated choices, duplicated answers, and rare choices. [injectors.py:MockResponse] [injectors.py:MockAnswer] [injectors.py:MockQuestion] [injectors.py:inject_speeding] [injectors.py:inject_gps_teleport] [injectors.py:inject_straightlining] [injectors.py:inject_duplicate] [injectors.py:inject_peer_deviation]

## Invariants

- Injectors change cloned responses in memory and return labels alongside the altered records. [injectors.py:clone_response] [injectors.py:inject_speeding] [injectors.py:inject_gps_teleport] [injectors.py:inject_straightlining] [injectors.py:inject_duplicate] [injectors.py:inject_peer_deviation]
- Evaluation ranks lower anomaly scores first and flags the top `ceil(contamination × population size)` entries, with a minimum of one. [harness.py:run_evaluation]

## Side Effects

- A supplied session allows reads of the survey and its responses. Evaluation fits a model in memory. [synthetic_clean_data.py:load_or_generate_clean_responses] [harness.py:run_evaluation]

## Verification

Run `uv run python -m pytest` from `backend` with the [test environment](../../../../README.md#verification).
