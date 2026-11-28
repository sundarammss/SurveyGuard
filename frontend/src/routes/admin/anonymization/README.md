# Anonymization

## Overview

Start and inspect anonymization runs for survey responses and uploaded datasets.

## Interface

- `/admin/anonymization/` presents survey and external dataset tabs. The survey tab lists response counts and the latest run status and links to each survey’s pipeline. [index.tsx:Route] [index.tsx:UnifiedAnonymizationPage] [index.tsx:SurveyRowActions]
- `/admin/anonymization/$surveyId` presents the selected survey’s start-run form, progress, run history, results and k-anonymity metrics. [$surveyId.tsx:Route] [$surveyId.tsx:AnonymizationPage]

## Invariants

- The survey form defaults to `k = 5`, requires `k` and any supplied `l` threshold to be at least `2`, and disables submission while the viewed run is queued or running. [$surveyId.tsx:StartRunForm] [$surveyId.tsx:AnonymizationPage]
- The results view opens for completed runs. Metrics use the viewed run when completed or fall back to the completed run with the highest ID. The metrics card derives its equivalence-class distribution from the first result page. [$surveyId.tsx:AnonymizationPage] [$surveyId.tsx:KAnonymityMetricsCard] [../../../lib/queries.ts:useAnonymizationResults]
- The external dataset tab accepts at most one latitude column and one longitude column, and requires the roles to be assigned together. [index.tsx:ExternalDatasetsTab]

## Side Effects

- The survey page submits new runs, polls the effective run every two seconds until completion or failure, and offers CSV or JSON downloads after independent approval of eligible rows through `ReleaseActions`. [$surveyId.tsx:StartRunForm] [$surveyId.tsx:AnonymizationPage] [../../../lib/queries.ts:useAnonymizationRun]
- The external dataset tab uploads files, saves column maps, queues dataset anonymization, purges raw rows and uses `ReleaseActions` for approved result downloads. [index.tsx:ExternalDatasetsTab]

## Verification

From `frontend/`, run `pnpm build`.
