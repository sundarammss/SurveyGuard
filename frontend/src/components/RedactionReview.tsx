import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'
import { Button } from '@/components/ui/Button'

type ReviewRow = { id: number; original: unknown; processed: unknown; hash: string; fields: string[]; status: string }
type ReviewPage = { items: ReviewRow[]; total: number; pending: number; flagged: number; complete: boolean }
export function RedactionReview({ runId }: { runId: number }) {
  const [open, setOpen] = useState(false)
  return <div className="w-full mb-3">
    <Button variant="secondary" size="sm" onClick={() => setOpen(!open)}>{open ? 'Close review' : 'Review original and redacted data'}</Button>
    {open && <ReviewContent runId={runId} />}
  </div>
}
function ReviewContent({ runId }: { runId: number }) {
  const [page, setPage] = useState(1)
  const query = useQuery({ queryKey: ['redaction-review', runId, page], gcTime: 0,
    queryFn: () => api.get<ReviewPage>(`/api/anonymization-runs/${runId}/review?page=${page}`) })
  return <section className="space-y-3 mt-4" aria-label="Redaction review">
    <p className="text-sm">Original data is sensitive. Check each row for missed identifiers. Review the row again after masking. Exclude the row if the unsafe field is unavailable for masking.</p>
    {query.isError && <p role="alert">{query.error.message}</p>}
    {query.isPending && <p>Loading review…</p>}
    {query.data && <>
      <p>{query.data.pending} unreviewed · {query.data.flagged} flagged · {query.data.total} rows</p>
      {query.data.items.map(row => <RowReview key={`${row.id}:${row.hash}:${row.status}`} runId={runId} row={row} />)}
      <div className="flex gap-3"><Button disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</Button>
        <span>Page {page}</span><Button disabled={page * 20 >= query.data.total} onClick={() => setPage(page + 1)}>Next</Button></div>
    </>}
  </section>
}
function RowReview({ runId, row }: { runId: number; row: ReviewRow }) {
  const qc = useQueryClient()
  const [reason, setReason] = useState('')
  const [field, setField] = useState(row.fields[0] || '')
  const mutation = useMutation({
    mutationFn: (action: string) => api.post(`/api/anonymization-runs/${runId}/review/${row.id}`, { action, expected_hash: row.hash, reason, field }),
    onSuccess: async () => { await Promise.all([
      qc.invalidateQueries({ queryKey: ['redaction-review', runId] }),
      qc.invalidateQueries({ queryKey: ['anonymization-release', runId] }),
      qc.invalidateQueries({ queryKey: ['anonymization-results', runId] }),
    ]) },
  })
  return <article className="border border-border rounded p-3 space-y-3">
    <h4 className="font-medium">Row {row.id} · {row.status}</h4>
    <div className="grid md:grid-cols-2 gap-3 text-xs">
      <div><strong>Original</strong><pre className="whitespace-pre-wrap break-all max-h-64 overflow-auto">{row.original === null ? 'Original data no longer available' : JSON.stringify(row.original, null, 2)}</pre></div>
      <div><strong>Processed</strong><pre className="whitespace-pre-wrap break-all max-h-64 overflow-auto">{JSON.stringify(row.processed, null, 2)}</pre></div>
    </div>
    <label className="block text-sm">Review note (do not copy personal information)<input className="block w-full border rounded p-2" maxLength={1000} value={reason} onChange={e => setReason(e.target.value)} /></label>
    <div className="flex flex-wrap gap-2">
      <select aria-label="Field to mask" value={field} onChange={e => setField(e.target.value)}>{row.fields.map(name => <option key={name}>{name}</option>)}</select>
      {(['mask', 'flag', 'review', 'exclude'] as const).map(action => <Button key={action} size="sm" variant="secondary" disabled={mutation.isPending || !reason.trim() || (action === 'mask' && !field)} onClick={() => mutation.mutate(action)}>
        {{ mask: 'Mask entire field', flag: 'Flag issue', review: 'Mark reviewed', exclude: 'Exclude row' }[action]}
      </Button>)}
    </div>
    {mutation.isError && <p role="alert">{mutation.error.message}</p>}
  </article>
}
