import { RedactionReview } from './RedactionReview'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'
import { Button } from '@/components/ui/Button'

interface ReleaseStatus {
  eligible_rows: number
  csv_available: boolean
  fingerprint: string
  approved: boolean
  review: { complete: boolean; pending: number; flagged: number }
  can_approve: boolean
}

export function ReleaseActions({ runId }: { runId: number }) {
  const endpoint = `/api/anonymization-runs/${runId}/release`
  const queryKey = ['anonymization-release', runId]
  const queryClient = useQueryClient()
  const { data: release, isPending, isError } = useQuery({
    queryKey,
    queryFn: () => api.get<ReleaseStatus>(endpoint),
  })
  const approve = useMutation({
    mutationFn: (fingerprint: string) => api.post(`${endpoint}/approve`, { fingerprint }),
    onSettled: () => queryClient.invalidateQueries({ queryKey }),
  })

  if (isPending) return <p role="status">Checking export eligibility…</p>
  if (isError || !release) return <p role="alert">Could not check export eligibility.</p>

  return (
    <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--color-border)] pb-3 mb-4">
      <RedactionReview runId={runId} />
      {!release.review.complete && <p role="status">Complete redaction review: {release.review.pending} unreviewed, {release.review.flagged} flagged.</p>}
      <div className="text-sm text-[var(--color-text-secondary)]">
        {!release.eligible_rows && <p role="status">The current rows do not qualify for export. Check the review decisions and privacy thresholds.</p>}
        <p>{release.eligible_rows} eligible rows · {release.approved ? 'Approved' : 'Awaiting approval'}</p>
        {!release.approved && !release.can_approve && <p>Ask another administrator to review this run.</p>}
        {release.eligible_rows > 0 && !release.csv_available && <p>Only JSON preserves the configured privacy thresholds.</p>}
        {approve.isError && <p role="alert">{approve.error.message}</p>}
      </div>
      <div className="flex gap-2">
        {release.approved && release.review.complete ? (
          <>
            {release.csv_available && (
              <Button size="sm" variant="secondary" onClick={() => window.location.assign(`/api/anonymization-runs/${runId}/download?format=csv`)}>
                Download CSV
              </Button>
            )}
            <Button size="sm" variant="secondary" onClick={() => window.location.assign(`/api/anonymization-runs/${runId}/download?format=json`)}>
              Download JSON
            </Button>
          </>
        ) : release.can_approve && (
          <Button size="sm" disabled={approve.isPending || !release.review.complete || !release.eligible_rows} onClick={() => approve.mutate(release.fingerprint)}>
            {approve.isPending ? 'Approving…' : 'Approve export'}
          </Button>
        )}
      </div>
    </div>
  )
}
