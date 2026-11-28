# Database models

## Overview

Defines the SQLAlchemy mappings that connect survey collection, fraud review, uploaded datasets, anonymization, and analytics export.

## Interface

- `Survey`, `SurveyCollector`, `Question`, `BranchRule`, `Response`, `Answer`, and `User` map the collection and submission domain. [__init__.py:Survey] [__init__.py:SurveyCollector] [__init__.py:Question] [__init__.py:BranchRule] [__init__.py:Response] [__init__.py:Answer] [__init__.py:User]
- `FraudScore` links scoring features and review status to a response. `AnonymizedRecord`, `AnonymizationRun`, and `AnonymizedResponse` model legacy records and the background run and its outputs. [__init__.py:FraudScore] [__init__.py:AnonymizedRecord] [__init__.py:AnonymizationRun] [__init__.py:AnonymizedResponse]
- `UploadedDataset`, `UploadedDatasetRow`, and `DatasetColumnMapping` track upload metadata, raw JSON rows, and column roles. `AnalyticsOutbox` tracks export work. [dataset.py:UploadedDataset] [dataset.py:UploadedDatasetRow] [dataset.py:DatasetColumnMapping] [analytics.py:AnalyticsOutbox]

- Workspaces and hashed, expiring invitations define membership. Users, surveys, and datasets retain nullable workspace IDs for legacy data. Release approvals bind a reviewer to an output fingerprint; download events retain actor, format, and row count. [__init__.py:Workspace] [__init__.py:WorkspaceInvitation] [__init__.py:AnonymizationReleaseApproval] [__init__.py:AnonymizationDownloadEvent]

## Invariants

- Public tokens and user email addresses have uniqueness constraints. A response can omit `enumerator_id` or `collector_id`, and each `response_id` can have at most one fraud score. [__init__.py:SurveyCollector] [__init__.py:User] [__init__.py:Response] [__init__.py:FraudScore]
- Anonymized outputs use `original_response_id` for survey responses and `dataset_row_id` for uploaded rows, with a separate per-run uniqueness constraint for each. [__init__.py:AnonymizedResponse]
- The outbox has one row per response ID and stores response and survey IDs as plain integers. [analytics.py:AnalyticsOutbox]

## Side Effects

- ORM deletes can cascade to a survey's questions, rules, responses, and collectors, a response's answers, a dataset's raw rows and mappings, and a run's output records. [__init__.py:Survey] [__init__.py:Response] [dataset.py:UploadedDataset] [__init__.py:AnonymizationRun]

## Verification

Run `uv run python -m pytest` from `backend` with the [test environment](../../README.md#verification).

- `SubmissionReceipt` uniquely records each user/submission UUID and payload digest with its response in the same transaction. `RedactionReview` binds row status to the processed payload hash; `RedactionReviewEvent` retains review actions, actors, notes, and before/after hashes. [__init__.py:SubmissionReceipt] [__init__.py:RedactionReview] [__init__.py:RedactionReviewEvent]
