# Admin Routes

## Overview

The Operations Dashboard summarizes administrative activity and the child routes provide survey, privacy, data and fraud tools.

## Interface

- `/admin/` renders the Operations Dashboard with active surveys, total responses, pending fraud reviews, and a **Last anonymization run** card. The backend supplies the linked response's submission date from the latest legacy anonymized record when available. [index.tsx:Route] [index.tsx:AdminDashboard] [../../../../backend/app/routers/analytics.py:dashboard]
- [Survey analytics](./analytics/README.md)
- [Anonymization](./anonymization/README.md)
- [External datasets](./datasets/README.md)
- [Fraud review](./fraud/README.md)
- [Survey management](./surveys/README.md)

## Invariants

- The dashboard shows placeholder cards while statistics load. If the request fails and there are no cached statistics, **Try again** retries it. A successful response without a run date shows **Never**. [index.tsx:AdminDashboard]

## Side Effects

- The dashboard reads statistics through the shared query for `GET /api/analytics/dashboard`. [index.tsx:AdminDashboard] [../../lib/queries.ts:useDashboardStats]

## Verification

From `frontend/`, run `pnpm build`.
