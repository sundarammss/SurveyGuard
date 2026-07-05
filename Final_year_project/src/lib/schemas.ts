import { z } from 'zod/v4';

// --- Auth ---
export const loginSchema = z.object({
  email: z.email('Please enter a valid email address'),
  password: z.string().min(1, 'Password is required'),
});
export type LoginInput = z.infer<typeof loginSchema>;

// --- User ---
export const userSchema = z.object({
  id: z.number(),
  email: z.string(),
  role: z.enum(['admin', 'enumerator']),
  full_name: z.string().optional(),
  region: z.string().optional(),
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
  description: z.string(),
  created_by: z.number(),
  created_at: z.string(),
  updated_at: z.string().optional(),
  is_active: z.boolean().optional(),
  branch_rules: z.array(z.any()).optional(),
  questions: z.array(z.lazy(() => questionSchema)).optional(),
});
export type Survey = z.infer<typeof surveySchema>;

// --- Question ---
export const questionCreateSchema = z.object({
  text: z.string().min(10, 'Question must be at least 10 characters'),
  type: z.enum(['single_select', 'multi_select', 'free_text']),
  options: z.array(z.string()).optional(),
  order: z.number().int().min(0, 'Order must be non-negative'),
});
export type QuestionCreateInput = z.infer<typeof questionCreateSchema>;

export const questionSchema = z.object({
  id: z.number(),
  survey_id: z.number(),
  text: z.string(),
  type: z.enum(['single_select', 'multi_select', 'free_text']),
  options: z.array(z.string()).nullable().optional(),
  order: z.number(),
});
export type Question = z.infer<typeof questionSchema>;

// --- Branch Rules ---
export const branchConditionSchema = z.object({
  question_id: z.number(),
  operator: z.enum(['equals', 'not_equals', 'contains']),
  value: z.string(),
});
export type BranchCondition = z.infer<typeof branchConditionSchema>;

export const branchRuleSchema = z.object({
  from_question_id: z.number(),
  condition: branchConditionSchema,
  to_question_id: z.number(),
});
export type BranchRuleInput = z.infer<typeof branchRuleSchema>;

export const branchRuleResponseSchema = z.object({
  id: z.number(),
  survey_id: z.number(),
  from_question_id: z.number(),
  condition_json: branchConditionSchema,
  to_question_id: z.number(),
});
export type BranchRuleResponse = z.infer<typeof branchRuleResponseSchema>;
export type BranchRule = z.infer<typeof branchRuleResponseSchema>;

// --- Answers & Responses ---
export const answerSchema = z.object({
  question_id: z.number(),
  value: z.union([z.string(), z.array(z.string())]),
});
export type AnswerInput = z.infer<typeof answerSchema>;

export const responseSubmissionSchema = z.object({
  answers: z.array(answerSchema),
  paradata: z.object({
    total_duration_seconds: z.number(),
    per_question_timings: z.record(z.string(), z.number()),
    gps_latitude: z.number(),
    gps_longitude: z.number(),
  }),
});
export type ResponseSubmissionInput = z.infer<typeof responseSubmissionSchema>;

export const surveyResponseSchema = z.object({
  id: z.number(),
  survey_id: z.number(),
  enumerator_id: z.number(),
  submitted_at: z.string(),
  answers: z.array(
    z.object({
      id: z.number(),
      question_id: z.number(),
      value: z.union([z.string(), z.array(z.string())]),
    })
  ),
  paradata: z
    .object({
      total_duration_seconds: z.number().optional(),
      per_question_timings: z.record(z.string(), z.number()).optional(),
      gps_latitude: z.number().optional(),
      gps_longitude: z.number().optional(),
    })
    .optional(),
});
export type SurveyResponse = z.infer<typeof surveyResponseSchema>;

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
  quality_score: z.number().optional(),
  passed: z.boolean().optional(),
});
export type AIQuestionCandidate = z.infer<typeof aiQuestionCandidateSchema>;

// --- Fraud ---
export const fraudScoreSchema = z.object({
  id: z.number(),
  response_id: z.number(),
  survey_id: z.number(),
  enumerator_id: z.number(),
  enumerator_name: z.string().optional(),
  enumerator_email: z.string().optional(),
  survey_title: z.string().optional(),
  score: z.number(),
  feature_time: z.number().optional(),
  feature_gps: z.number().optional(),
  feature_straightlining: z.number().optional(),
  feature_outlier: z.number().optional(),
  feature_velocity: z.number().optional(),
  features_json: z.string().optional(),
  explanation: z.string().optional(),
  status: z.enum(['pending', 'reviewed', 'confirmed_fraud', 'dismissed']),
  scored_at: z.string(),
});
export type FraudScore = z.infer<typeof fraudScoreSchema>;

export const fraudSummarySchema = z.object({
  total_scored: z.number(),
  pending_review: z.number(),
  confirmed_fraud: z.number(),
  dismissed: z.number(),
  avg_score: z.number(),
});
export type FraudSummary = z.infer<typeof fraudSummarySchema>;

// --- Anonymization ---
export const anonymizedRecordSchema = z.object({
  id: z.number(),
  original_response_id: z.number().optional(),
  generalized_data: z.record(z.string(), z.unknown()),
  k_group_size: z.number().optional(),
});
export type AnonymizedRecord = z.infer<typeof anonymizedRecordSchema>;

export const anonymizeDiffSchema = z.object({
  response_id: z.number(),
  field: z.string(),
  original: z.string(),
  anonymized: z.string(),
  action: z.enum(['generalized', 'suppressed', 'unchanged']),
});
export type AnonymizeDiff = z.infer<typeof anonymizeDiffSchema>;

// --- Analytics ---
export const dashboardStatsSchema = z.object({
  active_surveys: z.number(),
  total_responses: z.number(),
  pending_reviews: z.number(),
  last_anonymized_at: z.string().nullable(),
});
export type DashboardStats = z.infer<typeof dashboardStatsSchema>;

export const responsesOverTimeSchema = z.object({
  date: z.string(),
  count: z.number(),
});
export type ResponsesOverTime = z.infer<typeof responsesOverTimeSchema>;

export const answerDistributionSchema = z.object({
  value: z.string(),
  count: z.number(),
});
export type AnswerDistribution = z.infer<typeof answerDistributionSchema>;

export const fraudDistributionSchema = z.object({
  enumerator: z.string(),
  score: z.number(),
  survey_title: z.string().optional(),
});
export type FraudDistributionItem = z.infer<typeof fraudDistributionSchema>;
