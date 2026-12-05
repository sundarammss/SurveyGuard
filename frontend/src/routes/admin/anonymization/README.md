# Anonymization

## Overview

Start and inspect anonymization runs for survey responses and uploaded datasets.

## Interface

- `/admin/anonymization/` links to the shared [external dataset workflow](../datasets/README.md) and lists response counts and the latest run status with links to each survey’s pipeline. [index.tsx:Route] [index.tsx:UnifiedAnonymizationPage] [index.tsx:SurveyRowActions]
- `/admin/anonymization/$surveyId` presents the selected survey’s start-run form, progress, run history, results and k-anonymity metrics. [$surveyId.tsx:Route] [$surveyId.tsx:AnonymizationPage]
- **Run Progress** shows the **Queue → Anonymize → Results** stepper, processed record count, and percentage. Queued runs wait at **Queue**, running jobs highlight **Anonymize**, and completed jobs mark all three steps complete. A failed run marks **Anonymize** as failed and displays any available error. [$surveyId.tsx:ProgressPanel] [../../../components/AnonymizationRunStepper.tsx:AnonymizationRunStepper]

## Invariants

- The survey form defaults to `k = 5`, requires `k` and any supplied `l` threshold to be at least `2`, and disables submission while the viewed run is queued or running. [$surveyId.tsx:StartRunForm] [$surveyId.tsx:AnonymizationPage]
- The results view opens for completed runs. Metrics use the viewed run when completed or fall back to the completed run with the highest ID. The metrics card derives its equivalence-class distribution from the first result page. [$surveyId.tsx:AnonymizationPage] [$surveyId.tsx:KAnonymityMetricsCard] [../../../lib/queries.ts:useAnonymizationResults]
- The page opens the latest run by default. Run history entries are keyboard-selectable, and the selected entry displays the same live status and counts as the progress panel. [$surveyId.tsx:AnonymizationPage]

## Side Effects

- The survey page submits new runs, polls the effective run every two seconds until completion or failure, and offers CSV or JSON downloads after independent approval of eligible rows through `ReleaseActions`. [$surveyId.tsx:StartRunForm] [$surveyId.tsx:AnonymizationPage] [../../../lib/queries.ts:useAnonymizationRun]

## Verification

From `frontend/`, run `pnpm build`.
