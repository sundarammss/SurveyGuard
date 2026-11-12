import { createFileRoute } from '@tanstack/react-router'
import { useState, useMemo, useRef } from 'react'
import {
  AreaChart, Area, BarChart, Bar, PieChart, Pie, Cell,
  XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
} from 'recharts'
import {
  format, parseISO, isValid,
} from 'date-fns'
import {
  Database, TrendingUp, RefreshCw, BarChart2,
  Rocket, HelpCircle, Download, Search, ShieldAlert,
  ShieldCheck, Table2, ListChecks, GitCompare, Check,
} from 'lucide-react'
import { motion } from 'motion/react'

import { Header } from '@/components/layout/Header'
import { PageContainer } from '@/components/layout/PageContainer'
import { Card } from '@/components/ui/Card'
import { Tabs } from '@/components/ui/Tabs'
import { ExportPngButton } from '@/components/ui/ExportPngButton'
import {
  useSurveys,
  useSurvey,
  useParquetStatus,
  useParquetSummary,
  useParquetAnswerDistribution,
  useParquetNumericSummary,
  useParquetTrend,
  useParquetMissingAnalysis,
  useParquetExport,
  useParquetCompletion,
  useParquetCrossTab,
} from '@/lib/queries'
import { downloadCsv } from '@/lib/csv'
import type { ParquetExportSummary } from '@/lib/schemas'

export const Route = createFileRoute('/admin/analytics/parquet')({
  component: ParquetAnalyticsPage,
})

// ---------------------------------------------------------------------------
// Shared style helpers
// ---------------------------------------------------------------------------
const TOOLTIP_STYLE = {
  backgroundColor: 'var(--color-bg-secondary)',
  border: '1px solid var(--color-border)',
  borderRadius: '8px',
  color: 'var(--color-text-primary)',
  fontSize: '12px',
}

const AXIS_TICK = { fill: 'var(--color-text-secondary)', fontSize: 11 }

const CROSS_TAB_CHART_MAX_ROWS = 12

function ChartSkeleton({ height = 260 }: { height?: number }) {
  return (
    <div
      className="w-full rounded-xl bg-[var(--color-bg-tertiary)] animate-pulse"
      style={{ height }}
    />
  )
}

function ChartEmpty({ message, icon: Icon = BarChart2 }: { message: string; icon?: React.ElementType }) {
  return (
    <div
      className="flex flex-col items-center justify-center gap-2 border border-dashed border-[var(--color-border)] rounded-xl text-[var(--color-text-muted)] text-center px-6"
      style={{ minHeight: 220 }}
    >
      <Icon className="w-8 h-8 opacity-30" />
      <p className="text-sm">{message}</p>
    </div>
  )
}

function StatChip({
  label, value, color = 'accent',
}: { label: string; value: string | number; color?: 'accent' | 'warning' | 'danger' | 'info' }) {
  const colorMap = {
    accent: 'text-[var(--color-accent)] bg-[var(--color-accent-muted)] border-[var(--color-accent)]/30',
    warning: 'text-[var(--color-warning)] bg-[var(--color-warning-muted)] border-[var(--color-warning)]/30',
    danger: 'text-[var(--color-danger)] bg-[var(--color-danger-muted)] border-[var(--color-danger)]/30',
    info: 'text-[var(--color-info)] bg-[var(--color-info-muted)] border-[var(--color-info)]/30',
  }
  return (
    <div className={`px-4 py-3 rounded-xl border ${colorMap[color]}`}>
      <p className="text-2xl font-bold leading-tight">{value}</p>
      <p className="text-xs mt-1 opacity-80">{label}</p>
    </div>
  )
}

function ChartCard({
  title, icon: Icon, children, actions,
}: {
  title: string
  icon: React.ElementType
  children: React.ReactNode
  actions?: React.ReactNode
}) {
  return (
    <Card className="p-6">
      <div className="flex flex-wrap items-center justify-between gap-3 mb-5">
        <div className="flex items-center gap-2">
          <div className="p-1.5 rounded-lg bg-[var(--color-accent-muted)] shrink-0">
            <Icon className="w-4 h-4 text-[var(--color-accent)]" />
          </div>
          <h3 className="text-base font-semibold text-[var(--color-text-primary)] whitespace-nowrap">{title}</h3>
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </div>
      {children}
    </Card>
  )
}

function DownloadCsvButton({ onDownload, title }: { onDownload: () => void; title: string }) {
  return (
    <button
      onClick={onDownload}
      title={title}
      className="flex items-center gap-1.5 text-xs text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)] bg-[var(--color-bg-tertiary)] border border-[var(--color-border)] px-2.5 py-1.5 rounded-lg transition-colors"
    >
      <Download className="w-3.5 h-3.5" />
      CSV
    </button>
  )
}

const fmtNum = (v: number | null | undefined): number | '—' =>
  v === null || v === undefined || Number.isNaN(v) ? '—' : Number(v.toFixed(2))

const pctOf = (n: number, d: number): number => (d > 0 ? Math.round((n / d) * 100) : 0)

const pctLabel = (n: number, d: number): string => (d > 0 ? `${pctOf(n, d)}%` : '—')

function TypeBadge({ type }: { type: string }) {
  const label =
    type === 'single_select' ? 'Single select'
    : type === 'multi_select' ? 'Multi select'
    : type === 'free_text' ? 'Free text'
    : type
  return (
    <span className="text-[10px] uppercase tracking-wide font-semibold text-[var(--color-text-muted)] bg-[var(--color-bg-tertiary)] border border-[var(--color-border)] rounded px-1.5 py-0.5">
      {label}
    </span>
  )
}

function AnswerRateBar({ rate }: { rate: number }) {
  const color =
    rate >= 80 ? 'bg-[var(--color-accent)]'
    : rate >= 50 ? 'bg-[var(--color-warning)]'
    : 'bg-[var(--color-danger)]'
  return (
    <div className="h-1.5 w-full rounded-full bg-[var(--color-bg-tertiary)] overflow-hidden">
      <div className={`h-full rounded-full ${color}`} style={{ width: `${Math.min(100, Math.max(0, rate))}%` }} />
    </div>
  )
}

/** Prompt shown when no analytical data is published for the selected survey. */
function NotExportedHero({ surveyTitle }: { surveyTitle?: string }) {
  const exportMutation = useParquetExport()
  return (
    <Card className="p-10 flex flex-col items-center text-center gap-4">
      <div className="p-4 rounded-2xl bg-[var(--color-accent-muted)]">
        <Database className="w-10 h-10 text-[var(--color-accent)]" />
      </div>
      <div>
        <h2 className="text-lg font-semibold text-[var(--color-text-primary)]">
          No published analytics for {surveyTitle ? `“${surveyTitle}”` : 'this survey'} yet
        </h2>
        <p className="text-sm text-[var(--color-text-muted)] mt-1.5 max-w-md">
          Submissions are committed to MySQL first and exported to PII-redacted,
          identifier-free Parquet files in the background. Run the export to
          publish this survey&apos;s data now.
        </p>
      </div>
      <button
        onClick={() => exportMutation.mutate()}
        disabled={exportMutation.isPending}
        className="flex items-center gap-2 text-sm font-medium text-white bg-[var(--color-accent)] hover:opacity-90 px-5 py-2.5 rounded-lg transition-opacity disabled:opacity-50"
      >
        {exportMutation.isPending
          ? <RefreshCw className="w-4 h-4 animate-spin" />
          : <Rocket className="w-4 h-4" />}
        {exportMutation.isPending ? 'Exporting…' : 'Run export now'}
      </button>
      {exportMutation.isError && (
        <p className="text-xs text-[var(--color-danger)] max-w-md">
          Export failed:{' '}
          {exportMutation.error instanceof Error ? exportMutation.error.message : 'unknown error'}
        </p>
      )}
    </Card>
  )
}

// ---------------------------------------------------------------------------
// Tab 1: Overview
// ---------------------------------------------------------------------------
function OverviewTab({
  surveyId, onGotoQuality,
}: {
  surveyId: number
  onGotoQuality: () => void
}) {
  const [days, setDays] = useState<30 | 90 | 180>(90)
  const chartRef = useRef<HTMLDivElement>(null)
  const { data: summary, isLoading } = useParquetSummary(surveyId)
  const { data: trendData, isLoading: trendLoading } = useParquetTrend(surveyId, days)
  const { data: completion, isLoading: completionLoading } = useParquetCompletion(surveyId)
  const { data: missing } = useParquetMissingAnalysis(surveyId)

  const chartData = useMemo(
    () =>
      (trendData?.trend ?? []).map((p) => {
        const d = parseISO(p.date)
        return {
          date: isValid(d) ? format(d, 'MMM d') : p.date,
          count: p.count,
        }
      }),
    [trendData],
  )

  const windowTotal = useMemo(() => chartData.reduce((s, d) => s + d.count, 0), [chartData])
  const unanswered = useMemo(
    () => (missing?.questions ?? []).reduce((sum, q) => sum + (q.missing_responses ?? 0), 0),
    [missing],
  )
  const peakDay = useMemo(
    () => chartData.reduce((max, d) => (d.count > max.count ? d : max), { date: '—', count: 0 }),
    [chartData],
  )
  const avgPerDay = chartData.length > 0 ? (windowTotal / chartData.length).toFixed(1) : '0'

  const lowestAnswerRate = useMemo(() => {
    const total = missing?.total_responses ?? 0
    return [...(missing?.questions ?? [])]
      .map((q) => ({ ...q, rate: total > 0 ? (q.answered_responses / total) * 100 : 0 }))
      .sort((a, b) => a.rate - b.rate)
      .slice(0, 5)
  }, [missing])

  if (isLoading) {
    return <div className="space-y-6"><ChartSkeleton height={140} /><ChartSkeleton height={320} /></div>
  }
  if (!summary) return <ChartEmpty message="Not exported yet." />

  const completionDonut = [
    { name: 'Fully completed', value: completion?.fully_completed ?? 0, color: 'var(--color-accent)' },
    { name: 'Partial', value: completion?.partial_completed ?? 0, color: 'var(--color-warning)' },
    { name: 'No answers', value: completion?.untouched ?? 0, color: 'var(--color-danger)' },
  ]
  const donutTotal = completionDonut.reduce((s, d) => s + d.value, 0)

  return (
    <div className="space-y-6">
      {/* KPI strip */}
      <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-3">
        <StatChip label="Submissions" value={summary.responses} color="accent" />
        <StatChip
          label="Full completion"
          value={completionLoading ? '…' : `${completion?.full_completion_rate ?? 0}%`}
          color={(completion?.full_completion_rate ?? 0) >= 70 ? 'accent' : 'warning'}
        />
        <StatChip
          label="Avg answer rate"
          value={completionLoading ? '…' : `${completion?.avg_answer_rate ?? 0}%`}
          color="info"
        />
        <StatChip label="Answers (rows)" value={summary.answers} color="info" />
        <StatChip
          label="Unanswered"
          value={missing ? unanswered : '…'}
          color={unanswered === 0 ? 'accent' : 'warning'}
        />
        <StatChip
          label="Last submission"
          value={summary.last_submitted ? format(parseISO(summary.last_submitted), 'MMM d') : '—'}
          color="info"
        />
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        {/* Trend */}
        <ChartCard
          title="Submission trend"
          icon={TrendingUp}
          actions={
            <>
              <div className="flex gap-1">
                {([30, 90, 180] as const).map((d) => (
                  <button
                    key={d}
                    onClick={() => setDays(d)}
                    className={`text-xs px-2.5 py-1.5 rounded-md transition-colors ${
                      days === d
                        ? 'bg-[var(--color-accent)] text-white'
                        : 'bg-[var(--color-bg-tertiary)] text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)] border border-[var(--color-border)]'
                    }`}
                  >
                    {d}d
                  </button>
                ))}
              </div>
              <ExportPngButton targetRef={chartRef} />
            </>
          }
        >
          <div className="flex flex-wrap items-center gap-x-6 gap-y-1 mb-3 text-xs text-[var(--color-text-muted)]">
            <span><strong className="text-[var(--color-text-primary)]">{windowTotal}</strong> in window</span>
            <span><strong className="text-[var(--color-text-primary)]">{avgPerDay}</strong>/day avg</span>
            <span>Peak: <strong className="text-[var(--color-text-primary)]">{peakDay.count}</strong> on {peakDay.date}</span>
            {summary.first_submitted && (
              <span>Since {format(parseISO(summary.first_submitted), 'MMM d, yyyy')}</span>
            )}
          </div>
          {trendLoading ? (
            <ChartSkeleton />
          ) : chartData.every((d) => d.count === 0) ? (
            <ChartEmpty message="No submissions in the selected window." />
          ) : (
            <div ref={chartRef} style={{ height: 260 }}>
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={chartData} margin={{ top: 5, right: 10, left: -10, bottom: 0 }}>
                  <defs>
                    <linearGradient id="gradSurvey360" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="var(--color-accent)" stopOpacity={0.25} />
                      <stop offset="95%" stopColor="var(--color-accent)" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" vertical={false} />
                  <XAxis dataKey="date" tick={AXIS_TICK} tickLine={false} axisLine={false} interval="preserveStartEnd" />
                  <YAxis tick={AXIS_TICK} tickLine={false} axisLine={false} allowDecimals={false} />
                  <Tooltip contentStyle={TOOLTIP_STYLE} />
                  <Area
                    type="monotone"
                    dataKey="count"
                    stroke="var(--color-accent)"
                    fill="url(#gradSurvey360)"
                    strokeWidth={2}
                    dot={false}
                    name="Submissions"
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}
        </ChartCard>

        {/* Completion */}
        <ChartCard title="Completion" icon={ShieldCheck}>
          {completionLoading ? (
            <ChartSkeleton height={220} />
          ) : !completion || donutTotal === 0 ? (
            <ChartEmpty icon={ShieldCheck} message="No submissions to analyse yet." />
          ) : (
            <>
              <div style={{ height: 170 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={completionDonut}
                      dataKey="value"
                      innerRadius={48}
                      outerRadius={72}
                      paddingAngle={3}
                      strokeWidth={2}
                      stroke="var(--color-bg-secondary)"
                    >
                      {completionDonut.map((entry) => (
                        <Cell key={entry.name} fill={entry.color} />
                      ))}
                    </Pie>
                    <Tooltip contentStyle={TOOLTIP_STYLE} />
                  </PieChart>
                </ResponsiveContainer>
              </div>
              <ul className="mt-2 space-y-1.5">
                {completionDonut.map((d) => (
                  <li key={d.name} className="flex items-center gap-2 text-xs text-[var(--color-text-secondary)]">
                    <span className="w-2.5 h-2.5 rounded-full" style={{ background: d.color }} />
                    <span className="flex-1">{d.name}</span>
                    <span className="font-mono">{d.value} ({pctLabel(d.value, donutTotal)})</span>
                  </li>
                ))}
              </ul>
              <p className="text-xs text-[var(--color-text-muted)] mt-3 border-t border-[var(--color-border)] pt-3">
                Avg {completion.avg_answers_per_response} answers per submission ·{' '}
                {completion.questions} question{completion.questions === 1 ? '' : 's'}
              </p>
            </>
          )}
        </ChartCard>
      </div>

      {/* Lowest answer rates */}
      <ChartCard
        title="Questions with the lowest answer rate"
        icon={HelpCircle}
        actions={
          <button
            onClick={onGotoQuality}
            className="text-xs text-[var(--color-accent)] hover:underline"
          >
            Review all non-response →
          </button>
        }
      >
        {!missing ? (
          <ChartSkeleton height={120} />
        ) : lowestAnswerRate.every((q) => q.rate >= 100) ? (
          <p className="text-sm text-[var(--color-text-muted)]">Every question was answered by all respondents.</p>
        ) : (
          <ul className="divide-y divide-[var(--color-border)]">
            {lowestAnswerRate.map((q) => (
              <li key={q.question_id} className="py-2.5 flex items-center gap-4">
                <span className="text-xs text-[var(--color-text-muted)] w-8 shrink-0">Q{q.order}</span>
                <span className="text-sm text-[var(--color-text-primary)] truncate flex-1" title={q.question_text}>
                  {q.question_text || `Question ${q.question_id}`}
                </span>
                <div className="w-40 shrink-0"><AnswerRateBar rate={q.rate} /></div>
                <span className="text-xs font-mono text-[var(--color-text-secondary)] w-24 text-right shrink-0">
                  {q.answered_responses}/{missing.total_responses} · {Math.round(q.rate)}%
                </span>
              </li>
            ))}
          </ul>
        )}
      </ChartCard>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Tab 2: Questions (question-by-question breakdown, SurveyMonkey-style)
// ---------------------------------------------------------------------------
function QuestionDetail({
  surveyId, questionId, questionOrder, questionType, questionText, answered, total,
}: {
  surveyId: number
  questionId: number
  questionOrder: number
  questionType: string
  questionText: string
  answered: number
  total: number
}) {
  const dist = useParquetAnswerDistribution(surveyId, questionId)
  const numeric = useParquetNumericSummary(surveyId, questionId)

  const isNumeric = (numeric.data?.numeric_answers ?? 0) > 0
  const distLoading = dist.isLoading || (isNumeric && numeric.isLoading)

  const barData = useMemo(() => {
    const d = dist.data
    if (!d) return []
    return d.options.length > 0
      ? d.options.map((o) => ({ label: o.option, count: o.count }))
      : d.categories.map((c) => ({ label: String(c.value ?? '(blank)'), count: c.count }))
  }, [dist.data])

  const barTotal = barData.reduce((s, r) => s + r.count, 0)
  const rate = pctOf(answered, total)
  const fileSlug = `survey-${surveyId}-q${questionOrder}`

  const downloadDistributionCsv = () => {
    downloadCsv(
      `${fileSlug}-distribution.csv`,
      ['Value', 'Count', 'Percent of answered'],
      barData.map((r) => [r.label, r.count, barTotal > 0 ? `${((r.count / barTotal) * 100).toFixed(1)}%` : '0%']),
    )
  }

  const downloadNumericCsv = () => {
    const n = numeric.data
    if (!n) return
    downloadCsv(
      `${fileSlug}-numeric-summary.csv`,
      ['Metric', 'Value'],
      [
        ['Numeric answers', n.numeric_answers],
        ['Min', n.min], ['Max', n.max], ['Mean', n.mean], ['Std dev', n.std],
        ['p25', n.percentiles?.p25], ['p50 (median)', n.percentiles?.p50], ['p75', n.percentiles?.p75],
      ],
    )
  }

  return (
    <ChartCard
      title={`Q${questionOrder} · ${questionType === 'free_text' ? 'Free text' : 'Question'} detail`}
      icon={BarChart2}
      actions={
        questionType === 'free_text' ? undefined : (
          isNumeric ? (
            <DownloadCsvButton onDownload={downloadNumericCsv} title="Download numeric summary as CSV" />
          ) : (
            <DownloadCsvButton onDownload={downloadDistributionCsv} title="Download distribution as CSV" />
          )
        )
      }
    >
      <p className="text-sm text-[var(--color-text-primary)] mb-3 line-clamp-2">{questionText}</p>
      <div className="flex flex-wrap items-center gap-3 mb-4 text-xs text-[var(--color-text-muted)]">
        <TypeBadge type={questionType} />
        <span><strong className="text-[var(--color-text-primary)]">{answered}</strong> of {total} answered</span>
        <span className="w-32"><AnswerRateBar rate={rate} /></span>
        <span className="font-mono">{rate}%</span>
      </div>

      {distLoading ? (
        <ChartSkeleton />
      ) : questionType === 'free_text' ? (
        <div className="flex items-start gap-2 p-3 rounded-lg bg-[var(--color-bg-tertiary)] border border-[var(--color-border)]">
          <ShieldAlert className="w-4 h-4 text-[var(--color-text-muted)] flex-shrink-0 mt-0.5" />
          <p className="text-xs text-[var(--color-text-secondary)]">
            Open-ended answers are PII-redacted at export time and are never published
            or charted in the aggregate layer. They are available only through the
            response-review workflow, not as value-frequency charts.
          </p>
        </div>
      ) : isNumeric && numeric.data ? (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-4">
            <StatChip label="Mean" value={fmtNum(numeric.data.mean)} color="info" />
            <StatChip label="Median (p50)" value={fmtNum(numeric.data.percentiles?.p50)} color="accent" />
            <StatChip label="Std dev" value={fmtNum(numeric.data.std)} color="info" />
            <StatChip label="n" value={numeric.data.numeric_answers} color="accent" />
          </div>
          {numeric.data.percentiles && (
            <div style={{ height: 200 }}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={[
                    { q: 'Min', v: numeric.data.min ?? 0 },
                    { q: 'p25', v: numeric.data.percentiles.p25 },
                    { q: 'p50', v: numeric.data.percentiles.p50 },
                    { q: 'p75', v: numeric.data.percentiles.p75 },
                    { q: 'Max', v: numeric.data.max ?? 0 },
                  ]}
                  margin={{ top: 5, right: 10, left: -10, bottom: 0 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" vertical={false} />
                  <XAxis dataKey="q" tick={AXIS_TICK} tickLine={false} axisLine={false} />
                  <YAxis tick={AXIS_TICK} tickLine={false} axisLine={false} />
                  <Tooltip contentStyle={TOOLTIP_STYLE} formatter={(v: unknown) => [fmtNum(Number(v)), 'Value']} />
                  <Bar dataKey="v" fill="var(--color-info)" radius={[4, 4, 0, 0]} name="Value" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </>
      ) : barData.length === 0 ? (
        <ChartEmpty message="No answers recorded for this question yet." />
      ) : (
        <>
          {(dist.data?.options.length ?? 0) > 0 && (
            <p className="text-[10px] uppercase tracking-wide text-[var(--color-text-muted)] mb-2">
              Multi-select — respondents could tick multiple options
            </p>
          )}
          <div style={{ height: Math.max(180, barData.length * 36 + 40) }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={barData} layout="vertical" margin={{ top: 5, right: 30, left: 10, bottom: 5 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" horizontal={false} />
                <XAxis type="number" tick={AXIS_TICK} tickLine={false} axisLine={false} allowDecimals={false} />
                <YAxis
                  dataKey="label"
                  type="category"
                  tick={AXIS_TICK}
                  tickLine={false}
                  axisLine={false}
                  width={140}
                  tickFormatter={(v: string) => (v.length > 20 ? v.slice(0, 20) + '…' : v)}
                />
                <Tooltip
                  contentStyle={TOOLTIP_STYLE}
                  cursor={{ fill: 'var(--color-bg-hover)' }}
                  formatter={(v: unknown) => {
                    const n = typeof v === 'number' ? v : 0
                    return [`${n} (${barTotal > 0 ? ((n / barTotal) * 100).toFixed(1) : 0}%)`, 'Responses']
                  }}
                />
                <Bar dataKey="count" fill="var(--color-accent)" radius={[0, 4, 4, 0]} barSize={18} name="Responses" />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="mt-4 rounded-xl overflow-hidden border border-[var(--color-border)]">
            <table className="w-full text-xs">
              <thead className="bg-[var(--color-bg-tertiary)]">
                <tr>
                  <th className="px-4 py-2 text-left font-medium text-[var(--color-text-muted)]">Answer</th>
                  <th className="px-4 py-2 text-right font-medium text-[var(--color-text-muted)]">Count</th>
                  <th className="px-4 py-2 text-right font-medium text-[var(--color-text-muted)]">%</th>
                </tr>
              </thead>
              <tbody>
                {barData.map((r) => (
                  <tr key={r.label} className="border-t border-[var(--color-border)]">
                    <td className="px-4 py-2 text-[var(--color-text-primary)]">{r.label}</td>
                    <td className="px-4 py-2 text-right font-mono text-[var(--color-text-secondary)]">{r.count}</td>
                    <td className="px-4 py-2 text-right font-mono text-[var(--color-text-secondary)]">
                      {barTotal > 0 ? ((r.count / barTotal) * 100).toFixed(1) : '0.0'}%
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {dist.data?.categories.some((c) => c.value === '<REDACTION_UNAVAILABLE>') && (
            <div className="flex items-center gap-2 mt-3 p-2.5 rounded-lg bg-[var(--color-warning-muted)] border border-[var(--color-warning)]/30">
              <ShieldAlert className="w-3.5 h-3.5 text-[var(--color-warning)] flex-shrink-0" />
              <p className="text-xs text-[var(--color-warning)]">
                Some answers are withheld because PII redaction was unavailable at export time — never published unredacted.
              </p>
            </div>
          )}
        </>
      )}
    </ChartCard>
  )
}

function QuestionsTab({ surveyId }: { surveyId: number }) {
  const { data: survey, isLoading } = useSurvey(surveyId)
  const { data: missing } = useParquetMissingAnalysis(surveyId)
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const [search, setSearch] = useState('')

  const questions = useMemo(
    () => [...(survey?.questions ?? [])].sort((a, b) => a.order - b.order),
    [survey],
  )
  const missingById = useMemo(
    () => new Map((missing?.questions ?? []).map((q) => [q.question_id, q])),
    [missing],
  )
  const total = missing?.total_responses ?? 0

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase()
    if (!q) return questions
    return questions.filter(
      (question) =>
        question.text.toLowerCase().includes(q) || `q${question.order}`.includes(q),
    )
  }, [questions, search])

  const active = useMemo(
    () => questions.find((q) => q.id === selectedId) ?? questions[0] ?? null,
    [questions, selectedId],
  )

  if (isLoading) {
    return (
      <div className="grid grid-cols-1 lg:grid-cols-[320px_1fr] gap-6">
        <ChartSkeleton height={420} />
        <ChartSkeleton height={420} />
      </div>
    )
  }
  if (questions.length === 0) {
    return <ChartEmpty icon={ListChecks} message="This survey has no questions yet — add some in the survey builder." />
  }

  return (
    <div className="grid grid-cols-1 lg:grid-cols-[340px_1fr] gap-6 items-start">
      {/* Navigator */}
      <Card className="p-4 lg:sticky lg:top-6">
        <div className="relative mb-3">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-[var(--color-text-muted)] pointer-events-none" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search questions…"
            className="w-full rounded-lg border bg-[var(--color-bg-tertiary)] border-[var(--color-border)] pl-9 pr-3 py-2 text-sm text-[var(--color-text-primary)] placeholder:text-[var(--color-text-muted)] focus:outline-none focus:ring-2 focus:ring-[var(--color-accent)]/50"
          />
        </div>
        <p className="text-[10px] uppercase tracking-wider text-[var(--color-text-muted)] px-1 mb-1.5">
          {filtered.length} of {questions.length} questions
        </p>
        <ul className="space-y-1 max-h-[560px] overflow-y-auto pr-1">
          {filtered.map((question) => {
            const entry = missingById.get(question.id)
            const answered = entry?.answered_responses ?? 0
            const rate = total > 0 ? (answered / total) * 100 : 0
            const isActive = active?.id === question.id
            return (
              <li key={question.id}>
                <button
                  onClick={() => setSelectedId(question.id)}
                  className={`w-full text-left rounded-lg border px-3 py-2.5 transition-colors ${
                    isActive
                      ? 'border-[var(--color-accent)] bg-[var(--color-accent-muted)]'
                      : 'border-transparent hover:bg-[var(--color-bg-hover)]'
                  }`}
                >
                  <div className="flex items-center gap-2">
                    <span className="text-[10px] font-mono text-[var(--color-text-muted)] w-6 shrink-0">Q{question.order}</span>
                    <span className="text-xs text-[var(--color-text-primary)] truncate flex-1" title={question.text}>
                      {question.text}
                    </span>
                  </div>
                  <div className="flex items-center gap-2 mt-1.5 pl-8">
                    <div className="flex-1"><AnswerRateBar rate={rate} /></div>
                    <span className="text-[10px] font-mono text-[var(--color-text-muted)] w-9 text-right">{Math.round(rate)}%</span>
                  </div>
                </button>
              </li>
            )
          })}
          {filtered.length === 0 && (
            <li className="text-xs text-[var(--color-text-muted)] px-3 py-4 text-center">No questions match “{search}”.</li>
          )}
        </ul>
      </Card>

      {/* Detail */}
      {active && (
        <QuestionDetail
          key={active.id}
          surveyId={surveyId}
          questionId={active.id}
          questionOrder={active.order}
          questionType={active.type}
          questionText={active.text}
          answered={missingById.get(active.id)?.answered_responses ?? 0}
          total={total}
        />
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Tab 3: Cross-tabulation
// ---------------------------------------------------------------------------
const CROSS_TAB_PALETTE = [
  'var(--color-accent)',
  'var(--color-info)',
  'var(--color-warning)',
  'var(--color-danger)',
  '#3e4a63',
  '#4f5b2a',
  '#6b4257',
  '#8a5a18',
  '#2f5e5b',
  '#5d4a6e',
]

function CrossTabTab({ surveyId }: { surveyId: number }) {
  const { data: survey, isLoading } = useSurvey(surveyId)
  const categorical = useMemo(
    () => (survey?.questions ?? []).filter((q) => q.type !== 'free_text').sort((a, b) => a.order - b.order),
    [survey],
  )
  const [rowId, setRowId] = useState<number | null>(null)
  const [colId, setColId] = useState<number | null>(null)

  const effectiveRow = rowId ?? categorical[0]?.id ?? null
  const effectiveCol = colId ?? categorical.find((q) => q.id !== effectiveRow)?.id ?? null

  const crossTab = useParquetCrossTab(surveyId, effectiveRow, effectiveCol)

  const cellLookup = useMemo(() => {
    const map = new Map<string, number>()
    for (const cell of crossTab.data?.cells ?? []) {
      map.set(`${cell.row}||${cell.col}`, cell.count)
    }
    return map
  }, [crossTab.data])

  const maxCell = useMemo(
    () => (crossTab.data?.cells ?? []).reduce((m, c) => Math.max(m, c.count), 0),
    [crossTab.data],
  )

  const chartData = useMemo(
    () =>
      (crossTab.data?.row_keys ?? []).map((rk) => {
        const row: Record<string, string | number> = { row: rk.value }
        for (const ck of crossTab.data?.col_keys ?? []) {
          row[ck.value] = cellLookup.get(`${rk.value}||${ck.value}`) ?? 0
        }
        return row
      }),
    [crossTab.data, cellLookup],
  )

  const downloadCrossTabCsv = () => {
    const d = crossTab.data
    if (!d) return
    const colValues = d.col_keys.map((c) => c.value)
    const rows = d.row_keys.map((rk) => [
      rk.value,
      ...colValues.map((ck) => cellLookup.get(`${rk.value}||${ck}`) ?? 0),
      rk.total,
    ])
    rows.push([
      'Total',
      ...colValues.map((ck) => d.col_keys.find((c) => c.value === ck)?.total ?? 0),
      d.cells.reduce((s, c) => s + c.count, 0),
    ])
    downloadCsv(
      `survey-${surveyId}-crosstab-q${d.row_question_id}-vs-q${d.col_question_id}.csv`,
      [d.row_question_text || 'Row \\ Column', ...colValues, 'Total'],
      rows,
    )
  }

  if (isLoading) return <ChartSkeleton height={420} />
  if (categorical.length < 2) {
    return (
      <ChartEmpty
        icon={GitCompare}
        message="Cross-tabulation needs at least two non-free-text questions (single or multi select)."
      />
    )
  }

  const rowSelect = (
    <select
      value={effectiveRow ?? ''}
      onChange={(e) => setRowId(Number(e.target.value))}
      className="text-xs bg-[var(--color-bg-tertiary)] border border-[var(--color-border)] rounded-lg px-2.5 py-2 text-[var(--color-text-primary)] outline-none max-w-[260px] truncate focus:border-[var(--color-accent)]"
      aria-label="Row question"
    >
      {categorical.map((q) => (
        <option key={q.id} value={q.id} disabled={q.id === effectiveCol}>
          Q{q.order}: {q.text.substring(0, 60)}{q.text.length > 60 ? '…' : ''}
        </option>
      ))}
    </select>
  )
  const colSelect = (
    <select
      value={effectiveCol ?? ''}
      onChange={(e) => setColId(Number(e.target.value))}
      className="text-xs bg-[var(--color-bg-tertiary)] border border-[var(--color-border)] rounded-lg px-2.5 py-2 text-[var(--color-text-primary)] outline-none max-w-[260px] truncate focus:border-[var(--color-accent)]"
      aria-label="Column question"
    >
      {categorical.map((q) => (
        <option key={q.id} value={q.id} disabled={q.id === effectiveRow}>
          Q{q.order}: {q.text.substring(0, 60)}{q.text.length > 60 ? '…' : ''}
        </option>
      ))}
    </select>
  )

  return (
    <ChartCard
      title="Cross-tabulation"
      icon={GitCompare}
      actions={
        <DownloadCsvButton onDownload={downloadCrossTabCsv} title="Download the cross-tab grid as CSV" />
      }
    >
      {/* Question pickers */}
      <div className="flex flex-wrap items-center gap-2 mb-5 text-xs text-[var(--color-text-muted)]">
        <span className="font-medium text-[var(--color-text-secondary)]">Rows</span>
        {rowSelect}
        <GitCompare className="w-4 h-4" />
        <span className="font-medium text-[var(--color-text-secondary)]">Columns</span>
        {colSelect}
      </div>

      {crossTab.isLoading ? (
        <ChartSkeleton height={320} />
      ) : crossTab.isError || !crossTab.data ? (
        <ChartEmpty message="Not exported yet — run the export to publish this survey's data." />
      ) : crossTab.data.total_paired === 0 ? (
        <ChartEmpty
          icon={GitCompare}
          message="No submissions answered both questions (or both axes have only free-text/numeric answers)."
        />
      ) : (
        <>
          {/* Pairing summary */}
          <div className="flex flex-wrap items-center gap-x-6 gap-y-1 mb-4 text-xs text-[var(--color-text-muted)]">
            <span><strong className="text-[var(--color-text-primary)]">{crossTab.data.total_paired}</strong> submissions answered both</span>
            <span>Row question answered by {crossTab.data.row_answered}</span>
            <span>Column question answered by {crossTab.data.col_answered}</span>
            {crossTab.data.row_truncated && <span className="text-[var(--color-warning)]">Row categories capped at 50</span>}
            {crossTab.data.col_truncated && <span className="text-[var(--color-warning)]">Column categories capped at 50</span>}
          </div>

          {/* Stacked bar (only when the grid is small enough to read) */}
          {crossTab.data.row_keys.length <= CROSS_TAB_CHART_MAX_ROWS && (
            <>
              <div className="flex flex-wrap gap-3 mb-2 text-xs text-[var(--color-text-muted)]">
                {crossTab.data.col_keys.map((ck, i) => (
                  <span key={ck.value} className="flex items-center gap-1.5">
                    <span
                      className="w-2.5 h-2.5 rounded-sm inline-block"
                      style={{ background: CROSS_TAB_PALETTE[i % CROSS_TAB_PALETTE.length] }}
                    />
                    {ck.value}
                  </span>
                ))}
              </div>
              <div style={{ height: 260 }} className="mb-5">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData} margin={{ top: 5, right: 10, left: -10, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" vertical={false} />
                  <XAxis
                    dataKey="row"
                    tick={AXIS_TICK}
                    tickLine={false}
                    axisLine={false}
                    tickFormatter={(v: string) => (v.length > 14 ? v.slice(0, 14) + '…' : v)}
                  />
                  <YAxis tick={AXIS_TICK} tickLine={false} axisLine={false} allowDecimals={false} />
                  <Tooltip contentStyle={TOOLTIP_STYLE} cursor={{ fill: 'var(--color-bg-hover)' }} />
                  {crossTab.data.col_keys.map((ck, i) => (
                    <Bar
                      key={ck.value}
                      dataKey={ck.value}
                      stackId="crosstab"
                      fill={CROSS_TAB_PALETTE[i % CROSS_TAB_PALETTE.length]}
                      radius={i === crossTab.data!.col_keys.length - 1 ? [4, 4, 0, 0] : [0, 0, 0, 0]}
                      name={ck.value}
                    />
                  ))}
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </>
          )}

          {/* Heat table */}
          <div className="rounded-xl overflow-auto border border-[var(--color-border)]">
            <table className="w-full text-xs border-collapse">
              <thead className="bg-[var(--color-bg-tertiary)]">
                <tr>
                  <th className="px-3 py-2.5 text-left font-medium text-[var(--color-text-muted)] sticky left-0 bg-[var(--color-bg-tertiary)]">
                    {crossTab.data.row_question_text || 'Row'} ↓ · {crossTab.data.col_question_text || 'Column'} →
                  </th>
                  {crossTab.data.col_keys.map((ck) => (
                    <th key={ck.value} className="px-3 py-2.5 text-right font-medium text-[var(--color-text-muted)] whitespace-nowrap">
                      {ck.value}
                      <span className="block text-[10px] font-normal">n={ck.total}</span>
                    </th>
                  ))}
                  <th className="px-3 py-2.5 text-right font-medium text-[var(--color-text-muted)]">Total ↓</th>
                </tr>
              </thead>
              <tbody>
                {crossTab.data.row_keys.map((rk) => (
                  <tr key={rk.value} className="border-t border-[var(--color-border)]">
                    <td className="px-3 py-2.5 font-medium text-[var(--color-text-primary)] sticky left-0 bg-[var(--color-bg-secondary)] whitespace-nowrap">
                      {rk.value}
                      <span className="block text-[10px] font-normal text-[var(--color-text-muted)]">n={rk.total}</span>
                    </td>
                    {crossTab.data.col_keys.map((ck) => {
                      const count = cellLookup.get(`${rk.value}||${ck.value}`) ?? 0
                      const intensity = maxCell > 0 ? count / maxCell : 0
                      return (
                        <td
                          key={ck.value}
                          className="px-3 py-2.5 text-right font-mono"
                          style={{
                            background: `color-mix(in srgb, var(--color-accent) ${Math.round(intensity * 32)}%, transparent)`,
                          }}
                        >
                          <span className="text-[var(--color-text-primary)]">{count}</span>
                          <span className="block text-[10px] text-[var(--color-text-muted)]">
                            {rk.total > 0 && count > 0 ? `${((count / rk.total) * 100).toFixed(0)}%` : '—'}
                          </span>
                        </td>
                      )
                    })}
                    <td className="px-3 py-2.5 text-right font-mono font-semibold text-[var(--color-text-secondary)]">{rk.total}</td>
                  </tr>
                ))}
              </tbody>
              <tfoot className="bg-[var(--color-bg-tertiary)] border-t border-[var(--color-border)]">
                <tr>
                  <td className="px-3 py-2.5 font-medium text-[var(--color-text-muted)] sticky left-0 bg-[var(--color-bg-tertiary)]">Total →</td>
                  {crossTab.data.col_keys.map((ck) => (
                    <td key={ck.value} className="px-3 py-2.5 text-right font-mono font-semibold text-[var(--color-text-secondary)]">
                      {ck.total}
                    </td>
                  ))}
                  <td className="px-3 py-2.5 text-right font-mono font-bold text-[var(--color-text-primary)]">
                    {crossTab.data.cells.reduce((s, c) => s + c.count, 0)}
                  </td>
                </tr>
              </tfoot>
            </table>
          </div>
          <p className="text-[10px] text-[var(--color-text-muted)] mt-2">
            Option-level counting: a multi-select submission contributes to each ticked option. Cell % is the row share. Blank answers are excluded.
          </p>
        </>
      )}
    </ChartCard>
  )
}

// ---------------------------------------------------------------------------
// Tab 4: Data quality (non-response + completion buckets)
// ---------------------------------------------------------------------------
function DataQualityTab({ surveyId }: { surveyId: number }) {
  const { data, isLoading, error } = useParquetMissingAnalysis(surveyId)
  const { data: completion, isLoading: completionLoading } = useParquetCompletion(surveyId)
  const [search, setSearch] = useState('')

  const rows = useMemo(() => {
    const all = [...(data?.questions ?? [])].sort((a, b) => a.order - b.order)
    const q = search.trim().toLowerCase()
    if (!q) return all
    return all.filter(
      (r) => (r.question_text ?? '').toLowerCase().includes(q) || `q${r.order}`.includes(q),
    )
  }, [data, search])

  const downloadCsvFile = () => {
    downloadCsv(
      `survey-${surveyId}-non-response-analysis.csv`,
      ['#', 'Question', 'Type', 'Answered', 'Missing', 'Answer rate %'],
      rows.map((q) => {
        const totalForRow = q.answered_responses + q.missing_responses
        return [
          `Q${q.order}`,
          q.question_text ?? '',
          q.type,
          q.answered_responses,
          q.missing_responses,
          totalForRow > 0 ? ((q.answered_responses / totalForRow) * 100).toFixed(1) : '0.0',
        ]
      }),
    )
  }

  return (
    <div className="space-y-6">
      {/* Completion buckets */}
      <ChartCard title="Completion depth" icon={ShieldCheck}>
        <p className="text-xs text-[var(--color-text-muted)] mb-4">
          How much of each submission was answered — 100% means every question was answered.
        </p>
        {completionLoading ? (
          <ChartSkeleton height={180} />
        ) : !completion ? (
          <ChartEmpty message="Not exported yet." />
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-[1fr_auto] gap-6 items-center">
            <div style={{ height: 170 }}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={completion.buckets} margin={{ top: 5, right: 10, left: -10, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" vertical={false} />
                  <XAxis dataKey="label" tick={AXIS_TICK} tickLine={false} axisLine={false} />
                  <YAxis tick={AXIS_TICK} tickLine={false} axisLine={false} allowDecimals={false} />
                  <Tooltip contentStyle={TOOLTIP_STYLE} cursor={{ fill: 'var(--color-bg-hover)' }} />
                  <Bar dataKey="count" name="Submissions" radius={[4, 4, 0, 0]}>
                    {completion.buckets.map((b) => (
                      <Cell
                        key={b.label}
                        fill={b.label === '100%' ? 'var(--color-accent)' : b.label === 'No answers' ? 'var(--color-danger)' : 'var(--color-warning)'}
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
            <div className="grid grid-cols-3 md:grid-cols-1 gap-3">
              <StatChip label="Fully completed" value={completion.fully_completed} color="accent" />
              <StatChip label="Partial" value={completion.partial_completed} color="warning" />
              <StatChip label="No answers" value={completion.untouched} color="danger" />
            </div>
          </div>
        )}
      </ChartCard>

      {/* Non-response table */}
      <ChartCard
        title="Non-response analysis"
        icon={HelpCircle}
        actions={
          <>
            <div className="relative">
              <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-[var(--color-text-muted)] pointer-events-none" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Filter questions…"
                className="w-44 rounded-lg border bg-[var(--color-bg-tertiary)] border-[var(--color-border)] pl-8 pr-2 py-1.5 text-xs text-[var(--color-text-primary)] placeholder:text-[var(--color-text-muted)] focus:outline-none focus:ring-2 focus:ring-[var(--color-accent)]/50"
                aria-label="Filter questions"
              />
            </div>
            <DownloadCsvButton onDownload={downloadCsvFile} title="Download the non-response table as CSV" />
          </>
        }
      >
        <p className="text-xs text-[var(--color-text-muted)] mb-3">
          Respondents who did not answer each question. Branch-skipped questions count as missing (documented policy).
        </p>
        {isLoading ? (
          <ChartSkeleton />
        ) : error ? (
          <ChartEmpty icon={Table2} message="Not exported yet — run the export to publish this survey's questions metadata." />
        ) : (
          <div className="rounded-xl overflow-hidden border border-[var(--color-border)]">
            <table className="w-full text-sm">
              <thead className="bg-[var(--color-bg-tertiary)]">
                <tr>
                  <th className="px-4 py-2.5 text-left text-xs font-medium text-[var(--color-text-muted)]">#</th>
                  <th className="px-4 py-2.5 text-left text-xs font-medium text-[var(--color-text-muted)]">Question</th>
                  <th className="px-4 py-2.5 text-left text-xs font-medium text-[var(--color-text-muted)]">Type</th>
                  <th className="px-4 py-2.5 text-right text-xs font-medium text-[var(--color-text-muted)]">Answered</th>
                  <th className="px-4 py-2.5 text-right text-xs font-medium text-[var(--color-text-muted)]">Missing</th>
                  <th className="px-4 py-2.5 text-left text-xs font-medium text-[var(--color-text-muted)] w-36">Answer rate</th>
                </tr>
              </thead>
              <tbody>
                {rows.length === 0 ? (
                  <tr><td colSpan={6} className="px-4 py-6 text-center text-[var(--color-text-muted)]">No questions match “{search}”.</td></tr>
                ) : rows.map((q) => {
                  const totalForRow = q.answered_responses + q.missing_responses
                  const pct = totalForRow > 0 ? Math.round((q.answered_responses / totalForRow) * 100) : 0
                  return (
                    <tr key={q.question_id} className="border-t border-[var(--color-border)] hover:bg-[var(--color-bg-hover)] transition-colors">
                      <td className="px-4 py-2.5 text-[var(--color-text-muted)]">Q{q.order}</td>
                      <td className="px-4 py-2.5 text-[var(--color-text-primary)] max-w-[280px] truncate" title={q.question_text}>
                        {q.question_text || `Question ${q.question_id}`}
                      </td>
                      <td className="px-4 py-2.5"><TypeBadge type={q.type} /></td>
                      <td className="px-4 py-2.5 text-right font-mono">{q.answered_responses}</td>
                      <td className={`px-4 py-2.5 text-right font-mono ${q.missing_responses > 0 ? 'text-[var(--color-warning)] font-semibold' : 'text-[var(--color-text-muted)]'}`}>
                        {q.missing_responses}
                      </td>
                      <td className="px-4 py-2.5">
                        <div className="flex items-center gap-2">
                          <div className="flex-1"><AnswerRateBar rate={pct} /></div>
                          <span className="text-[10px] font-mono text-[var(--color-text-muted)] w-8 text-right">{pct}%</span>
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </ChartCard>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Tab 5: Pipeline (export status, outbox, privacy note)
// ---------------------------------------------------------------------------
function PipelineTab({ surveyId }: { surveyId: number }) {
  const { data: status, isLoading, error } = useParquetStatus(surveyId)
  const { data: survey } = useSurvey(surveyId)
  const exportMutation = useParquetExport()

  const outbox = status?.outbox ?? {}
  const processed = outbox['processed'] ?? 0
  const pending = (outbox['pending'] ?? 0) + (outbox['processing'] ?? 0)
  const failed = outbox['failed'] ?? 0
  const notExported = !isLoading && !status?.analytics_available

  return (
    <div className="space-y-6">
      <ChartCard
        title="Analytics pipeline"
        icon={Database}
        actions={
          <button
            onClick={() => exportMutation.mutate()}
            disabled={exportMutation.isPending}
            className="flex items-center gap-1.5 text-xs text-white bg-[var(--color-accent)] hover:opacity-90 px-3 py-1.5 rounded-lg transition-opacity disabled:opacity-50"
            title="Process pending outbox rows now (bounded batch)"
          >
            {exportMutation.isPending
              ? <RefreshCw className="w-3.5 h-3.5 animate-spin" />
              : <Rocket className="w-3.5 h-3.5" />}
            Run export
          </button>
        }
      >
        {isLoading ? (
          <ChartSkeleton height={140} />
        ) : (
          <>
            {status && (
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 mb-4">
                <StatChip label="Responses exported" value={processed} color="accent" />
                <StatChip label="Pending / processing" value={pending} color={pending === 0 ? 'info' : 'warning'} />
                <StatChip label="Failed" value={failed} color={failed === 0 ? 'info' : 'danger'} />
              </div>
            )}
            {failed > 0 && (
              <div className="flex items-start gap-2 p-2.5 rounded-lg bg-[var(--color-danger-muted)] border border-[var(--color-danger)]/30 mb-3">
                <ShieldAlert className="w-4 h-4 text-[var(--color-danger)] flex-shrink-0 mt-0.5" />
                <p className="text-xs text-[var(--color-danger)]">
                  {failed} response{failed > 1 ? 's' : ''} exhausted their retry attempts. Check the backend logs for details — changing the questionnaire gives failed rows a fresh retry budget.
                </p>
              </div>
            )}
            {error || notExported ? (
              <ChartEmpty
                icon={Database}
                message="No analytical data published for this survey yet. New submissions are queued; click 'Run export' to publish the pending batch now."
              />
            ) : (
              <p className="text-xs text-[var(--color-text-muted)]">
                {survey?.title} · Aggregates come from privacy-published Parquet files that refresh on the next export run.
              </p>
            )}
          </>
        )}
        {exportMutation.isError && (
          <div className="flex items-start gap-2 mt-4 p-2.5 rounded-lg bg-[var(--color-danger-muted)] border border-[var(--color-danger)]/30">
            <ShieldAlert className="w-4 h-4 text-[var(--color-danger)] flex-shrink-0 mt-0.5" />
            <p className="text-xs text-[var(--color-danger)]">
              Export failed:{' '}
              {exportMutation.error instanceof Error ? exportMutation.error.message : 'unknown error'}
            </p>
          </div>
        )}
        {exportMutation.isSuccess && <ExportResultSummary summary={exportMutation.data} />}
      </ChartCard>

      {/* Privacy notice */}
      <Card className="p-5 flex items-start gap-3">
        <div className="p-1.5 rounded-lg bg-[var(--color-accent-muted)] shrink-0">
          <ShieldCheck className="w-4 h-4 text-[var(--color-accent)]" />
        </div>
        <div className="text-xs text-[var(--color-text-secondary)] space-y-1.5">
          <p className="font-semibold text-[var(--color-text-primary)] text-sm">Privacy by construction</p>
          <p>
            The analytical layer never contains GPS coordinates, enumerator identity, respondent
            session identifiers, collection durations or question timings. Free-text answers are
            PII-redacted at export time (Presidio + India-specific patterns); redaction failures
            are flagged and never published raw.
          </p>
          <p>
            Every figure in this workspace is an aggregate. No endpoint in this layer can list
            individual responses.
          </p>
        </div>
      </Card>
    </div>
  )
}

function ExportResultSummary({ summary }: { summary: ParquetExportSummary | undefined }) {
  if (!summary) return null
  return (
    <div className="mt-4 p-2.5 rounded-lg bg-[var(--color-bg-tertiary)] border border-[var(--color-border)]">
      <p className="text-xs text-[var(--color-text-secondary)]">
        Export batch: <strong>{summary.claimed}</strong> claimed ·{' '}
        <strong>{summary.succeeded}</strong> processed ·{' '}
        <strong>{summary.failed}</strong> failed ·{' '}
        <strong>{summary.retention_deleted}</strong> removed
        {summary.surveys_removed > 0 && (
          <span> · {summary.surveys_removed} deleted survey file set(s) purged</span>
        )}
        {summary.surveys_failed.length > 0 && (
          <span className="text-[var(--color-danger)]">
            {' '}· {summary.surveys_failed.length} survey update(s) encountered errors
          </span>
        )}
      </p>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Main page
// ---------------------------------------------------------------------------
const ANALYTICS_TABS = [
  { id: 'overview', label: 'Overview' },
  { id: 'questions', label: 'Questions' },
  { id: 'crosstab', label: 'Cross-tab' },
  { id: 'quality', label: 'Data quality' },
  { id: 'pipeline', label: 'Pipeline' },
]

function ParquetAnalyticsPage() {
  const [selectedSurvey, setSelectedSurvey] = useState<string>('')
  const [activeTab, setActiveTab] = useState('overview')
  const { data: surveys, isLoading: surveysLoading } = useSurveys()
  const exportMutation = useParquetExport()

  const surveyId = selectedSurvey ? parseInt(selectedSurvey) : undefined
  const { data: survey } = useSurvey(surveyId ?? 0)
  const summaryQuery = useParquetSummary(surveyId ?? 0)
  const showNotExported = surveyId !== undefined && !summaryQuery.isLoading && summaryQuery.isError

  return (
    <>
      <Header kicker="Field data / Analysis" title="Survey Analytics">
        <div className="flex items-center gap-2">
          <select
            value={selectedSurvey}
            onChange={(e) => setSelectedSurvey(e.target.value)}
            disabled={surveysLoading}
            className="bg-[var(--color-bg-tertiary)] border border-[var(--color-border)] rounded-lg px-3 py-1.5 text-sm text-[var(--color-text-primary)] outline-none focus:border-[var(--color-accent)] transition-colors disabled:opacity-50 max-w-[220px] truncate"
            aria-label="Select survey"
          >
            <option value="">Select a survey…</option>
            {surveys?.map((s) => (
              <option key={s.id} value={s.id}>{s.title}</option>
            ))}
          </select>
          {surveyId !== undefined && (
            <button
              onClick={() => exportMutation.mutate()}
              disabled={exportMutation.isPending}
              title="Process pending outbox rows now (bounded batch)"
              className="flex items-center gap-1.5 text-xs font-medium text-white bg-[var(--color-accent)] hover:opacity-90 px-3 py-1.5 rounded-lg transition-opacity disabled:opacity-50"
            >
              {exportMutation.isPending
                ? <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                : exportMutation.isSuccess
                  ? <Check className="w-3.5 h-3.5" />
                  : <Rocket className="w-3.5 h-3.5" />}
              <span className="hidden sm:inline">
                {exportMutation.isPending ? 'Exporting…' : exportMutation.isSuccess ? 'Exported' : 'Run export'}
              </span>
            </button>
          )}
        </div>
      </Header>

      <PageContainer>
        {surveyId === undefined ? (
          <ChartEmpty
            icon={Database}
            message="Pick a survey above to explore its analytics — submission trends, question-level breakdowns, cross-tabulation and data quality. Submissions are exported asynchronously after being committed to MySQL."
          />
        ) : showNotExported ? (
          <NotExportedHero surveyTitle={survey?.title} />
        ) : (
          <div>
            <Tabs tabs={ANALYTICS_TABS} activeTab={activeTab} onChange={setActiveTab} className="mb-6" />
            <motion.div
              key={activeTab}
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.25 }}
            >
              {activeTab === 'overview' && (
                <OverviewTab surveyId={surveyId} onGotoQuality={() => setActiveTab('quality')} />
              )}
              {activeTab === 'questions' && <QuestionsTab surveyId={surveyId} />}
              {activeTab === 'crosstab' && (
                <CrossTabTab key={surveyId} surveyId={surveyId} />
              )}
              {activeTab === 'quality' && <DataQualityTab surveyId={surveyId} />}
              {activeTab === 'pipeline' && <PipelineTab surveyId={surveyId} />}
            </motion.div>
          </div>
        )}
      </PageContainer>
    </>
  )
}
