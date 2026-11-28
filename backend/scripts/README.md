# Backend Scripts

## Overview

Operator commands for adding sample survey data and evaluating the fraud detection model.

## Interface

- Run `uv run python -m scripts.add_sample_responses` from `backend`. Options include `--survey-id`, `--count`, and `--seed`. [add_sample_responses.py:main]
- Run `uv run python scripts/evaluate_fraud_detection.py` from `backend`. Options include `--survey-id`, `--injection-rate`, `--seed`, and `--contamination`. [evaluate_fraud_detection.py:main]

## Invariants

- Sample import requires MySQL, a positive count, and an existing survey with questions. It skips existing responses by survey and synthetic session ID. [add_sample_responses.py:_require_mysql] [add_sample_responses.py:add_sample_responses]
- Sample responses, answers, and analytics outbox entries commit together. The importer rolls the transaction back on failure. [add_sample_responses.py:add_sample_responses]

## Side Effects

- The sample importer creates missing schema tables and writes sample responses and their analytics outbox entries. [add_sample_responses.py:add_sample_responses]
- The evaluation CLI passes a database session to the harness when available, prints the evaluation metrics, and writes a timestamped JSON report under `backend/evaluation_reports`. [evaluate_fraud_detection.py:main]

## Verification

- From `backend`, run `uv run python -m pytest` with the [test environment](../README.md#verification).
