import { api } from './api'
import type { User, Survey, ResponseSubmissionInput } from './schemas'
import { record, saveRecord, saveIfAbsent, removeRecord, records } from './offline-store'

export type SurveyPack = Survey & { definition_fingerprint: string }
export type PendingInterview = {
  id: string; userId: number; surveyId: number; title: string; createdAt: string
  payload: ResponseSubmissionInput & { submission_id: string; collected_by: number; definition_fingerprint: string }
  attempts: number; nextAttempt: number; blocked: boolean; error?: string
}
export const pendingKey = (userId: number, id: string) => `pending:${userId}:${id}`
export const draftKey = (userId: number, surveyId: number) => `draft:${userId}:${surveyId}`
export const notifyOffline = () => window.dispatchEvent(new Event('offline-data'))
export const pendingInterviews = (userId: number) => records<PendingInterview>(`pending:${userId}:`)

export async function currentUserWithOffline(): Promise<User> {
  try {
    const user = await api.get<User>('/api/auth/me')
    if (user.role === 'enumerator') await saveRecord('offline-user', user).catch(() => {})
    else await removeRecord('offline-user').catch(() => {})
    return user
  } catch (error) {
    if (error instanceof TypeError) {
      const cached = await record<User>('offline-user')
      if (cached) return cached
    } else {
      await removeRecord('offline-user').catch(() => {})
    }
    throw error
  }
}

export async function loadSurveyPack(userId: number, surveyId: number): Promise<SurveyPack> {
  const key = `survey:${userId}:${surveyId}`
  try {
    const pack = await api.get<SurveyPack>(`/api/surveys/${surveyId}`)
    if (!pack.definition_fingerprint) throw new Error('Server needs updating before offline collection can be used.')
    await saveRecord(key, pack)
    return pack
  } catch (error) {
    if (error instanceof TypeError) {
      const cached = await record<SurveyPack>(key)
      if (cached) return cached
      throw new Error('Open this survey while connected to prepare it for offline collection.')
    }
    throw error
  }
}

export async function saveInterview(user: User, survey: SurveyPack, id: string, payload: ResponseSubmissionInput) {
  const key = pendingKey(user.id, id)
  // Retain the exact original body after an uncertain network outcome.
  await saveIfAbsent(key, {
      id, userId: user.id, surveyId: survey.id, title: survey.title,
      createdAt: new Date().toISOString(), attempts: 0, nextAttempt: 0, blocked: false,
      payload: { ...payload, submission_id: id, collected_by: user.id, definition_fingerprint: survey.definition_fingerprint },
  } satisfies PendingInterview)
  await removeRecord(draftKey(user.id, survey.id))
  notifyOffline()
}

let syncing: Promise<void> | undefined
export function syncInterviews(userId: number, force = false): Promise<void> {
  if (syncing) return syncing
  syncing = sync(userId, force).finally(() => { syncing = undefined; notifyOffline() })
  return syncing
}
async function sync(userId: number, force: boolean) {
  // Never upload offline data under a different session, even after a tab switch.
  const session = await api.get<User>('/api/auth/me')
  if (session.id !== userId || session.role !== 'enumerator') throw new Error('Sign in as the enumerator who collected these interviews.')
  for (const item of await pendingInterviews(userId)) {
    if (!force && (item.blocked || item.nextAttempt > Date.now())) continue
    try {
      const acknowledgement = await api.post<{ id: number; survey_id: number; enumerator_id: number }>(`/api/surveys/${item.surveyId}/responses`, item.payload)
      if (!Number.isInteger(acknowledgement?.id) || acknowledgement.survey_id !== item.surveyId || acknowledgement.enumerator_id !== userId) {
        throw new Error('Server acknowledgement could not be verified; interview retained for retry.')
      }
      await removeRecord(pendingKey(userId, item.id))
    } catch (error) {
      const status = (error as { status?: number }).status
      item.attempts += 1
      item.blocked = !!status && status >= 400 && status < 500 && ![401, 408, 429].includes(status)
      item.nextAttempt = Date.now() + Math.min(300000, 1000 * 2 ** Math.min(item.attempts, 8))
      item.error = error instanceof Error ? error.message : 'Upload failed; interview retained.'
      await saveRecord(pendingKey(userId, item.id), item)
      if (status === 401 || error instanceof TypeError) break
    }
  }
}
