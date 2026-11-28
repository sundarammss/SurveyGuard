# Fraud Review

## Overview

Review suspicion scores and enumerator summaries, trigger scoring and resolve flagged responses.

## Interface

- `/admin/fraud/` shows a score histogram, an enumerator breakdown and a survey-filtered flagged-response table. [index.tsx:Route] [index.tsx:FraudDashboard]
- `/admin/fraud/$scoreId` shows an individual response’s score, explanation and available signal details. [$scoreId.tsx:Route] [$scoreId.tsx:FraudDetail]

## Invariants

- Run Scoring requires a selected survey. The enumerator breakdown counts scores strictly above `0.7` as flagged. [index.tsx:FraudDashboard] [index.tsx:FraudEnumeratorCard]
- The detail view falls back to an empty feature set when `features_json` is absent or fails to parse. [$scoreId.tsx:FraudDetail]

## Side Effects

- The dashboard requests scoring for the selected survey and offers PNG exports for the score and enumerator charts. [index.tsx:FraudDashboard] [index.tsx:ChartCard] [../../../lib/queries.ts:useTriggerScoring]
- The detail actions send `reviewed`, `confirmed_fraud` or `dismissed` and return to the dashboard after a successful update. [$scoreId.tsx:FraudDetail] [../../../lib/queries.ts:useUpdateFraudStatus]

## Verification

From `frontend/`, run `pnpm build`.
