# Frontend Libraries

## Overview

The frontend libraries handle API transport, query caching, data contracts, and survey execution. They also provide browser helpers for GPS and CSV exports.

## Interface

- `api` exposes typed GET, POST, PUT, PATCH, and DELETE methods with JSON response handling. [api.ts:api] [api.ts:handleResponse]
- Query hooks cover authentication, survey and question editing, branching and AI suggestions, response submission and review, fraud review, anonymization jobs, datasets, collectors, public links, and Parquet analytics. [queries.ts:useCurrentUser] [queries.ts:useSurveys] [queries.ts:useAddQuestion] [queries.ts:useSaveBranchRules] [queries.ts:useGenerateAIQuestions] [queries.ts:useSubmitResponse] [queries.ts:useResponseDetail] [queries.ts:useFraudScores] [queries.ts:useAnonymizationRun] [queries.ts:useDatasets] [queries.ts:useCollectors] [queries.ts:usePublicSurvey] [queries.ts:useParquetSummary]
- Survey hooks load and create surveys, load branch rules, update or delete questions, request branch suggestions, and list survey responses. [queries.ts:useSurvey] [queries.ts:useCreateSurvey] [queries.ts:useBranchRules] [queries.ts:useUpdateQuestion] [queries.ts:useDeleteQuestion] [queries.ts:useSuggestBranchLogic] [queries.ts:useSurveyResponses]
- Review hooks load fraud details and summaries, trigger scoring, and update fraud status. Anonymization hooks cover legacy raw and anonymized data, run creation, results, run lists, and Redis inspection. `useDashboardStats` loads the operations dashboard. [queries.ts:useFraudDetail] [queries.ts:useFraudSummary] [queries.ts:useTriggerScoring] [queries.ts:useUpdateFraudStatus] [queries.ts:useRawResponses] [queries.ts:useAnonymizedData] [queries.ts:useGenerateAnonymized] [queries.ts:useStartAnonymizationRun] [queries.ts:useAnonymizationResults] [queries.ts:useSurveyAnonymizationRuns] [queries.ts:useLatestAnonymizationRun] [queries.ts:useAllAnonymizationRuns] [queries.ts:useRedisQueueInspector] [queries.ts:useDashboardStats]
- Collector and public survey hooks create, update, and delete collectors and submit responses for a public token. [queries.ts:useCreateCollector] [queries.ts:useUpdateCollector] [queries.ts:useDeleteCollector] [queries.ts:useSubmitPublicResponse]
- Dataset hooks read dataset details, save role mappings, start anonymization, purge raw data, and request the distribution demo. [queries.ts:useDataset] [queries.ts:useSaveDatasetMapping] [queries.ts:useStartDatasetAnonymizationRun] [queries.ts:usePurgeDataset] [queries.ts:useSyntheticDemo]
- Parquet hooks read export status, answer distributions, numeric summaries, trends, missingness, completion, and cross-tabs. The export mutation starts an export batch. [queries.ts:useParquetStatus] [queries.ts:useParquetAnswerDistribution] [queries.ts:useParquetNumericSummary] [queries.ts:useParquetTrend] [queries.ts:useParquetMissingAnalysis] [queries.ts:useParquetCompletion] [queries.ts:useParquetCrossTab] [queries.ts:useParquetExport]
- Zod schemas and TypeScript types describe forms and API payloads, including response timings, collectors, uploaded datasets, and Parquet results. [schemas.ts:loginSchema] [schemas.ts:responseSubmissionSchema] [schemas.ts:collectorSchema] [schemas.ts:UploadedDataset] [schemas.ts:ParquetSummary]
- `createSurveyMachine` accepts questions, branch rules, and a completion callback. It receives `ANSWER` and `NEXT` events and passes collected answers and timings to the callback. [survey-machine.ts:createSurveyMachine] [survey-machine.ts:SurveyEvent]
- `checkGeolocationPermission` reads permission state. `requestGpsPermissionExtended` returns location and permission details, while `requestGpsPermission` returns only coordinates or `null`. `downloadCsv` accepts headers, rows, and a filename. [geolocation.ts:checkGeolocationPermission] [geolocation.ts:requestGpsPermissionExtended] [geolocation.ts:requestGpsPermission] [csv.ts:downloadCsv]
- Public submissions use `publicResponseSubmissionSchema`. Completion and cross-tab reads return `ParquetCompletion` and `ParquetCrossTab`. Browser helpers export `GpsCoordinates` and `GpsResult`, and the survey machine exports `SurveyContext`. [schemas.ts:publicResponseSubmissionSchema] [schemas.ts:ParquetCompletion] [schemas.ts:ParquetCrossTab] [geolocation.ts:GpsCoordinates] [geolocation.ts:GpsResult] [survey-machine.ts:SurveyContext]

## Invariants

- HTTP 204 responses resolve to `undefined`. Failed HTTP responses throw an error carrying the status and any returned detail. [api.ts:handleResponse] [api.ts:ApiClientError]
- Survey questions run in `order` by default. The machine ignores branch rules with missing question IDs and checks the remaining rules in input order for the first matching `equals`, `not_equals`, or `contains` condition. [survey-machine.ts:createSurveyMachine]
- The branch-rule response schema carries `condition_json` as a JSON string. The creation schema carries it as a structured condition. [schemas.ts:branchRuleResponseSchema] [schemas.ts:branchRuleCreateSchema]

## Side Effects

- The API client sends browser requests with credentials and prefixes paths with `VITE_API_URL` when set. The dataset upload hook sends multipart data to the same-origin upload path. [api.ts:BASE_URL] [api.ts:api] [queries.ts:useUploadDataset]
- Login invalidates authentication queries. Logout clears the query cache and loads `/login`. Individual anonymization run queries poll every two seconds until status reaches `completed` or `failed`. [queries.ts:useLogin] [queries.ts:useLogout] [queries.ts:useAnonymizationRun]
- The GPS helper asks the browser for a high-accuracy location. CSV export downloads a browser-generated file. [geolocation.ts:requestGpsPermissionExtended] [csv.ts:downloadCsv]

## Verification

- From `frontend`, run `pnpm build`.

## Offline persistence

`offline-store.ts` wraps IndexedDB transactions. Queue inserts are atomic and preserve the first body for each interview ID. `offline.ts` partitions records by user, verifies the active account before sync, retains uncertain uploads, and deletes them only after validating the server acknowledgement. Network failures retry with bounded exponential delay; conflicts remain visible for manual attention. Offline identity fallback is allowed only for network failures, and logout removes the cached identity. [offline-store.ts:saveIfAbsent] [offline.ts:saveInterview] [offline.ts:syncInterviews] [offline.ts:currentUserWithOffline]
