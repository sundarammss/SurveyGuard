import { currentUserWithOffline } from './offline';
import { removeRecord, saveRecord } from './offline-store';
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
  ResponseDetail,
  FraudScore,
  FraudSummaryItem,
  AIGenerateInput,
  AIQuestionCandidate,
  BranchSuggestion,
  AnonymizedRecord,
  DashboardStats,
  AnonymizationRun,
  AnonymizationRunCreateInput,
  AnonymizationResults,
  UploadedDataset,
  DatasetUploadResponse,
  DatasetColumnMappingItem,
  SyntheticDemoResult,
  Collector,
  CollectorCreateInput,
  PublicSurvey,
  PublicResponseSubmissionInput,
  ParquetStatus,
  ParquetSummary,
  ParquetDistribution,
  ParquetNumericSummary,
  ParquetTrend,
  ParquetMissingAnalysis,
  ParquetExportSummary,
  ParquetCompletion,
  ParquetCrossTab,
} from './schemas';

// =======================================
// Auth
// =======================================
export function useCurrentUser() {
  return useQuery<User>({
    queryKey: ['auth', 'me'],
    queryFn: currentUserWithOffline,
    networkMode: 'always',
    retry: false,
    staleTime: 5 * 60 * 1000,
  });
}

export function useLogin() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: { email: string; password: string }) =>
      api.post<User>('/api/auth/login', data),
    onSuccess: async (user) => {
      qc.clear();
      qc.setQueryData(['auth', 'me'], user);
      if (user.role === 'enumerator') await saveRecord('offline-user', user).catch(() => {});
      else await removeRecord('offline-user').catch(() => {});
    },
  });
}

export function useLogout() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.post('/api/auth/logout'),
    onSuccess: async () => {
      await removeRecord('offline-user').catch(() => {});
      qc.clear();
      window.location.href = '/login';
    },
  });
}

// =======================================
// Surveys
// =======================================
export function useSurveys() {
  return useQuery<Survey[]>({
    queryKey: ['surveys'],
    queryFn: () => api.get('/api/surveys/'),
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
      api.post<Survey>('/api/surveys/', data),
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
    // Backend accepts POST with a list of BranchRuleCreate
    mutationFn: (rules: BranchRuleInput[]) =>
      api.post<BranchRule[]>(`/api/surveys/${surveyId}/branch-rules`, rules),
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
    // Backend uses PUT, not PATCH
    mutationFn: ({ questionId, data }: { questionId: number; data: Partial<QuestionCreateInput> }) =>
      api.put<Question>(`/api/surveys/${surveyId}/questions/${questionId}`, data),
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

export function useSuggestBranchLogic() {
  return useMutation({
    mutationFn: (questions: { id: number; text: string; type: string; options: string[] | null }[]) =>
      api.post<BranchSuggestion[]>('/api/ai/suggest-branch-logic', { questions }),
  });
}

// =======================================
// Responses
// =======================================
export function useSubmitResponse(surveyId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: ResponseSubmissionInput) =>
      api.post<SurveyResponse>(`/api/surveys/${surveyId}/responses`, data),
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
  return useQuery<ResponseDetail>({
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

// Returns [{enumerator_name: string, scores: number[]}]
export function useFraudSummary() {
  return useQuery<FraudSummaryItem[]>({
    queryKey: ['fraud', 'summary'],
    queryFn: () => api.get('/api/fraud/summary'),
  });
}

// =======================================
// Anonymization
// =======================================
export function useRawResponses(surveyId: number) {
  // Correct backend URL is /api/surveys/{id}/raw (not /responses/raw)
  return useQuery({
    queryKey: ['surveys', surveyId, 'raw'],
    queryFn: () => api.get(`/api/surveys/${surveyId}/raw`),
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

// ── New Celery-based anonymization pipeline ──────────────────────────────────

export function useStartAnonymizationRun(surveyId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: { k_threshold: number; l_diversity_threshold?: number | null }) =>
      api.post<AnonymizationRun>(`/api/surveys/${surveyId}/anonymization-runs`, data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['surveys', surveyId, 'anonymization-runs'] });
      qc.invalidateQueries({ queryKey: ['anonymization-runs'] });
    },
  });
}

export function useAnonymizationRun(runId: number | null) {
  return useQuery<AnonymizationRun>({
    queryKey: ['anonymization-runs', runId],
    queryFn: () => api.get(`/api/anonymization-runs/${runId}`),
    enabled: !!runId,
    // Poll every 2 s while run is in-flight; stop once terminal
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      if (status === 'completed' || status === 'failed') return false;
      return 2000;
    },
  });
}

export function useAnonymizationResults(runId: number | null, page: number) {
  return useQuery<AnonymizationResults>({
    queryKey: ['anonymization-runs', runId, 'results', page],
    queryFn: () =>
      api.get(`/api/anonymization-runs/${runId}/results?page=${page}&page_size=50`),
    enabled: !!runId,
  });
}

export function useSurveyAnonymizationRuns(surveyId: number) {
  return useQuery<AnonymizationRun[]>({
    queryKey: ['surveys', surveyId, 'anonymization-runs'],
    queryFn: () => api.get(`/api/surveys/${surveyId}/anonymization-runs`),
    enabled: !!surveyId,
  });
}

export function useLatestAnonymizationRun(surveyId: number) {
  return useQuery<AnonymizationRun>({
    queryKey: ['surveys', surveyId, 'anonymization-runs', 'latest'],
    queryFn: () => api.get(`/api/surveys/${surveyId}/anonymization-runs/latest`),
    enabled: !!surveyId,
    retry: false,
  });
}

export function useAllAnonymizationRuns(status?: string, enabled = true) {
  return useQuery<AnonymizationRun[]>({
    queryKey: ['anonymization-runs', 'all', status],
    queryFn: () => {
      const qs = status ? `?status=${status}` : '';
      return api.get(`/api/anonymization-runs${qs}`);
    },
    enabled,
    refetchInterval: enabled ? 3000 : false, // Poll every 3s while visible
  });
}

export function useRedisQueueInspector(enabled = true) {
  return useQuery({
    queryKey: ['anonymization-runs', 'redis-queue'],
    queryFn: () => api.get<any>('/api/anonymization-runs/redis-queue'),
    enabled,
    refetchInterval: enabled ? 3000 : false,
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

// =======================================
// Datasets (External CSV/Excel Upload)
// =======================================

export function useDatasets(page = 1, pageSize = 20) {
  return useQuery<{ total: number; page: number; page_size: number; items: UploadedDataset[] }>({
    queryKey: ['datasets', page, pageSize],
    queryFn: () => api.get(`/api/datasets?page=${page}&page_size=${pageSize}`),
  });
}

export function useDataset(id: number) {
  return useQuery<UploadedDataset>({
    queryKey: ['datasets', id],
    queryFn: () => api.get(`/api/datasets/${id}`),
    enabled: !!id,
  });
}

export function useUploadDataset() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (file: File) => {
      const formData = new FormData();
      formData.append('file', file);
      const res = await fetch('/api/datasets/upload', {
        method: 'POST',
        body: formData,
        credentials: 'include',
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: 'Upload failed' }));
        throw new Error(err.detail || 'Upload failed');
      }
      return res.json() as Promise<DatasetUploadResponse>;
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['datasets'] });
    },
  });
}

export function useSaveDatasetMapping(datasetId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (mappings: DatasetColumnMappingItem[]) =>
      api.post(`/api/datasets/${datasetId}/mapping`, { mappings }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['datasets'] });
      qc.invalidateQueries({ queryKey: ['datasets', datasetId] });
    },
  });
}

export function useStartDatasetAnonymizationRun(datasetId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: AnonymizationRunCreateInput) =>
      api.post<AnonymizationRun>(`/api/datasets/${datasetId}/anonymization-runs`, data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['datasets'] });
      qc.invalidateQueries({ queryKey: ['anonymization-runs'] });
    },
  });
}

export function usePurgeDataset() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (datasetId: number) => api.delete(`/api/datasets/${datasetId}`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['datasets'] });
    },
  });
}

// =======================================
// Synthetic Distribution Demo
// =======================================
export function useSyntheticDemo(datasetId: number) {
  return useMutation({
    mutationFn: (epsilon: number) =>
      api.post<SyntheticDemoResult>(`/api/datasets/${datasetId}/synthetic-demo`, { epsilon }),
  });
}

// =======================================
// Collectors
// =======================================
export function useCollectors(surveyId: number | string) {
  return useQuery<Collector[]>({
    queryKey: ['collectors', surveyId],
    queryFn: () => api.get(`/api/surveys/${surveyId}/collectors`),
    enabled: !!surveyId,
  });
}

export function useCreateCollector(surveyId: number | string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: CollectorCreateInput) =>
      api.post<Collector>(`/api/surveys/${surveyId}/collectors`, data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['collectors', surveyId] }),
  });
}

export function useUpdateCollector(surveyId: number | string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ collectorId, data }: { collectorId: number; data: Partial<CollectorCreateInput & { status: string }> }) =>
      api.patch<Collector>(`/api/collectors/${collectorId}`, data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['collectors', surveyId] }),
  });
}

export function useDeleteCollector(surveyId: number | string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (collectorId: number) =>
      api.delete(`/api/collectors/${collectorId}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['collectors', surveyId] }),
  });
}

// =======================================
// Public Survey (unauthenticated)
// =======================================
export function usePublicSurvey(publicToken: string) {
  return useQuery<PublicSurvey>({
    queryKey: ['public-survey', publicToken],
    queryFn: () => api.get(`/api/public/surveys/${publicToken}`),
    enabled: !!publicToken,
    retry: false,
  });
}

export function useSubmitPublicResponse(publicToken: string) {
  return useMutation({
    mutationFn: (data: PublicResponseSubmissionInput) =>
      api.post(`/api/public/surveys/${publicToken}/responses`, data),
  });
}

// =======================================
// Parquet analytics (DuckDB over published files)
// =======================================
export function useParquetStatus(surveyId?: number) {
  return useQuery<ParquetStatus>({
    queryKey: ['analytics', 'parquet', 'status', surveyId],
    queryFn: () => api.get(`/api/analytics/parquet/status/${surveyId}`),
    enabled: !!surveyId,
  });
}

export function useParquetSummary(surveyId: number) {
  return useQuery<ParquetSummary>({
    queryKey: ['analytics', 'parquet', 'summary', surveyId],
    queryFn: () => api.get(`/api/analytics/parquet/summary/${surveyId}`),
    enabled: !!surveyId,
    retry: false, // 404 = not exported yet → surfaced as an empty state
  });
}

export function useParquetAnswerDistribution(surveyId: number, questionId: number) {
  return useQuery<ParquetDistribution>({
    queryKey: ['analytics', 'parquet', 'answer-distribution', surveyId, questionId],
    queryFn: () =>
      api.get(`/api/analytics/parquet/answer-distribution/${surveyId}/${questionId}`),
    enabled: !!surveyId && !!questionId,
    retry: false,
  });
}

export function useParquetNumericSummary(surveyId: number, questionId: number) {
  return useQuery<ParquetNumericSummary>({
    queryKey: ['analytics', 'parquet', 'numeric-summary', surveyId, questionId],
    queryFn: () =>
      api.get(`/api/analytics/parquet/numeric-summary/${surveyId}/${questionId}`),
    enabled: !!surveyId && !!questionId,
    retry: false,
  });
}

export function useParquetTrend(surveyId: number, days = 90) {
  return useQuery<ParquetTrend>({
    queryKey: ['analytics', 'parquet', 'trend', surveyId, days],
    queryFn: () => api.get(`/api/analytics/parquet/trend/${surveyId}?days=${days}`),
    enabled: !!surveyId,
    retry: false,
  });
}

export function useParquetMissingAnalysis(surveyId: number) {
  return useQuery<ParquetMissingAnalysis>({
    queryKey: ['analytics', 'parquet', 'missing', surveyId],
    queryFn: () => api.get(`/api/analytics/parquet/missing/${surveyId}`),
    enabled: !!surveyId,
    retry: false,
  });
}

export function useParquetExport() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.post<ParquetExportSummary>('/api/analytics/parquet/export'),
    onSuccess: () => {
      // Tiger-file data changed → refresh every downstream query
      qc.invalidateQueries({ queryKey: ['analytics', 'parquet'] });
    },
  });
}

export function useParquetCompletion(surveyId: number) {
  return useQuery<ParquetCompletion>({
    queryKey: ['analytics', 'parquet', 'completion', surveyId],
    queryFn: () => api.get(`/api/analytics/parquet/completion/${surveyId}`),
    enabled: !!surveyId,
    retry: false,
  });
}

export function useParquetCrossTab(surveyId: number, rowQuestionId: number | null, colQuestionId: number | null) {
  return useQuery<ParquetCrossTab>({
    queryKey: ['analytics', 'parquet', 'cross-tab', surveyId, rowQuestionId, colQuestionId],
    queryFn: () =>
      api.get(
        `/api/analytics/parquet/cross-tab/${surveyId}?row_question_id=${rowQuestionId}&col_question_id=${colQuestionId}`,
      ),
    enabled: !!surveyId && !!rowQuestionId && !!colQuestionId && rowQuestionId !== colQuestionId,
    retry: false,
  });
}
