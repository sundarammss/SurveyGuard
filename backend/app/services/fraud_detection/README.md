# Fraud detection worker

## Overview

Builds response features, scores anomalies with an Isolation Forest, and persists models and scores through Celery tasks.

## Interface

- The feature functions calculate duration z-score, GPS deviation, repeated-answer patterns, Jaccard similarity, and peer deviation. [features.py:duration_zscore] [features.py:gps_deviation] [features.py:straightlining_score] [features.py:jaccard_duplicate_similarity] [features.py:peer_deviation]
- `build_feature_matrix` makes response-indexed data for `train_isolation_forest` and `score_responses`. `save_model` and `load_model` use survey or global pickle files. [model.py:build_feature_matrix] [model.py:train_isolation_forest] [model.py:score_responses] [model.py:save_model] [model.py:load_model]
- `score_new_response` scores one submission and `retrain_fraud_model` refits and updates scores for a survey or globally. [tasks.py:score_new_response] [tasks.py:retrain_fraud_model]
- The seeded [evaluation harness](./evaluation/README.md) exercises the scoring pipeline with labeled synthetic anomalies. [evaluation/harness.py:run_evaluation]

## Invariants

- Features follow `FEATURE_COLUMNS`. Missing values use the column median or zero for an entirely missing column. Lower model scores indicate greater anomaly. [model.py:FEATURE_COLUMNS] [model.py:build_feature_matrix] [model.py:score_responses]
- Duration uses a global fallback for public respondents and enumerators with fewer than ten usable historical durations. GPS deviation is absent when location data or an enumerator is unavailable. [features.py:duration_zscore] [features.py:gps_deviation]
- Tasks update existing score rows while preserving their review status and insert new score rows with `pending` status. [tasks.py:score_new_response] [tasks.py:retrain_fraud_model]

## Side Effects

- Tasks read responses and commit score changes through SQLAlchemy. Model loading and saving access pickle files under `app/models_dir`. [tasks.py:score_new_response] [tasks.py:retrain_fraud_model] [model.py:MODELS_DIR] [model.py:save_model] [model.py:load_model]

## Verification

Run `uv run python -m pytest` from `backend` with the [test environment](../../../README.md#verification).
