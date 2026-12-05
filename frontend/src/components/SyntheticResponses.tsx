import { useState } from 'react'
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'

const PHASES = {
  queued: 'Queued',
  selecting_personas: 'Selecting personas',
  generating_responses: 'Generating responses',
  completed: 'Completed',
  shortfall: 'Completed with a shortfall',
  failed: 'Failed',
}

interface Run {
  id: number
  phase: keyof typeof PHASES
  audience: string
  requested_count: number
  completed_count: number
  failed_count: number
  percentage: number
  reason: string | null
  retrieval_mode: string
  retrieval_detail: string
}

interface RunList {
  max_responses: number
  retrieval_mode: string
  retrieval_detail: string
  runs: Run[]
  next_before_id: number | null
}

interface Preview {
  responses: {
    persona_id: string
    answers: { question_id: number; question_text: string; value: string }[]
  }[]
}

interface Props {
  surveyId: number
  initialAudience: string
  runId: number
  onOpen: (runId: number) => void
}

const fieldClass = 'w-full rounded-lg border border-border bg-bg-primary px-3 py-2 text-sm'
const PAGE_SIZE = 10

export function SyntheticResponses({ surveyId, initialAudience, runId, onOpen }: Props) {
  const queryClient = useQueryClient()
  const endpoint = `/api/surveys/${surveyId}/synthetic-runs`
  const [audience, setAudience] = useState(initialAudience.slice(0, 500))
  const [count, setCount] = useState('1')
  const runList = useInfiniteQuery({
    queryKey: [endpoint, 'history'],
    initialPageParam: 0,
    queryFn: ({ pageParam }) => api.get<RunList>(pageParam ? `${endpoint}?before_id=${pageParam}` : endpoint),
    getNextPageParam: (page) => page.next_before_id ?? undefined,
  })
  const config = runList.data?.pages[0]
  const runs = runList.data?.pages.flatMap((page) => page.runs) ?? []
  const selected = runId || runs[0]?.id
  const start = useMutation({
    mutationFn: () => api.post<Run>(endpoint, { audience: audience.trim(), requested_count: Number(count) }),
    onSuccess: (run) => {
      queryClient.setQueryData([endpoint, run.id], run)
      void queryClient.invalidateQueries({ queryKey: [endpoint, 'history'] })
      onOpen(run.id)
    },
  })
  const audienceLength = Array.from(audience.trim()).length
  const valid = audienceLength >= 3 && audienceLength <= 500 && Number.isInteger(Number(count))
    && Number(count) >= 1 && !!config && Number(count) <= config.max_responses

  return (
    <div className="space-y-5">
      <Card className="space-y-4 p-5">
        <h2 className="text-lg font-semibold">Generate synthetic responses</h2>
        {runList.isPending && <p role="status">Loading generation settings…</p>}
        {runList.isError && <p role="alert">{runList.error.message}</p>}
        {config && (
          <form className="space-y-4" onSubmit={(event) => { event.preventDefault(); if (valid) start.mutate() }}>
            <label className="block space-y-1 text-sm">
              <span className="font-medium">Target audience</span>
              <textarea className={fieldClass} rows={3} minLength={3} maxLength={500} required
                value={audience} onChange={(event) => setAudience(event.target.value)} />
            </label>
            <label className="block max-w-60 space-y-1 text-sm">
              <span className="font-medium">Completed responses requested</span>
              <input className={fieldClass} type="number" required min={1} step={1} max={config.max_responses}
                value={count} onChange={(event) => setCount(event.target.value)} />
              <span className="text-text-muted">Maximum {config.max_responses} per run</span>
            </label>
            <p className="text-sm text-text-muted">Retrieval mode: {config.retrieval_mode}. {config.retrieval_detail}</p>
            <Button type="submit" loading={start.isPending} disabled={!valid}>Generate synthetic responses</Button>
            {start.isError && <p role="alert">{start.error.message}</p>}
          </form>
        )}
      </Card>

      {!!selected && (
        <Card className="space-y-4 p-5">
          <div className="flex flex-wrap items-end gap-3">
            <label className="min-w-48 space-y-1 text-sm">
              <span className="font-medium">Synthetic runs</span>
              <select className={fieldClass} value={selected} onChange={(event) => onOpen(Number(event.target.value))}>
                {!runs.some((run) => run.id === selected) && <option value={selected}>Run #{selected}</option>}
                {runs.map((run) => <option key={run.id} value={run.id}>#{run.id} · {run.audience.slice(0, 60)}</option>)}
              </select>
            </label>
            {runList.hasNextPage && (
              <Button variant="secondary" size="sm" loading={runList.isFetchingNextPage}
                onClick={() => void runList.fetchNextPage()}>Load older runs</Button>
            )}
          </div>
          <RunProgress key={selected} endpoint={endpoint} runId={selected} />
        </Card>
      )}
    </div>
  )
}

function RunProgress({ endpoint, runId }: { endpoint: string; runId: number }) {
  const path = `${endpoint}/${runId}`
  const { data: run, error } = useQuery({
    queryKey: [endpoint, runId],
    queryFn: () => api.get<Run>(path),
    refetchInterval: ({ state }) => {
      const phase = state.data?.phase
      return phase === 'queued' || phase === 'selecting_personas' || phase === 'generating_responses' ? 2000 : false
    },
  })
  if (!run) return error ? <p role="alert">{error.message}</p> : <p role="status">Loading run…</p>

  return (
    <>
      <h3 className="font-semibold">Synthetic run #{run.id}</h3>
      <div className="space-y-1 text-sm" role="status">
        <p className="font-medium">{PHASES[run.phase]} — {run.completed_count} of {run.requested_count} generated.</p>
        <progress aria-label="Synthetic response generation" className="h-2 w-full accent-accent"
          value={run.percentage} max={100} />
        <p>{run.percentage}% — {run.completed_count} of {run.requested_count} responses generated</p>
        {run.failed_count > 0 && <p>Failed respondents: {run.failed_count}</p>}
        {run.reason && <p>{run.reason}</p>}
      </div>
      {error && <p role="alert">Could not refresh run status. {error.message}</p>}
      {run.completed_count > 0 && <RunPreview path={path} completed={run.completed_count} />}
    </>
  )
}

function RunPreview({ path, completed }: { path: string; completed: number }) {
  const [offset, setOffset] = useState(0)
  const preview = useQuery({
    queryKey: [path, 'responses', offset, completed],
    queryFn: () => api.get<Preview>(`${path}/responses?offset=${offset}&limit=${PAGE_SIZE}`),
  })

  return (
    <section className="space-y-3 border-t border-border pt-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h4 className="font-semibold">Synthetic response preview</h4>
        <a className="text-sm font-medium text-accent underline"
          href={`${import.meta.env.VITE_API_URL || ''}${path}/export`}>Export synthetic CSV</a>
      </div>
      {preview.isPending && <p role="status">Loading preview…</p>}
      {preview.isError && <p role="alert">{preview.error.message}</p>}
      {preview.data?.responses.map((response, index) => (
        <details key={response.persona_id} className="rounded-lg border border-border p-3 text-sm">
          <summary className="cursor-pointer">Synthetic response {offset + index + 1}</summary>
          <dl className="mt-3 space-y-2">
            {response.answers.map((answer) => (
              <div key={answer.question_id}>
                <dt className="font-medium">{answer.question_text}</dt>
                <dd className="whitespace-pre-wrap break-words text-text-secondary">{answer.value}</dd>
              </div>
            ))}
          </dl>
        </details>
      ))}
      {completed > PAGE_SIZE && (
        <div className="flex items-center gap-2">
          <Button size="sm" variant="secondary" disabled={offset === 0}
            onClick={() => setOffset(offset - PAGE_SIZE)}>Previous responses</Button>
          <Button size="sm" variant="secondary" disabled={offset + PAGE_SIZE >= completed}
            onClick={() => setOffset(offset + PAGE_SIZE)}>Next responses</Button>
        </div>
      )}
    </section>
  )
}
