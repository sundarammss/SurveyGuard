# Enumerator Routes

## Overview

The enumerator dashboard presents surveys available to the signed-in field user and links to the interview flow.

## Interface

- `/enumerator/` renders survey cards with a start link for each survey. [index.tsx:Route] [index.tsx:EnumeratorDashboard]
- Interview execution, GPS capture, and response submission are covered in the [survey execution contract](./surveys/README.md).

## Invariants

- Each start link uses the survey's numeric ID converted to a string. The parent layout renders the dashboard for users with the `enumerator` role. [index.tsx:EnumeratorDashboard] [../enumerator.tsx:EnumeratorLayout]

## Side Effects

- The dashboard loads its survey list through `useSurveys`. [index.tsx:EnumeratorDashboard] [../../lib/queries.ts:useSurveys]

## Verification

- From `frontend`, run `pnpm build`.
