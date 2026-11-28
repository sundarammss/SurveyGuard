# Enumerator Survey Execution

## Overview

The survey execution route guides an enumerator through an interview and records its answers, timing, and location data.

## Interface

- `/enumerator/surveys/$surveyId` reads the route parameter as a numeric survey ID and loads its questions and branch rules for the shared survey machine. [$surveyId.tsx:Route] [$surveyId.tsx:SurveyExecution]

## Invariants

- The route creates the interview actor once it has starting coordinates and a nonempty question list. The next-question control allows a blank answer for free-text questions and requires an answer for selection questions. [$surveyId.tsx:SurveyExecution]
- If a GPS reading at completion is unavailable, submission uses the starting coordinates as the primary location. [$surveyId.tsx:SurveyExecution]

## Side Effects

- The route requests browser geolocation at the start and on completion. It stops the survey actor during effect cleanup. [$surveyId.tsx:SurveyExecution]
- Completion submits answers, per-question and total timing, and GPS fields. The retry action reads the current actor context and requests another ending location before submitting again. [$surveyId.tsx:SurveyExecution] [../../../lib/queries.ts:useSubmitResponse]

## Verification

- From `frontend`, run `pnpm build`.

## Offline collection

Opening a survey online stores its definition for the current enumerator. Active actor snapshots and interview IDs are saved to IndexedDB; reopening restores the draft and its original definition. Completion first persists a durable queue entry. GPS remains required. Success means saved on this device; the sync panel separately reports server upload. [../../../lib/offline-hooks.ts:useOfflineSurvey] [../../../lib/offline-hooks.ts:useOfflineSubmit] [$surveyId.tsx:SurveyExecution]
