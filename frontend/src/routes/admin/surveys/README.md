# Survey Management

## Overview

Create surveys, edit questions and branching logic, manage collector links and inspect responses.

## Interface

- `/admin/surveys/` lists surveys and links to their detail pages and the survey creation form at `/admin/surveys/new`. [index.tsx:Route] [index.tsx:SurveyList] [new.tsx:Route]
- `/admin/surveys/$surveyId` provides question editing, branch logic, collector management and response inspection. [$surveyId.tsx:Route] [$surveyId.tsx:SurveyDetail] [$surveyId.tsx:ResponseDetailModal]
- **Test Survey** runs the saved questions and branch rules through the same navigation engine used for collection. The preview shows the selected path, the conditions that matched, and the skipped questions. Restart to try another path. [$surveyId.tsx:SurveyDetail] [../../../components/survey-builder/SurveyTestPanel.tsx:SurveyTestPanel] [../../../lib/survey-machine.ts:createSurveyMachine]

## Invariants

- The creation form requires a title of at least three characters and a description of at least ten. [new.tsx:CreateSurvey] [../../../lib/schemas.ts:surveyCreateSchema]
- Manual question editing requires at least three trimmed characters and at least two non-empty options for single-select or multi-select questions. The payload includes options for those two types and sends `null` for free text. [$surveyId.tsx:QuestionModal] [$surveyId.tsx:formToPayload]
- AI generation initially selects candidates marked `valid`. The review step allows the user to change the selection before adding candidates. [$surveyId.tsx:AIGenerateModal]

## Side Effects

- The create form saves a survey and routes back to the list on success. The detail page adds, updates and deletes survey questions, and can generate and add AI question candidates. [new.tsx:CreateSurvey] [$surveyId.tsx:SurveyDetail] [$surveyId.tsx:AIGenerateModal]
- The collector view creates public links, toggles collector status between `active` and `closed`, deletes collectors and copies shareable URLs to the clipboard. [$surveyId.tsx:CollectorsView]
- Test answers and the question path stay in browser memory until restart or navigation away from the preview. The preview creates no response and requires no GPS permission. [../../../components/survey-builder/SurveyTestPanel.tsx:SurveyTestPanel]

## Verification

From `frontend/`, run `pnpm build`.
