# Survey Management

## Overview

Create surveys, edit questions and branching logic, manage collector links and inspect responses.

## Interface

- `/admin/surveys/` lists surveys and links to their detail pages and the survey creation form at `/admin/surveys/new`. [index.tsx:Route] [index.tsx:SurveyList] [new.tsx:Route]
- `/admin/surveys/$surveyId` provides question editing, branch logic, collector management and response inspection. [$surveyId.tsx:Route] [$surveyId.tsx:SurveyDetail] [$surveyId.tsx:ResponseDetailModal]

## Invariants

- The creation form requires a title of at least three characters and a description of at least ten. [new.tsx:CreateSurvey] [../../../lib/schemas.ts:surveyCreateSchema]
- Manual question editing requires at least three trimmed characters and at least two non-empty options for single-select or multi-select questions. The payload includes options for those two types and sends `null` for free text. [$surveyId.tsx:QuestionModal] [$surveyId.tsx:formToPayload]
- AI generation initially selects candidates marked `valid`. The review step allows the user to change the selection before adding candidates. [$surveyId.tsx:AIGenerateModal]

## Side Effects

- The create form saves a survey and routes back to the list on success. The detail page adds, updates and deletes survey questions, and can generate and add AI question candidates. [new.tsx:CreateSurvey] [$surveyId.tsx:SurveyDetail] [$surveyId.tsx:AIGenerateModal]
- The collector view creates public links, toggles collector status between `active` and `closed`, deletes collectors and copies shareable URLs to the clipboard. [$surveyId.tsx:CollectorsView]

## Verification

From `frontend/`, run `pnpm build`.
