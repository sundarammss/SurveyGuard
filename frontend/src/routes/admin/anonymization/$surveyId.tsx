/**
 * /admin/anonymization/$surveyId
 *
 * Admin-only page (guarded by the parent admin.tsx layout).
 * 
 * Features:
 *  1. Automatic state restoration on tab switch (loads latest run for survey).
 *  2. Start-run form (k_threshold + optional l_diversity_threshold).
 *  3. Progress view — polled every 2 s while in-flight.
 *  4. Results table — shown once run completes.
 *  5. Run History list — allows selecting & viewing report of any past run.
 *  6. Toast notification fired exactly once per terminal status transition.
 */
import { createFileRoute } from '@tanstack/react-router'
import { useEffect, useMemo, useRef, useState } from 'react'
import { useForm } from '@tanstack/react-form'
import { motion, AnimatePresence } from 'motion/react'
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Loader2,
  Lock,
  ShieldCheck,
  XCircle,
  ChevronLeft,
  ChevronRight,
  AlertOctagon,
  Download,
} from 'lucide-react'
import { Header } from '@/components/layout/Header'
import { PageContainer } from '@/components/layout/PageContainer'
import { Card } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { Table } from '@/components/ui/Table'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { useToast } from '@/components/ui/Toast'
import type { AnonymizationRun } from '@/lib/schemas'
import {
  ResponsiveContainer, BarChart, Bar, Cell, CartesianGrid,
  XAxis, YAxis, Tooltip, ReferenceLine,
} from 'recharts'
import {
  useSurvey,
  useSurveyResponses,
  useStartAnonymizationRun,
  useAnonymizationRun,
  useAnonymizationResults,
  useLatestAnonymizationRun,
  useSurveyAnonymizationRuns,
} from '@/lib/queries'

// ─── Route ────────────────────────────────────────────────────────────────────

export const Route = createFileRoute('/admin/anonymization/$surveyId')({
  component: AnonymizationPage,
})

// ─── Status badge ─────────────────────────────────────────────────────────────

type RunStatus = AnonymizationRun['status']

function StatusBadge({ status }: { status: RunStatus }) {
  const cfg: Record<RunStatus, { label: string; className: string; icon: typeof Clock }> = {
    queued: {
      label: 'Queued',
      className: 'bg-bg-tertiary text-text-secondary border border-border',
      icon: Clock,
    },
    running: {
      label: 'Running',
      className: 'bg-info-muted text-info border border-info/30',
      icon: Loader2,
    },
    completed: {
      label: 'Completed',
      className: 'bg-accent-muted text-accent border border-accent/30',
      icon: CheckCircle2,
    },
    failed: {
      label: 'Failed',
      className: 'bg-danger-muted text-danger border border-danger/30',
      icon: XCircle,
    },
  }
  const { label, className, icon: Icon } = cfg[status]
  const isRunning = status === 'running'

  return (
    <motion.span
      animate={isRunning ? { opacity: [1, 0.6, 1] } : {}}
      transition={isRunning ? { duration: 1.4, repeat: Infinity } : {}}
      className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium ${className}`}
    >
      <Icon className={`w-3.5 h-3.5 ${isRunning ? 'animate-spin' : ''}`} />
      {label}
    </motion.span>
  )
}

// ─── Progress bar ─────────────────────────────────────────────────────────────

function ProgressBar({ pct }: { pct: number }) {
  const clamped = Math.min(100, Math.max(0, pct))
  return (
    <div className="w-full h-2 rounded-full bg-bg-tertiary overflow-hidden">
      <motion.div
        className="h-full rounded-full bg-accent"
        initial={{ width: 0 }}
        animate={{ width: `${clamped}%` }}
        transition={{ duration: 0.4, ease: 'easeOut' }}
      />
    </div>
  )
}

// ─── Start-run form ────────────────────────────────────────────────────────────

interface StartRunFormProps {
  surveyId: number
  isDisabled: boolean
  onRunStarted: (run: AnonymizationRun) => void
}

function fieldError(errors: unknown[]): string {
  return errors
    .map((e) => (typeof e === 'string' ? e : (e as { message?: string })?.message ?? ''))
    .filter(Boolean)
    .join(', ')
}

function StartRunForm({ surveyId, isDisabled, onRunStarted }: StartRunFormProps) {
  const { mutate: startRun, isPending } = useStartAnonymizationRun(surveyId)

  const form = useForm({
    defaultValues: {
      k_threshold: 5,
      l_diversity_threshold: '' as number | '',
    },
    validators: {
      onChange: ({ value }) => {
        if (!value.k_threshold || value.k_threshold < 2) {
          return { k_threshold: 'k must be at least 2' }
        }
        if (
          value.l_diversity_threshold !== '' &&
          value.l_diversity_threshold != null &&
          value.l_diversity_threshold < 2
        ) {
          return { l_diversity_threshold: 'l must be at least 2' }
        }
        return undefined
      },
    },
    onSubmit: async ({ value }) => {
      const payload = {
        k_threshold: Number(value.k_threshold),
        l_diversity_threshold:
          value.l_diversity_threshold !== '' && value.l_diversity_threshold != null
            ? Number(value.l_diversity_threshold)
            : null,
      }
      startRun(payload, {
        onSuccess: (run) => onRunStarted(run),
      })
    },
  })

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault()
        e.stopPropagation()
        form.handleSubmit()
      }}
      className="space-y-5"
    >
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-5">
        <form.Field
          name="k_threshold"
          children={(field) => (
            <Input
              id="k_threshold"
              label="k-Threshold (required)"
              type="number"
              min={2}
              placeholder="5"
              value={field.state.value}
              onBlur={field.handleBlur}
              onChange={(e) => field.handleChange(Number(e.target.value))}
              error={fieldError(field.state.meta.errors)}
            />
          )}
        />

        <form.Field
          name="l_diversity_threshold"
          children={(field) => (
            <Input
              id="l_diversity_threshold"
              label="l-Diversity Threshold (optional)"
              type="number"
              min={2}
              placeholder="Leave blank to skip"
              value={field.state.value}
              onBlur={field.handleBlur}
              onChange={(e) =>
                field.handleChange(e.target.value === '' ? '' : Number(e.target.value))
              }
              error={fieldError(field.state.meta.errors)}
            />
          )}
        />
      </div>

      <div className="text-xs text-text-muted space-y-1">
        <p>
          <strong className="text-text-secondary">k-anonymity:</strong> every record in the
          release must share its quasi-identifiers with at least <em>k − 1</em> others.
        </p>
        <p>
          <strong className="text-text-secondary">l-diversity:</strong> additionally enforces
          diversity in sensitive attribute values within each equivalence class (optional).
        </p>
      </div>

      <form.Subscribe
        selector={(state) => [state.canSubmit, state.isSubmitting]}
        children={([canSubmit, isSubmitting]) => (
          <Button
            type="submit"
            loading={isSubmitting || isPending}
            disabled={!canSubmit || isDisabled}
            className="w-full sm:w-auto"
          >
            <ShieldCheck className="w-4 h-4" />
            Start Anonymization Run
          </Button>
        )}
      />

      {isDisabled && (
        <p className="text-xs text-warning">
          A run is already queued or in progress for this survey. Wait for it to finish before
          starting another.
        </p>
      )}
    </form>
  )
}

// ─── Progress panel ────────────────────────────────────────────────────────────

interface ProgressPanelProps {
  run: AnonymizationRun
}

function ProgressPanel({ run }: ProgressPanelProps) {
  const processed = run.processed_records ?? 0
  const total = run.total_records ?? 0
  const pct = run.progress_pct ?? 0

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <p className="text-sm text-text-secondary">
            Run <span className="font-mono text-text-primary">#{run.id}</span>
          </p>
          <p className="text-xs text-text-muted mt-0.5">
            Survey {run.survey_id} · k = {run.k_threshold}
            {run.l_diversity_threshold ? ` · l = ${run.l_diversity_threshold}` : ''}
          </p>
        </div>
        <StatusBadge status={run.status} />
      </div>

      <ProgressBar pct={pct} />

      <div className="flex items-center justify-between text-xs text-text-secondary">
        <span>
          {processed.toLocaleString()} / {total > 0 ? total.toLocaleString() : '—'} records
        </span>
        <span className="font-mono">{pct.toFixed(1)}%</span>
      </div>

      {run.status === 'failed' && run.error_message && (
        <div className="flex items-start gap-3 rounded-xl bg-danger-muted border border-danger/30 p-4">
          <AlertTriangle className="w-4 h-4 text-danger flex-shrink-0 mt-0.5" />
          <div>
            <p className="text-sm font-medium text-danger">Run failed</p>
            <p className="text-xs text-danger/80 mt-1">{run.error_message}</p>
          </div>
        </div>
      )}
    </div>
  )
}

// ─── Results table ─────────────────────────────────────────────────────────────

interface ResultsTableProps {
  runId: number
}

function ResultsTable({ runId }: ResultsTableProps) {
  const [page, setPage] = useState(1)
  const { data, isLoading, isError } = useAnonymizationResults(runId, page)

  if (isLoading) {
    return (
      <div className="flex justify-center py-12">
        <LoadingSpinner />
      </div>
    )
  }

  if (isError || !data) {
    return (
      <div className="flex items-center gap-2 text-sm text-danger py-6">
        <AlertOctagon className="w-4 h-4" />
        Failed to load results.
      </div>
    )
  }

  const totalPages = Math.ceil(data.total / data.page_size)

  return (
    <div className="space-y-4">
      {/* Summary strip */}
      <div className="flex items-center justify-between text-sm">
        <span className="text-text-secondary">
          <span className="font-semibold text-text-primary">{data.total.toLocaleString()}</span>{' '}
          anonymized records
          {data.redaction_failed_count > 0 && (
            <span className="ml-3 inline-flex items-center gap-1 text-warning">
              <AlertTriangle className="w-3.5 h-3.5" />
              {data.redaction_failed_count} flagged (Presidio redaction may have failed)
            </span>
          )}
        </span>
        <span className="text-text-muted text-xs">
          Page {page} / {totalPages}
        </span>
      </div>

      {/* Table */}
      <Card className="p-0 overflow-hidden">
        <Table
          keyExtractor={(item: { id: number | string }) => item.id}
          columns={[
            { key: 'resp_id', header: 'Orig. Response ID' },
            { key: 'key', header: 'Equiv. Class Key' },
            { key: 'gps', header: 'Generalized GPS' },
            { key: 'duration', header: 'Duration Bucket' },
            { key: 'redaction', header: 'PII Redaction' },
          ]}
          data={data.items.map((item) => {
            const payload = item.anonymized_payload as Record<string, unknown>
            const redactFailed = payload?.any_redaction_failed === true
            return {
              id: item.id,
              resp_id: (
                <span className="font-mono text-xs">#{item.original_response_id}</span>
              ),
              key: (
                <span
                  className="font-mono text-xs text-text-muted truncate block max-w-[120px]"
                  title={item.equivalence_class_key}
                >
                  {item.equivalence_class_key === 'SUPPRESSED' ? (
                    <span className="text-warning">SUPPRESSED</span>
                  ) : (
                    item.equivalence_class_key.slice(0, 12) + '…'
                  )}
                </span>
              ),
              gps: (
                <span className="font-mono text-xs">
                  {payload?.gps_lat_gen != null && payload?.gps_lng_gen != null
                    ? `${payload.gps_lat_gen}, ${payload.gps_lng_gen}`
                    : <span className="text-text-muted">—</span>}
                </span>
              ),
              duration: (
                <span className="text-xs text-text-secondary">
                  {typeof payload?.duration_bucket === 'string' ? payload.duration_bucket : '—'}
                </span>
              ),
              redaction: redactFailed ? (
                <span className="inline-flex items-center gap-1 text-xs text-warning">
                  <AlertTriangle className="w-3 h-3" />
                  May contain PII
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 text-xs text-accent">
                  <CheckCircle2 className="w-3 h-3" />
                  Clean
                </span>
              ),
            }
          })}
        />
      </Card>

      {/* Pagination */}
      {totalPages > 1 && (
        <div className="flex items-center justify-end gap-2">
          <Button
            variant="ghost"
            size="sm"
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            disabled={page === 1}
          >
            <ChevronLeft className="w-4 h-4" />
            Previous
          </Button>
          <span className="text-xs text-text-muted px-2">
            {page} / {totalPages}
          </span>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            disabled={page >= totalPages}
          >
            Next
            <ChevronRight className="w-4 h-4" />
          </Button>
        </div>
      )}
    </div>
  )
}

// ─── k-Anonymity metrics ─────────────────────────────────────────────────────

const CHIP_COLORS = {
  accent: 'text-[var(--color-accent)] bg-[var(--color-accent-muted)] border-[var(--color-accent)]/30',
  warning: 'text-[var(--color-warning)] bg-[var(--color-warning-muted)] border-[var(--color-warning)]/30',
  danger: 'text-[var(--color-danger)] bg-[var(--color-danger-muted)] border-[var(--color-danger)]/30',
  info: 'text-[var(--color-info)] bg-[var(--color-info-muted)] border-[var(--color-info)]/30',
} as const

function KStatChip({
  label, value, color = 'accent',
}: { label: string; value: string | number; color?: keyof typeof CHIP_COLORS }) {
  return (
    <div className={`px-4 py-3 rounded-xl border text-center ${CHIP_COLORS[color]}`}>
      <p className="text-2xl font-bold">{value}</p>
      <p className="text-xs mt-0.5 opacity-80">{label}</p>
    </div>
  )
}

function KAnonymityMetricsCard({ run }: { run: AnonymizationRun }) {
  const { data: results, isLoading } = useAnonymizationResults(run.id, 1)

  // Group-size distribution from equivalence_class_key occurrences (first
  // page of results — same semantics as before).
  const { groupSizeDist, belowK, totalRecords, redactionFailed } = useMemo(() => {
    if (!results) {
      return { groupSizeDist: [], belowK: 0, totalRecords: 0, redactionFailed: 0 }
    }
    const k = run.k_threshold
    const groupMap = new Map<string, number>()
    results.items.forEach((item) => {
      groupMap.set(item.equivalence_class_key, (groupMap.get(item.equivalence_class_key) ?? 0) + 1)
    })
    const sizes = Array.from(groupMap.values())
    const buckets = new Map<number, number>()
    sizes.forEach((s) => buckets.set(s, (buckets.get(s) ?? 0) + 1))
    const dist = Array.from(buckets.entries())
      .sort((a, b) => a[0] - b[0])
      .map(([size, count]) => ({ size: `${size}`, count, belowK: size < k }))

    const belowKCount = sizes.filter((s) => s < k).length
    return {
      groupSizeDist: dist,
      belowK: belowKCount,
      totalRecords: results.total,
      redactionFailed: results.redaction_failed_count,
    }
  }, [results, run.k_threshold])

  return (
    <Card title="k-Anonymity Metrics" className="p-6">
      {isLoading || !results ? (
        <div className="h-[220px] rounded-xl bg-[var(--color-bg-tertiary)] animate-pulse" />
      ) : (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-5">
            <KStatChip label="k Threshold" value={run.k_threshold} color="accent" />
            <KStatChip label="Total Records" value={totalRecords} color="info" />
            <KStatChip
              label="Groups Below k"
              value={belowK}
              color={belowK === 0 ? 'accent' : 'danger'}
            />
            <KStatChip
              label="Redaction Failures"
              value={redactionFailed}
              color={redactionFailed === 0 ? 'accent' : 'warning'}
            />
          </div>

          {belowK > 0 && (
            <div className="flex items-start gap-2 mb-4 p-3 rounded-xl bg-[var(--color-danger-muted)] border border-[var(--color-danger)]/30">
              <AlertTriangle className="w-4 h-4 text-[var(--color-danger)] flex-shrink-0 mt-0.5" />
              <p className="text-xs text-[var(--color-danger)]">
                <strong>{belowK} equivalence class{belowK > 1 ? 'es' : ''}</strong> have fewer than k={run.k_threshold} records. These groups may have been suppressed in the output.
              </p>
            </div>
          )}

          {groupSizeDist.length === 0 ? (
            <p className="text-sm text-text-muted border border-dashed border-border rounded-xl p-6 text-center">
              No equivalence-class data in this page of results.
            </p>
          ) : (
            <div style={{ height: 220 }}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={groupSizeDist} margin={{ top: 5, right: 10, left: -10, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" vertical={false} />
                  <XAxis
                    dataKey="size"
                    tick={{ fill: 'var(--color-text-secondary)', fontSize: 11 }}
                    tickLine={false}
                    axisLine={false}
                  />
                  <YAxis tick={{ fill: 'var(--color-text-secondary)', fontSize: 11 }} tickLine={false} axisLine={false} allowDecimals={false} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: 'var(--color-bg-secondary)',
                      border: '1px solid var(--color-border)',
                      borderRadius: '8px',
                      color: 'var(--color-text-primary)',
                      fontSize: '12px',
                    }}
                    cursor={{ fill: 'var(--color-bg-hover)' }}
                    formatter={(v: unknown, _name: unknown, entry: { payload?: { belowK?: boolean } }) => {
                      const num = typeof v === 'number' ? v : 0
                      return [
                        `${num} group${num !== 1 ? 's' : ''}${entry?.payload?.belowK ? ' — below k' : ''}`,
                        'Equivalence classes',
                      ]
                    }}
                  />
                  <ReferenceLine x={String(run.k_threshold)} stroke="var(--color-warning)" strokeDasharray="4 2" strokeOpacity={0.7} />
                  <Bar dataKey="count" name="Groups" radius={[4, 4, 0, 0]}>
                    {groupSizeDist.map((entry, i) => (
                      <Cell
                        key={i}
                        fill={entry.belowK ? 'var(--color-danger)' : 'var(--color-accent)'}
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}

          <p className="text-xs text-text-muted mt-2">
            Run #{run.id} · k={run.k_threshold}
            {run.l_diversity_threshold ? ` · l=${run.l_diversity_threshold}` : ''}
            {' · '}x-axis = equivalence-class size; dashed line = k threshold (first 50 records shown).
          </p>
        </>
      )}
    </Card>
  )
}

// ─── Main page component ───────────────────────────────────────────────────────

function AnonymizationPage() {
  const { surveyId } = Route.useParams()
  const id = parseInt(surveyId, 10)

  const [activeRunId, setActiveRunId] = useState<number | null>(null)

  const { data: survey, isLoading: surveyLoading } = useSurvey(id)
  const { data: responses } = useSurveyResponses(id)

  // Automatic state restoration on tab switch:
  // If activeRunId is not manually selected, fall back to the latest run for this survey
  const { data: latestRun } = useLatestAnonymizationRun(id)
  const { data: surveyRuns } = useSurveyAnonymizationRuns(id)

  const effectiveRunId = activeRunId ?? latestRun?.id ?? null

  // Poll run status — stops automatically when terminal
  const { data: run } = useAnonymizationRun(effectiveRunId)

  // k-Anonymity metrics are shown for the viewed run when it completed,
  // otherwise for the most recent completed run of this survey.
  const metricsRun = useMemo(() => {
    if (run?.status === 'completed') return run
    return (
      [...(surveyRuns ?? [])]
        .filter((r) => r.status === 'completed')
        .sort((a, b) => b.id - a.id)[0] ?? null
    )
  }, [run, surveyRuns])

  const { showToast } = useToast()

  // Fire toast exactly once per terminal status transition
  const lastStatusRef = useRef<string | null>(null)

  useEffect(() => {
    if (!run) return
    const prev = lastStatusRef.current
    const curr = run.status

    if (prev === curr) return
    lastStatusRef.current = curr

    if (curr === 'completed' && prev !== null) {
      const processed = run.processed_records?.toLocaleString() ?? '0'
      showToast({
        type: 'success',
        message: `Anonymization run #${run.id} completed — ${processed} records processed.`,
      })
    } else if (curr === 'failed' && prev !== null) {
      showToast({
        type: 'error',
        message: run.error_message ?? `Run #${run.id} failed.`,
      })
    }
  }, [run, showToast])

  const isInFlight =
    run?.status === 'queued' || run?.status === 'running'

  const responseCount = Array.isArray(responses) ? responses.length : 0

  return (
    <>
      <Header kicker="Privacy / k-anonymity" title="Anonymization Pipeline">
        {run && (
          <div className="flex items-center gap-2 text-sm text-text-secondary">
            <span>Run</span>
            <span className="font-mono text-text-primary">#{run.id}</span>
            <StatusBadge status={run.status} />
          </div>
        )}
      </Header>

      <PageContainer>
        <div className="max-w-3xl mx-auto space-y-6">
          {/* Survey context card */}
          <Card className="p-5">
            <div className="flex items-start gap-4">
              <div className="w-10 h-10 rounded-xl bg-accent-muted flex items-center justify-center flex-shrink-0">
                <Lock className="w-5 h-5 text-accent" />
              </div>
              <div className="flex-1 min-w-0">
                {surveyLoading ? (
                  <div className="h-5 w-48 rounded bg-bg-tertiary animate-pulse" />
                ) : (
                  <h2 className="text-base font-semibold text-text-primary truncate">
                    {survey?.title ?? `Survey #${id}`}
                  </h2>
                )}
                <p className="text-sm text-text-secondary mt-0.5">
                  {responseCount > 0
                    ? `${responseCount.toLocaleString()} responses in scope`
                    : 'No responses collected yet'}
                </p>
              </div>
            </div>
          </Card>

          {/* Start-run form */}
          <Card title="New Anonymization Run" className="p-6">
            <StartRunForm
              surveyId={id}
              isDisabled={isInFlight}
              onRunStarted={(newRun) => {
                lastStatusRef.current = newRun.status
                setActiveRunId(newRun.id)
              }}
            />
          </Card>

          {/* Progress & results — animated in once a run exists */}
          <AnimatePresence>
            {run && (
              <motion.div
                key="progress-section"
                initial={{ opacity: 0, y: 16 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: 8 }}
                transition={{ duration: 0.25 }}
                className="space-y-6"
              >
                {/* Progress card */}
                <Card title="Run Progress" className="p-6">
                  <ProgressPanel run={run} />
                </Card>

                {/* Results card — only when completed */}
                {run.status === 'completed' && (
                  <motion.div
                    initial={{ opacity: 0, y: 12 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: 0.15 }}
                  >
                    <Card title="Anonymized Results" className="p-6">
                      <div className="flex items-center justify-between mb-4 pb-3 border-b border-[var(--color-border)]">
                        <span className="text-xs text-[var(--color-text-secondary)]">Export privacy-preserved survey release</span>
                        <div className="flex space-x-2">
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() => window.open(`/api/anonymization-runs/${run.id}/download?format=csv`, '_blank')}
                          >
                            <Download className="w-4 h-4 mr-1.5" />
                            Download CSV
                          </Button>
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() => window.open(`/api/anonymization-runs/${run.id}/download?format=json`, '_blank')}
                          >
                            <Download className="w-4 h-4 mr-1.5" />
                            Download JSON
                          </Button>
                        </div>
                      </div>
                      <ResultsTable runId={run.id} />
                    </Card>
                  </motion.div>
                )}
              </motion.div>
            )}
          </AnimatePresence>

          {/* k-Anonymity metrics — for the run being viewed (or the latest completed run) */}
          {metricsRun && <KAnonymityMetricsCard run={metricsRun} />}

          {/* Run History Section */}
          {surveyRuns && surveyRuns.length > 0 && (
            <Card title="Run History for this Survey" className="p-6">
              <div className="space-y-2">
                {surveyRuns.map((r) => {
                  const isSelected = r.id === effectiveRunId
                  return (
                    <div
                      key={r.id}
                      onClick={() => setActiveRunId(r.id)}
                      className={`p-3 rounded-lg border cursor-pointer transition-all flex items-center justify-between ${
                        isSelected
                          ? 'bg-[var(--color-bg-hover)] border-[var(--color-accent)]'
                          : 'bg-[var(--color-bg-tertiary)] border-[var(--color-border)] hover:border-[var(--color-border-light)]'
                      }`}
                    >
                      <div className="flex items-center space-x-3">
                        <span className="font-mono text-xs font-bold text-text-primary">
                          #{r.id}
                        </span>
                        <StatusBadge status={r.status} />
                        <span className="text-xs text-text-secondary">
                          k={r.k_threshold} {r.l_diversity_threshold ? `· l=${r.l_diversity_threshold}` : ''}
                        </span>
                      </div>

                      <div className="flex items-center space-x-3 text-xs text-text-secondary">
                        <span>
                          {r.processed_records} / {r.total_records || 0} records ({r.progress_pct}%)
                        </span>
                        {isSelected && (
                          <span className="text-accent font-semibold text-xs">Viewing Report</span>
                        )}
                      </div>
                    </div>
                  )
                })}
              </div>
            </Card>
          )}

          {/* Info callout when no run is active */}
          {!run && (
            <div className="rounded-xl border border-dashed border-border p-6 text-center text-text-muted">
              <ShieldCheck className="w-8 h-8 mx-auto mb-3 opacity-40" />
              <p className="text-sm">
                Fill in the form above and click{' '}
                <strong className="text-text-secondary">Start Anonymization Run</strong> to begin
                processing.
              </p>
            </div>
          )}
        </div>
      </PageContainer>
    </>
  )
}
