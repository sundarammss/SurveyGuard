# Public Survey

## Overview

The public collector link presents one question at a time and submits the completed response using the token in the URL.

## Interface

- `/public/survey/$publicToken` loads survey data with the public token and runs the shared branching survey machine. [$publicToken.tsx:Route] [$publicToken.tsx:PublicSurveyPage]
- The page shows a confirmation after submission and has error screens for missing, closed, expired, and response-limited links, plus a generic error screen. [$publicToken.tsx:PublicSurveyPage] [$publicToken.tsx:ERROR_CONFIG]

## Invariants

- The route initializes a survey actor only when there is a nonempty question list. Its session UUID lives in a React ref, and it submits `gps_available: false`. [$publicToken.tsx:PublicSurveyPage]
- The next-question control allows a blank answer for free-text questions and requires an answer for selection questions. [$publicToken.tsx:PublicSurveyPage]

## Side Effects

- The route fetches the token-scoped survey and posts answers, per-question and total timing, and the session UUID on completion. It stops the actor during effect cleanup. [$publicToken.tsx:PublicSurveyPage] [../../../lib/queries.ts:usePublicSurvey] [../../../lib/queries.ts:useSubmitPublicResponse]

## Verification

- From `frontend`, run `pnpm build`.
