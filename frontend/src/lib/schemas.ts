import { z } from 'zod/v4';

// --- Auth ---
export const loginSchema = z.object({
  email: z.email('Please enter a valid email address'),
  password: z.string().min(1, 'Password is required'),
});
export type LoginInput = z.infer<typeof loginSchema>;

// --- User ---
// Backend returns: { id, name, email, role }
export const userSchema = z.object({
  id: z.number(),
  name: z.string(),
  email: z.string(),
  role: z.enum(['admin', 'enumerator', 'organization']),
});
export type User = z.infer<typeof userSchema>;

// --- Survey ---
export const surveyCreateSchema = z.object({
  title: z.string().min(3, 'Title must be at least 3 characters'),
  description: z.string().min(10, 'Description must be at least 10 characters'),
});
export type SurveyCreateInput = z.infer<typeof surveyCreateSchema>;

export const surveySchema = z.object({
  id: z.number(),
  title: z.string(),
  description: z.string().nullable().optional(),
  created_by: z.number(),
  created_at: z.string(),
  is_active: z.boolean(),
  branch_rules: z.array(z.lazy(() => branchRuleResponseSchema)).optional(),
  questions: z.array(z.lazy(() => questionSchema)).optional(),
});
export type Survey = z.infer<typeof surveySchema>;

// --- Question ---
export const questionCreateSchema = z.object({
  text: z.string().min(10, 'Question must be at least 10 characters'),
  type: z.enum(['single_select', 'multi_select', 'free_text']),
  options_json: z.string().nullable().optional(),
  order: z.number().int().min(0, 'Order must be non-negative'),
  ai_generated: z.boolean().optional(),
});
export type QuestionCreateInput = z.infer<typeof questionCreateSchema>;

// Matches backend QuestionResponse exactly
export const questionSchema = z.object({
  id: z.number(),
  survey_id: z.number(),
  text: z.string(),
  type: z.enum(['single_select', 'multi_select', 'free_text']),
  options_json: z.string().nullable().optional(),
  order: z.number(),
  ai_generated: z.boolean(),
  validation_status: z.string(),
});
export type Question = z.infer<typeof questionSchema>;

// --- Branch Rules ---
export const branchConditionSchema = z.object({
  question_id: z.number(),
  operator: z.enum(['equals', 'not_equals', 'contains']),
  value: z.string(),
});
export type BranchCondition = z.infer<typeof branchConditionSchema>;

// condition_json is stored as a JSON string in the backend DB
export const branchRuleResponseSchema = z.object({
  id: z.number(),
  survey_id: z.number(),
  from_question_id: z.number(),
  condition_json: z.string(), // raw JSON string from backend
  to_question_id: z.number(),
});
export type BranchRuleResponse = z.infer<typeof branchRuleResponseSchema>;
export type BranchRule = z.infer<typeof branchRuleResponseSchema>;

// For creating branch rules, we send a condition dict
export const branchRuleCreateSchema = z.object({
  from_question_id: z.number(),
  condition_json: branchConditionSchema,
  to_question_id: z.number(),
});
export type BranchRuleInput = z.infer<typeof branchRuleCreateSchema>;

// --- Answers & Responses ---
export const answerSubmissionSchema = z.object({
  question_id: z.number(),
  value: z.string(),
  answer_duration_seconds: z.number().default(0),
});
export type AnswerSubmission = z.infer<typeof answerSubmissionSchema>;

export const questionTimingSchema = z.object({
  question_id: z.number(),
  duration_ms: z.number(),
});
export type QuestionTiming = z.infer<typeof questionTimingSchema>;

export const responseSubmissionSchema = z.object({
  duration_seconds: z.number().optional(),
  gps_lat: z.number().nullable().optional(),
  gps_lng: z.number().nullable().optional(),
  answers: z.array(answerSubmissionSchema),
  // Paradata additions:
  question_timings: z.array(questionTimingSchema).optional(),
  gps_start_lat: z.number().nullable().optional(),
  gps_start_lng: z.number().nullable().optional(),
  gps_end_lat: z.number().nullable().optional(),
  gps_end_lng: z.number().nullable().optional(),
  gps_available: z.boolean().optional(),
  total_duration_ms: z.number().optional(),
});
export type ResponseSubmissionInput = z.infer<typeof responseSubmissionSchema>;

// Matches backend ResponseResponse
export const surveyResponseSchema = z.object({
  id: z.number(),
  survey_id: z.number(),
  enumerator_id: z.number().nullable().optional(),  // null for public-link responses
  submitted_at: z.string(),
  duration_seconds: z.number().nullable().optional(),
  gps_lat: z.number().nullable().optional(),
  gps_lng: z.number().nullable().optional(),
  enumerator_name: z.string().nullable().optional(),
});
export type SurveyResponse = z.infer<typeof surveyResponseSchema>;

export const answerResponseSchema = z.object({
  id: z.number(),
  response_id: z.number(),
  question_id: z.number(),
  value: z.string().nullable().optional(),
  answer_duration_seconds: z.number().nullable().optional(),
  question_text: z.string().nullable().optional(),
});
export type AnswerResponse = z.infer<typeof answerResponseSchema>;

export const responseDetailSchema = surveyResponseSchema.extend({
  answers: z.array(answerResponseSchema),
});
export type ResponseDetail = z.infer<typeof responseDetailSchema>;


// --- AI ---
export const aiGenerateSchema = z.object({
  topic: z.string().min(3, 'Topic must be at least 3 characters'),
  n: z.number().int().min(1).max(10).default(5),
  question_type: z.enum(['single_select', 'multi_select', 'free_text']).default('single_select'),
});
export type AIGenerateInput = z.infer<typeof aiGenerateSchema>;

export const aiQuestionCandidateSchema = z.object({
  text: z.string(),
  type: z.string(),
  options: z.array(z.string()).optional(),
  validation_status: z.string().optional(),
  validation_notes: z.string().optional(),
});
export type AIQuestionCandidate = z.infer<typeof aiQuestionCandidateSchema>;

export const branchSuggestionConditionSchema = z.object({
  operator: z.enum(['equals', 'not_equals', 'contains']),
  value: z.string(),
});

export const branchSuggestionSchema = z.object({
  from_question_id: z.number(),
  condition: branchSuggestionConditionSchema,
  to_question_id: z.number(),
  rationale: z.string(),
});
export type BranchSuggestion = z.infer<typeof branchSuggestionSchema>;

// --- Fraud ---
// Matches backend FraudScoreResponse exactly
export const fraudScoreSchema = z.object({
  id: z.number(),
  response_id: z.number(),
  score: z.number(),
  features_json: z.string().nullable().optional(),
  explanation: z.string().nullable().optional(),
  status: z.enum(['pending', 'reviewed', 'confirmed_fraud', 'dismissed']),
  enumerator_name: z.string().nullable().optional(),
  survey_title: z.string().nullable().optional(),
});
export type FraudScore = z.infer<typeof fraudScoreSchema>;

// Backend /api/fraud/summary returns [{enumerator_name, scores}]
export const fraudSummaryItemSchema = z.object({
  enumerator_name: z.string(),
  scores: z.array(z.number()),
});
export type FraudSummaryItem = z.infer<typeof fraudSummaryItemSchema>;

// --- Anonymization ---
export const anonymizedRecordSchema = z.object({
  id: z.number(),
  response_id: z.number(),
  generalized_fields_json: z.string().nullable().optional(),
  risk_metric: z.number().nullable().optional(),
});
export type AnonymizedRecord = z.infer<typeof anonymizedRecordSchema>;

// --- Analytics ---
// Matches backend DashboardStats exactly
export const dashboardStatsSchema = z.object({
  active_surveys: z.number(),
  total_responses: z.number(),
  pending_fraud_reviews: z.number(),
  last_anonymized_run: z.string().nullable().optional(),
});
export type DashboardStats = z.infer<typeof dashboardStatsSchema>;

// --- Anonymization Pipeline (Celery-based) ---

export const anonymizationRunSchema = z.object({
  id: z.number(),
  survey_id: z.number().nullable().optional(),
  source_type: z.enum(['survey_response', 'uploaded_dataset']).optional(),
  dataset_id: z.number().nullable().optional(),
  status: z.enum(['queued', 'running', 'completed', 'failed']),
  k_threshold: z.number(),
  l_diversity_threshold: z.number().nullable().optional(),
  progress_pct: z.number(),
  total_records: z.number().nullable().optional(),
  processed_records: z.number(),
  error_message: z.string().nullable().optional(),
});
export type AnonymizationRun = z.infer<typeof anonymizationRunSchema>;

export const anonymizationRunCreateSchema = z.object({
  k_threshold: z.number().int().min(2, 'k must be at least 2'),
  l_diversity_threshold: z.number().int().min(2).nullable().optional(),
});
export type AnonymizationRunCreateInput = z.infer<typeof anonymizationRunCreateSchema>;

export const anonymizedResponseItemSchema = z.object({
  id: z.number(),
  run_id: z.number(),
  original_response_id: z.number().nullable().optional(),
  anonymized_payload: z.record(z.string(), z.unknown()),
  equivalence_class_key: z.string(),
});
export type AnonymizedResponseItem = z.infer<typeof anonymizedResponseItemSchema>;

export const anonymizationResultsSchema = z.object({
  run_id: z.number(),
  total: z.number(),
  page: z.number(),
  page_size: z.number(),
  redaction_failed_count: z.number(),
  items: z.array(anonymizedResponseItemSchema),
});
export type AnonymizationResults = z.infer<typeof anonymizationResultsSchema>;

// --- External Uploaded Datasets ---

export type DatasetRole =
  | 'direct_identifier'
  | 'quasi_identifier'
  | 'sensitive'
  | 'free_text'
  | 'gps_lat'
  | 'gps_lon'
  | 'date'
  | 'duration_seconds'
  | 'ignore';

export interface DatasetColumnMappingItem {
  column_name: string;
  role: DatasetRole;
}

export interface UploadedDataset {
  id: number;
  filename: string;
  uploaded_by: number;
  row_count: number;
  column_names: string[];
  status: 'pending_mapping' | 'ready' | 'purged';
  created_at: string;
  purged_at?: string | null;
  mappings?: DatasetColumnMappingItem[];
}

export interface DatasetUploadResponse {
  dataset_id: number;
  filename: string;
  row_count: number;
  column_names: string[];
  preview_rows: Record<string, unknown>[];
  status: 'pending_mapping' | 'ready' | 'purged';
}

// --- Synthetic Distribution Demo ---
export interface SyntheticDemoColumn {
  column_name: string;
  is_numeric: boolean;
  // Numeric columns
  bins?: string[];
  real_counts?: number[];
  noised_counts?: number[];
  // Categorical columns
  categories?: string[];
}

export interface SyntheticDemoResult {
  dataset_id: number;
  epsilon: number;
  total_rows: number;
  dropped_columns: string[];
  passthrough_columns: string[];
  columns: SyntheticDemoColumn[];
}

// --- Collectors ---

export const collectorSchema = z.object({
  id: z.number(),
  survey_id: z.number(),
  collector_type: z.enum(['enumerator_app', 'public_link']),
  status: z.enum(['active', 'closed']),
  public_token: z.string().nullable().optional(),
  response_limit: z.number().nullable().optional(),
  expires_at: z.string().nullable().optional(),
  created_at: z.string(),
  created_by: z.number(),
  response_count: z.number(),
  shareable_url: z.string().nullable().optional(),
});
export type Collector = z.infer<typeof collectorSchema>;

export const collectorCreateSchema = z.object({
  collector_type: z.enum(['enumerator_app', 'public_link']),
  response_limit: z.number().int().positive().nullable().optional(),
  expires_at: z.string().nullable().optional(),  // ISO string
});
export type CollectorCreateInput = z.infer<typeof collectorCreateSchema>;

// --- Public Survey ---

export const publicSurveySchema = z.object({
  id: z.number(),
  title: z.string(),
  description: z.string().nullable().optional(),
  questions: z.array(questionSchema).default([]),
  branch_rules: z.array(branchRuleResponseSchema).default([]),
});
export type PublicSurvey = z.infer<typeof publicSurveySchema>;

export const publicResponseSubmissionSchema = z.object({
  answers: z.array(answerSubmissionSchema),
  total_duration_ms: z.number().optional(),
  duration_seconds: z.number().optional(),
  question_timings: z.array(questionTimingSchema).optional(),
  respondent_session_id: z.string().optional(),
  gps_available: z.boolean().optional(),
  gps_lat: z.number().nullable().optional(),
  gps_lng: z.number().nullable().optional(),
});
export type PublicResponseSubmissionInput = z.infer<typeof publicResponseSubmissionSchema>;

// --- Parquet analytics (DuckDB over published files) ---

/** GET /api/analytics/parquet/status/{survey_id} */
export interface ParquetStatus {
  survey_id: number;
  outbox: Record<string, number>; // status → row count (pending/processing/processed/failed/deleted)
  analytics_available: boolean;
  available_surveys: number[];
}

/** GET /api/analytics/parquet/summary/{survey_id} */
export interface ParquetSummary {
  survey_id: number;
  responses: number;
  answers: number;
  questions: number;
  missing_answers: number;
  first_submitted: string | null;
  last_submitted: string | null;
}

export type ParquetValueType =
  | 'missing'
  | 'numeric'
  | 'boolean'
  | 'date'
  | 'choice'
  | 'multi_choice'
  | 'text';

/** GET /api/analytics/parquet/answer-distribution/{survey_id}/{question_id} */
export interface ParquetDistribution {
  survey_id: number;
  question_id: number;
  answered_responses: number;
  categories: { value: string; value_type: ParquetValueType; count: number }[];
  options: { option: string; count: number }[]; // multi-select per-option counts
  question_text: string;
}

/** GET /api/analytics/parquet/numeric-summary/{survey_id}/{question_id} */
export interface ParquetNumericSummary {
  survey_id: number;
  question_id: number;
  numeric_answers: number;
  min: number | null;
  max: number | null;
  mean: number | null;
  std: number | null;
  percentiles: { p25: number; p50: number; p75: number } | null;
  question_text: string;
}

/** GET /api/analytics/parquet/trend/{survey_id} */
export interface ParquetTrend {
  survey_id: number;
  trend: { date: string; count: number }[];
}

/** GET /api/analytics/parquet/missing/{survey_id} */
export interface ParquetMissingAnalysis {
  survey_id: number;
  total_responses: number;
  questions: {
    question_id: number;
    order: number;
    type: string;
    answered_responses: number;
    missing_responses: number;
    question_text: string;
  }[];
}

/** POST /api/analytics/parquet/export — one bounded outbox batch */
export interface ParquetExportSummary {
  claimed: number;
  succeeded: number;
  failed: number;
  retention_deleted: number;
  surveys_removed: number;
  surveys_processed: { survey_id: number; answers: number }[];
  surveys_failed: { survey_id: number; error: string }[];
}

/** GET /api/analytics/parquet/completion/{survey_id} */
export interface ParquetCompletionBucket {
  label: string;
  count: number;
}

export interface ParquetCompletion {
  survey_id: number;
  total_responses: number;
  questions: number;
  fully_completed: number;
  partial_completed: number;
  untouched: number;
  full_completion_rate: number; // 0-100
  avg_answer_rate: number;      // 0-100
  avg_answers_per_response: number;
  buckets: ParquetCompletionBucket[];
}

/** GET /api/analytics/parquet/cross-tab/{survey_id}?row_question_id=&col_question_id= */
export interface ParquetCrossTab {
  survey_id: number;
  row_question_id: number;
  col_question_id: number;
  row_question_text: string;
  col_question_text: string;
  cells: { row: string; col: string; count: number }[];
  row_keys: { value: string; total: number }[];
  col_keys: { value: string; total: number }[];
  total_paired: number;
  row_answered: number;
  col_answered: number;
  row_truncated: boolean;
  col_truncated: boolean;
}
