import { useMutation, useQuery } from '@tanstack/react-query'
import { useRef } from 'react'
import { useCurrentUser } from './queries'
import { loadSurveyPack, saveInterview, syncInterviews, type SurveyPack } from './offline'
import type { ResponseSubmissionInput, Survey } from './schemas'
import { api } from './api'
import { records } from './offline-store'

export function useOfflineSurveys() {
  const { data: user } = useCurrentUser()
  return useQuery({
    queryKey: ['field-surveys', user?.id], enabled: !!user, networkMode: 'always', retry: false,
    queryFn: async () => {
      try { return await api.get<Survey[]>('/api/surveys/') }
      catch (error) {
        if (error instanceof TypeError) return records<SurveyPack>(`survey:${user!.id}:`)
        throw error
      }
    },
  })
}
export function useOfflineSurvey(id: number) {
  const { data: user } = useCurrentUser()
  return useQuery({
    queryKey: ['field-survey', user?.id, id], enabled: !!user,
    networkMode: 'always', retry: false, staleTime: Infinity, gcTime: 0,
    queryFn: () => loadSurveyPack(user!.id, id),
  })
}
export function useOfflineSubmit(survey: SurveyPack | undefined, interviewId: string) {
  const { data: user } = useCurrentUser()
  const firstPayload = useRef<ResponseSubmissionInput | null>(null)
  return useMutation({
    networkMode: 'always',
    mutationFn: async (payload: ResponseSubmissionInput) => {
      if (!user || !survey) throw new Error('Survey or account unavailable.')
      firstPayload.current ??= payload
      await saveInterview(user, survey, interviewId, firstPayload.current)
      // Saving locally is the success boundary; the queue reports server sync separately.
      void syncInterviews(user.id).catch(() => {})
    },
  })
}

export interface InterviewDraft {
  id: string
  // XState persists serializable state and context; no authentication tokens.
  snapshot: any
  survey: SurveyPack
  gpsStart: { lat: number; lng: number } | null
  startTime: number
}
