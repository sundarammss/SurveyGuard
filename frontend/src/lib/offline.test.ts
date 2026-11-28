import { beforeEach, describe, expect, it, vi } from 'vitest'
const stored = new Map<string, unknown>()
vi.mock('./offline-store', () => ({
  record: vi.fn(async (key: string) => structuredClone(stored.get(key))),
  saveRecord: vi.fn(async (key: string, value: unknown) => { stored.set(key, structuredClone(value)) }),
  saveIfAbsent: vi.fn(async (key: string, value: unknown) => { if (!stored.has(key)) stored.set(key, structuredClone(value)) }),
  removeRecord: vi.fn(async (key: string) => { stored.delete(key) }),
  records: vi.fn(async (prefix: string) => [...stored.entries()].filter(([key]) => key.startsWith(prefix)).map(([, value]) => structuredClone(value))),
}))
vi.mock('./api', () => ({ api: { get: vi.fn(), post: vi.fn() } }))
import { api } from './api'
import { saveInterview, syncInterviews, pendingInterviews, currentUserWithOffline, type SurveyPack } from './offline'
const user = { id: 3, role: 'enumerator' as const, name: 'Field', email: 'field@example.org' }
const survey = { id: 7, title: 'Survey', definition_fingerprint: 'a'.repeat(64) } as SurveyPack
const payload = { answers: [{ question_id: 1, value: 'Fictional address', answer_duration_seconds: 1 }] }
beforeEach(() => {
  stored.clear(); vi.resetAllMocks()
  vi.stubGlobal('window', { dispatchEvent: vi.fn() })
  vi.mocked(api.get).mockResolvedValue(user)
})
describe('offline interview reliability', () => {
  it('retains the exact first payload when saving an uncertain submission again', async () => {
    await saveInterview(user, survey, 'test-id', payload)
    await saveInterview(user, survey, 'test-id', { answers: [] })
    const [queued] = await pendingInterviews(user.id)
    expect(queued.payload.answers).toEqual(payload.answers)
    expect(queued.payload.collected_by).toBe(user.id)
  })
  it('keeps data after a lost acknowledgement and retries the same submission ID', async () => {
    await saveInterview(user, survey, 'test-id', payload)
    vi.mocked(api.post).mockRejectedValueOnce(new TypeError('Network unavailable')).mockResolvedValueOnce({ id: 10, survey_id: 7, enumerator_id: 3 })
    await syncInterviews(user.id)
    expect(await pendingInterviews(user.id)).toHaveLength(1)
    await syncInterviews(user.id, true)
    expect(await pendingInterviews(user.id)).toHaveLength(0)
    expect(vi.mocked(api.post).mock.calls[0][1]).toEqual(vi.mocked(api.post).mock.calls[1][1])
  })
  it('retains interviews if the server acknowledgement is malformed', async () => {
    await saveInterview(user, survey, 'test-id', payload)
    vi.mocked(api.post).mockResolvedValue({})
    await syncInterviews(user.id)
    expect(await pendingInterviews(user.id)).toHaveLength(1)
  })
  it('does not upload interviews using another account', async () => {
    await saveInterview(user, survey, 'test-id', payload)
    vi.mocked(api.get).mockResolvedValue({ ...user, id: 99 })
    await expect(syncInterviews(user.id)).rejects.toThrow('Sign in as')
    expect(api.post).not.toHaveBeenCalled()
    expect(await pendingInterviews(user.id)).toHaveLength(1)
  })
  it('retains conflicts and stops automatic retries until explicitly retried', async () => {
    await saveInterview(user, survey, 'test-id', payload)
    vi.mocked(api.post).mockRejectedValue(Object.assign(new Error('Survey changed'), { status: 409 }))
    await syncInterviews(user.id)
    await syncInterviews(user.id)
    expect(api.post).toHaveBeenCalledTimes(1)
    expect((await pendingInterviews(user.id))[0].blocked).toBe(true)
  })
  it('uses cached identity only on a network failure, never on rejected authentication', async () => {
    stored.set('offline-user', user)
    vi.mocked(api.get).mockRejectedValueOnce(new TypeError('Offline'))
    expect(await currentUserWithOffline()).toEqual(user)
    vi.mocked(api.get).mockRejectedValueOnce(Object.assign(new Error('Sign in'), { status: 401 }))
    await expect(currentUserWithOffline()).rejects.toThrow('Sign in')
    expect(stored.has('offline-user')).toBe(false)
  })
})
