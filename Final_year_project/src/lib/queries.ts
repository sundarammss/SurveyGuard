import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from './api';
import type {
  User,
  Survey,
  SurveyCreateInput,
  QuestionCreateInput,
  Question,
  BranchRule,
  BranchRuleInput,
  ResponseSubmissionInput,
  SurveyResponse,
  FraudScore,
  FraudSummary,
  AIGenerateInput,
  AIQuestionCandidate,
  AnonymizedRecord,
  AnonymizeDiff,
  DashboardStats,
  ResponsesOverTime,
  AnswerDistribution,
  FraudDistributionItem,
} from './schemas';

// =======================================
// Auth
// =======================================
export function useCurrentUser() {
  return useQuery<User>({
    queryKey: ['auth', 'me'],
    queryFn: () => api.get('/api/auth/me'),
    retry: false,
    staleTime: 5 * 60 * 1000,
  });
}

export function useLogin() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: { email: string; password: string }) =>
      api.post<User>('/api/auth/login', data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['auth'] });
    },
  });
}

export function useLogout() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.post('/api/auth/logout'),
    onSuccess: () => {
      qc.clear();
    },
  });
}

// =======================================
// Surveys
// =======================================
export function useSurveys() {
  return useQuery<Survey[]>({
    queryKey: ['surveys'],
    queryFn: () => api.get('/api/surveys'),
  });
}

export function useSurvey(id: number) {
  return useQuery<Survey>({
    queryKey: ['surveys', id],
    queryFn: () => api.get(`/api/surveys/${id}`),
    enabled: !!id,
  });
}

export function useCreateSurvey() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: SurveyCreateInput) =>
      api.post<Survey>('/api/surveys', data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['surveys'] });
    },
  });
}

export function useBranchRules(surveyId: number) {
  return useQuery<BranchRule[]>({
    queryKey: ['surveys', surveyId, 'branch-rules'],
    queryFn: () => api.get(`/api/surveys/${surveyId}/branch-rules`),
    enabled: !!surveyId,
  });
}

export function useSaveBranchRules(surveyId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (rules: BranchRuleInput[]) =>
      api.put<BranchRule[]>(`/api/surveys/${surveyId}/branch-rules`, rules),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['surveys', surveyId] });
    },
  });
}

// =======================================
// Questions
// =======================================
export function useAddQuestion(surveyId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: QuestionCreateInput) =>
      api.post<Question>(`/api/surveys/${surveyId}/questions`, data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['surveys', surveyId] });
    },
  });
}

export function useUpdateQuestion(surveyId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ questionId, data }: { questionId: number; data: Partial<QuestionCreateInput> }) =>
      api.patch<Question>(`/api/surveys/${surveyId}/questions/${questionId}`, data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['surveys', surveyId] });
    },
  });
}

export function useDeleteQuestion(surveyId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (questionId: number) =>
      api.delete(`/api/surveys/${surveyId}/questions/${questionId}`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['surveys', surveyId] });
    },
  });
}

export function useGenerateAIQuestions() {
  return useMutation({
    mutationFn: (data: AIGenerateInput) =>
      api.post<AIQuestionCandidate[]>('/api/ai/generate-questions', data),
  });
}

// =======================================
// Responses
// =======================================
export function useSubmitResponse(surveyId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: ResponseSubmissionInput) =>
      api.post(`/api/surveys/${surveyId}/responses`, data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['surveys', surveyId, 'responses'] });
    },
  });
}

export function useSurveyResponses(surveyId: number) {
  return useQuery<SurveyResponse[]>({
    queryKey: ['surveys', surveyId, 'responses'],
    queryFn: () => api.get(`/api/surveys/${surveyId}/responses`),
    enabled: !!surveyId,
  });
}

export function useResponseDetail(responseId: number) {
  return useQuery<SurveyResponse>({
    queryKey: ['responses', responseId],
    queryFn: () => api.get(`/api/responses/${responseId}`),
    enabled: !!responseId,
  });
}

// =======================================
// Fraud
// =======================================
export function useFraudScores(filters?: {
  survey_id?: number;
  status?: string;
  min_score?: number;
}) {
  return useQuery<FraudScore[]>({
    queryKey: ['fraud', 'scores', filters],
    queryFn: () => {
      const params = new URLSearchParams();
      if (filters?.survey_id) params.set('survey_id', String(filters.survey_id));
      if (filters?.status) params.set('status', filters.status);
      if (filters?.min_score !== undefined) params.set('min_score', String(filters.min_score));
      const qs = params.toString();
      return api.get(`/api/fraud/scores${qs ? `?${qs}` : ''}`);
    },
  });
}

export function useFraudDetail(scoreId: number) {
  return useQuery<FraudScore>({
    queryKey: ['fraud', 'scores', scoreId],
    queryFn: () => api.get(`/api/fraud/scores/${scoreId}`),
    enabled: !!scoreId,
  });
}

export function useTriggerScoring(surveyId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.post(`/api/fraud/score/${surveyId}`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['fraud'] });
    },
  });
}

export function useUpdateFraudStatus(scoreId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (status: string) =>
      api.patch(`/api/fraud/scores/${scoreId}`, { status }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['fraud'] });
    },
  });
}

export function useFraudSummary() {
  return useQuery<FraudSummary>({
    queryKey: ['fraud', 'summary'],
    queryFn: () => api.get('/api/fraud/summary'),
  });
}

// =======================================
// Anonymization
// =======================================
export function useRawResponses(surveyId: number) {
  return useQuery<SurveyResponse[]>({
    queryKey: ['surveys', surveyId, 'raw'],
    queryFn: () => api.get(`/api/surveys/${surveyId}/responses/raw`),
    enabled: !!surveyId,
  });
}

export function useAnonymizedData(surveyId: number) {
  return useQuery<AnonymizedRecord[]>({
    queryKey: ['surveys', surveyId, 'anonymized'],
    queryFn: () => api.get(`/api/surveys/${surveyId}/anonymized`),
    enabled: !!surveyId,
  });
}

export function useGenerateAnonymized(surveyId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.post(`/api/surveys/${surveyId}/anonymize`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['surveys', surveyId, 'anonymized'] });
    },
  });
}

export function useAnonymizeDiff(surveyId: number) {
  return useQuery<AnonymizeDiff[]>({
    queryKey: ['surveys', surveyId, 'anonymize', 'diff'],
    queryFn: () => api.get(`/api/surveys/${surveyId}/anonymize/diff`),
    enabled: !!surveyId,
  });
}

// =======================================
// Analytics
// =======================================
export function useDashboardStats() {
  return useQuery<DashboardStats>({
    queryKey: ['analytics', 'dashboard'],
    queryFn: () => api.get('/api/analytics/dashboard'),
  });
}

export function useResponsesOverTime(surveyId?: number) {
  return useQuery<ResponsesOverTime[]>({
    queryKey: ['analytics', 'responses-over-time', surveyId],
    queryFn: () => {
      const qs = surveyId ? `?survey_id=${surveyId}` : '';
      return api.get(`/api/analytics/responses-over-time${qs}`);
    },
  });
}

export function useAnswerDistribution(surveyId: number, questionId: number) {
  return useQuery<AnswerDistribution[]>({
    queryKey: ['analytics', 'answer-distribution', surveyId, questionId],
    queryFn: () =>
      api.get(`/api/analytics/answer-distribution?survey_id=${surveyId}&question_id=${questionId}`),
    enabled: !!surveyId && !!questionId,
  });
}

export function useFraudDistribution(surveyId?: number) {
  return useQuery<FraudDistributionItem[]>({
    queryKey: ['analytics', 'fraud-distribution', surveyId],
    queryFn: () => {
      const qs = surveyId ? `?survey_id=${surveyId}` : '';
      return api.get(`/api/analytics/fraud-distribution${qs}`);
    },
  });
}
