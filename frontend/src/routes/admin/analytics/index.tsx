import { createFileRoute } from '@tanstack/react-router'
import { useState, useRef, useCallback, useMemo } from 'react'
import {
  AreaChart, Area, BarChart, Bar, XAxis, YAxis,
  CartesianGrid, Tooltip, ResponsiveContainer, Cell, ReferenceLine,
} from 'recharts'
import {
  useReactTable, getCoreRowModel, getSortedRowModel,
  flexRender, createColumnHelper,
} from '@tanstack/react-table'
import type { SortingState } from '@tanstack/react-table'
import {
  format, subDays, startOfDay, parseISO, isWithinInterval,
  eachDayOfInterval,
} from 'date-fns'
import { toPng } from 'html-to-image'
import {
  Download, BarChart2, TrendingUp, ShieldAlert,
  Lock, ChevronUp, ChevronDown, RefreshCw, Calendar,
  AlertTriangle, MessageSquare, Users,
} from 'lucide-react'
import { motion } from 'motion/react'

import { Header } from '@/components/layout/Header'
import { PageContainer } from '@/components/layout/PageContainer'
import { Card } from '@/components/ui/Card'
import {
  useSurveys, useSurvey,
  useResponsesOverTime,
  useAnswerDistribution,
  useFraudSummary,
  useSurveyAnonymizationRuns,
  useAnonymizationResults,
} from '@/lib/queries'
import type { FraudSummaryItem } from '@/lib/schemas'

export const Route = createFileRoute('/admin/analytics/')({
  component: AnalyticsDashboard,
})

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------
type DateRange = '7d' | '30d' | '90d'

interface EnumeratorRow {
  name: string
  avgScore: number
  count: number
  flaggedCount: number
}

// ---------------------------------------------------------------------------
// Shared chart style helpers
// ---------------------------------------------------------------------------
const TOOLTIP_STYLE = {
  backgroundColor: 'var(--color-bg-secondary)',
  border: '1px solid var(--color-border)',
  borderRadius: '8px',
  color: 'var(--color-text-primary)',
  fontSize: '12px',
}

const AXIS_TICK = { fill: 'var(--color-text-secondary)', fontSize: 11 }

// ---------------------------------------------------------------------------
// Skeleton placeholder
// ---------------------------------------------------------------------------
function ChartSkeleton({ height = 280 }: { height?: number }) {
  return (
    <div
      className="w-full rounded-xl bg-[var(--color-bg-tertiary)] animate-pulse"
      style={{ height }}
    />
  )
}

// ---------------------------------------------------------------------------
// Empty state
// ---------------------------------------------------------------------------
function ChartEmpty({ message }: { message: string }) {
  return (
    <div
      className="flex flex-col items-center justify-center gap-2 border border-dashed border-[var(--color-border)] rounded-xl text-[var(--color-text-muted)]"
      style={{ height: 280 }}
    >
      <BarChart2 className="w-8 h-8 opacity-30" />
      <p className="text-sm">{message}</p>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Export button (per-card)
// ---------------------------------------------------------------------------
function ExportButton({ containerRef }: { containerRef: React.RefObject<HTMLDivElement | null> }) {
  const [exporting, setExporting] = useState(false)

  const handleExport = useCallback(async () => {
    if (!containerRef.current || exporting) return
    setExporting(true)
    try {
      const dataUrl = await toPng(containerRef.current, { cacheBust: true })
      const link = document.createElement('a')
      link.download = `chart-${Date.now()}.png`
      link.href = dataUrl
      link.click()
    } catch (e) {
      console.error('Export failed', e)
    } finally {
      setExporting(false)
    }
  }, [containerRef, exporting])

  return (
    <button
      onClick={handleExport}
      disabled={exporting}
      title="Export as PNG"
      className="flex items-center gap-1.5 text-xs text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)] bg-[var(--color-bg-tertiary)] border border-[var(--color-border)] px-2.5 py-1.5 rounded-lg transition-colors disabled:opacity-50"
    >
      {exporting
        ? <RefreshCw className="w-3.5 h-3.5 animate-spin" />
        : <Download className="w-3.5 h-3.5" />}
      PNG
    </button>
  )
}

// ---------------------------------------------------------------------------
// Card wrapper with export support
// ---------------------------------------------------------------------------
function ChartCard({
  title, icon: Icon, children, actions,
}: {
  title: string
  icon: React.ElementType
  children: React.ReactNode
  actions?: React.ReactNode
}) {
  const ref = useRef<HTMLDivElement>(null)
  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3 }}
      ref={ref}
    >
      <Card className="p-6">
        <div className="flex items-center justify-between mb-5">
          <div className="flex items-center gap-2">
            <div className="p-1.5 rounded-lg bg-[var(--color-accent-muted)]">
              <Icon className="w-4 h-4 text-[var(--color-accent)]" />
            </div>
            <h3 className="text-base font-semibold text-[var(--color-text-primary)]">{title}</h3>
          </div>
          <div className="flex items-center gap-2">
            {actions}
            <ExportButton containerRef={ref} />
          </div>
        </div>
        {children}
      </Card>
    </motion.div>
  )
}

// ---------------------------------------------------------------------------
// Stat callout chip
// ---------------------------------------------------------------------------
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
    <div className={`px-4 py-3 rounded-xl border text-center ${colorMap[color]}`}>
      <p className="text-2xl font-bold">{value}</p>
      <p className="text-xs mt-0.5 opacity-80">{label}</p>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Date range helpers
// ---------------------------------------------------------------------------
const DATE_RANGE_LABELS: Record<DateRange, string> = {
  '7d': 'Last 7 days',
  '30d': 'Last 30 days',
  '90d': 'Last 90 days',
}

function getRangeStart(range: DateRange): Date {
  const days = range === '7d' ? 7 : range === '30d' ? 30 : 90
  return startOfDay(subDays(new Date(), days - 1))
}

// ---------------------------------------------------------------------------
// Section 1: Response Trends
// ---------------------------------------------------------------------------
function ResponseTrendsCard({ surveyId }: { surveyId?: number }) {
  const [range, setRange] = useState<DateRange>('30d')
  const { data, isLoading } = useResponsesOverTime(surveyId)

  const chartData = useMemo(() => {
    const rangeStart = getRangeStart(range)
    const rangeEnd = startOfDay(new Date())

    // Build a full day-by-day skeleton
    const allDays = eachDayOfInterval({ start: rangeStart, end: rangeEnd })
    const lookup = new Map<string, number>()
    ;(data ?? []).forEach((d) => {
      const key = format(parseISO(d.date), 'yyyy-MM-dd')
      lookup.set(key, d.count)
    })

    return allDays
      .filter((day) =>
        isWithinInterval(day, { start: rangeStart, end: rangeEnd })
      )
      .map((day) => {
        const key = format(day, 'yyyy-MM-dd')
        return {
          date: format(day, range === '90d' ? 'MMM d' : 'MMM d'),
          count: lookup.get(key) ?? 0,
        }
      })
  }, [data, range])

  const total = useMemo(() => chartData.reduce((s, d) => s + d.count, 0), [chartData])

  return (
    <ChartCard
      title="Responses Over Time"
      icon={TrendingUp}
      actions={
        <div className="flex gap-1">
          {(['7d', '30d', '90d'] as DateRange[]).map((r) => (
            <button
              key={r}
              onClick={() => setRange(r)}
              className={`text-xs px-2.5 py-1 rounded-md transition-colors ${
                range === r
                  ? 'bg-[var(--color-accent)] text-white'
                  : 'bg-[var(--color-bg-tertiary)] text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)] border border-[var(--color-border)]'
              }`}
            >
              {r}
            </button>
          ))}
        </div>
      }
    >
      <div className="flex items-center gap-4 mb-4">
        <StatChip label={`Responses (${DATE_RANGE_LABELS[range]})`} value={total} color="info" />
      </div>

      {isLoading ? (
        <ChartSkeleton />
      ) : chartData.every((d) => d.count === 0) ? (
        <ChartEmpty message="No responses in the selected date range" />
      ) : (
        <div style={{ height: 280 }}>
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={chartData} margin={{ top: 5, right: 10, left: -10, bottom: 0 }}>
              <defs>
                <linearGradient id="gradInfo" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="var(--color-info)" stopOpacity={0.25} />
                  <stop offset="95%" stopColor="var(--color-info)" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" vertical={false} />
              <XAxis dataKey="date" tick={AXIS_TICK} tickLine={false} axisLine={false} interval="preserveStartEnd" />
              <YAxis tick={AXIS_TICK} tickLine={false} axisLine={false} allowDecimals={false} />
              <Tooltip contentStyle={TOOLTIP_STYLE} cursor={{ stroke: 'var(--color-border)', strokeWidth: 1 }} />
              <Area
                type="monotone"
                dataKey="count"
                stroke="var(--color-info)"
                fill="url(#gradInfo)"
                strokeWidth={2}
                dot={false}
                name="Responses"
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}
    </ChartCard>
  )
}

// ---------------------------------------------------------------------------
// Section 2a: Fraud score histogram
// ---------------------------------------------------------------------------
function buildHistogram(allScores: number[]) {
  const BUCKETS = ['0–20', '20–40', '40–60', '60–80', '80–100']
  const counts = [0, 0, 0, 0, 0]
  allScores.forEach((s) => {
    const pct = s * 100
    const idx = Math.min(Math.floor(pct / 20), 4)
    counts[idx]++
  })
  return BUCKETS.map((label, i) => ({ label, count: counts[i] }))
}

function FraudHistogramCard({ data }: { data: FraudSummaryItem[] }) {
  const allScores = useMemo(() => data.flatMap((d) => d.scores), [data])
  const histogram = useMemo(() => buildHistogram(allScores), [allScores])

  const getHistColor = (label: string) => {
    if (label.startsWith('0') || label.startsWith('20')) return 'var(--color-accent)'
    if (label.startsWith('40') || label.startsWith('60')) return 'var(--color-warning)'
    return 'var(--color-danger)'
  }

  return (
    <ChartCard title="Suspicion Score Distribution" icon={ShieldAlert}>
      {allScores.length === 0 ? (
        <ChartEmpty message="No fraud scores computed yet. Run fraud detection first." />
      ) : (
        <>
          <div className="flex gap-3 mb-4 text-xs text-[var(--color-text-muted)]">
            <span className="flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-full bg-[var(--color-accent)] inline-block" />Low risk</span>
            <span className="flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-full bg-[var(--color-warning)] inline-block" />Medium</span>
            <span className="flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-full bg-[var(--color-danger)] inline-block" />High risk</span>
          </div>
          <div style={{ height: 240 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={histogram} margin={{ top: 5, right: 10, left: -10, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" vertical={false} />
                <XAxis dataKey="label" tick={AXIS_TICK} tickLine={false} axisLine={false} />
                <YAxis tick={AXIS_TICK} tickLine={false} axisLine={false} allowDecimals={false} />
                <Tooltip contentStyle={TOOLTIP_STYLE} cursor={{ fill: 'var(--color-bg-hover)' }} />
                <Bar dataKey="count" name="Responses" radius={[4, 4, 0, 0]}>
                  {histogram.map((entry, i) => (
                    <Cell key={i} fill={getHistColor(entry.label)} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </>
      )}
    </ChartCard>
  )
}

// ---------------------------------------------------------------------------
// Section 2b: Per-enumerator avg score bar chart + react-table
// ---------------------------------------------------------------------------
const colHelper = createColumnHelper<EnumeratorRow>()

const ENUMERATOR_COLUMNS = [
  colHelper.accessor('name', {
    header: 'Enumerator',
    cell: (info) => <span className="font-medium text-[var(--color-text-primary)]">{info.getValue()}</span>,
  }),
  colHelper.accessor('avgScore', {
    header: 'Avg Score',
    cell: (info) => {
      const v = info.getValue()
      const color = v < 0.3 ? 'var(--color-accent)' : v < 0.7 ? 'var(--color-warning)' : 'var(--color-danger)'
      return <span style={{ color }} className="font-mono font-semibold">{(v * 100).toFixed(1)}%</span>
    },
  }),
  colHelper.accessor('count', {
    header: 'Submissions',
    cell: (info) => info.getValue(),
  }),
  colHelper.accessor('flaggedCount', {
    header: 'High Risk (>70%)',
    cell: (info) => {
      const v = info.getValue()
      return v > 0
        ? <span className="text-[var(--color-danger)] font-semibold">{v}</span>
        : <span className="text-[var(--color-text-muted)]">0</span>
    },
  }),
]

function FraudEnumeratorCard({
  data, selectedEnumerator, onSelectEnumerator,
}: {
  data: FraudSummaryItem[]
  selectedEnumerator: string | null
  onSelectEnumerator: (name: string | null) => void
}) {
  const [sorting, setSorting] = useState<SortingState>([{ id: 'avgScore', desc: true }])

  const tableData = useMemo<EnumeratorRow[]>(() =>
    data.map((d) => ({
      name: d.enumerator_name,
      avgScore: d.scores.length > 0 ? d.scores.reduce((a, b) => a + b, 0) / d.scores.length : 0,
      count: d.scores.length,
      flaggedCount: d.scores.filter((s) => s > 0.7).length,
    })), [data])

  const table = useReactTable({
    data: tableData,
    columns: ENUMERATOR_COLUMNS,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  })

  const chartData = useMemo(() =>
    [...tableData].sort((a, b) => b.avgScore - a.avgScore), [tableData])

  const getBarColor = (score: number) => {
    if (score < 0.3) return 'var(--color-accent)'
    if (score < 0.7) return 'var(--color-warning)'
    return 'var(--color-danger)'
  }

  return (
    <ChartCard
      title="Avg Suspicion Score per Enumerator"
      icon={Users}
      actions={
        selectedEnumerator ? (
          <button
            onClick={() => onSelectEnumerator(null)}
            className="text-xs text-[var(--color-accent)] hover:underline"
          >
            Clear filter
          </button>
        ) : undefined
      }
    >
      {data.length === 0 ? (
        <ChartEmpty message="No fraud score data available yet." />
      ) : (
        <>
          {/* Bar chart */}
          <div style={{ height: 200 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={chartData.filter((d) => !selectedEnumerator || d.name === selectedEnumerator)}
                margin={{ top: 5, right: 10, left: -10, bottom: 0 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" vertical={false} />
                <XAxis dataKey="name" tick={AXIS_TICK} tickLine={false} axisLine={false} />
                <YAxis tick={AXIS_TICK} tickLine={false} axisLine={false} domain={[0, 1]} tickFormatter={(v) => `${(v * 100).toFixed(0)}%`} />
                <Tooltip
                  contentStyle={TOOLTIP_STYLE}
                  cursor={{ fill: 'var(--color-bg-hover)' }}
                  formatter={(v: unknown) => [`${typeof v === 'number' ? (v * 100).toFixed(1) : '0.0'}%`, 'Avg Suspicion Score']}
                />
                <ReferenceLine y={0.7} stroke="var(--color-danger)" strokeDasharray="4 2" strokeOpacity={0.5} />
                <Bar dataKey="avgScore" name="Avg Score" radius={[4, 4, 0, 0]}>
                  {chartData.map((entry, i) => (
                    <Cell key={i} fill={getBarColor(entry.avgScore)} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>

          {/* react-table */}
          <div className="mt-4 rounded-xl overflow-hidden border border-[var(--color-border)]">
            <table className="w-full text-sm">
              <thead className="bg-[var(--color-bg-tertiary)]">
                {table.getHeaderGroups().map((hg) => (
                  <tr key={hg.id}>
                    {hg.headers.map((header) => (
                      <th
                        key={header.id}
                        onClick={header.column.getToggleSortingHandler()}
                        className="px-4 py-2.5 text-left text-xs font-medium text-[var(--color-text-muted)] select-none cursor-pointer hover:text-[var(--color-text-primary)] transition-colors"
                      >
                        <span className="flex items-center gap-1">
                          {flexRender(header.column.columnDef.header, header.getContext())}
                          {header.column.getIsSorted() === 'asc' && <ChevronUp className="w-3 h-3" />}
                          {header.column.getIsSorted() === 'desc' && <ChevronDown className="w-3 h-3" />}
                        </span>
                      </th>
                    ))}
                  </tr>
                ))}
              </thead>
              <tbody>
                {table.getRowModel().rows.map((row) => {
                  const isSelected = selectedEnumerator === row.original.name
                  return (
                    <tr
                      key={row.id}
                      onClick={() => onSelectEnumerator(isSelected ? null : row.original.name)}
                      className={`cursor-pointer border-t border-[var(--color-border)] transition-colors ${
                        isSelected
                          ? 'bg-[var(--color-accent-muted)]'
                          : 'hover:bg-[var(--color-bg-hover)]'
                      }`}
                    >
                      {row.getVisibleCells().map((cell) => (
                        <td key={cell.id} className="px-4 py-3 text-[var(--color-text-secondary)]">
                          {flexRender(cell.column.columnDef.cell, cell.getContext())}
                        </td>
                      ))}
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>

          <p className="text-xs text-[var(--color-text-muted)] mt-2">
            Click a row to filter the chart above to that enumerator. Click again to clear.
          </p>
        </>
      )}
    </ChartCard>
  )
}

// ---------------------------------------------------------------------------
// Section 3: Answer Distribution
// ---------------------------------------------------------------------------
function AnswerDistributionCard({ surveyId }: { surveyId?: number }) {
  const { data: survey } = useSurvey(surveyId ?? 0)
  const [selectedQuestion, setSelectedQuestion] = useState<number | null>(null)

  const chartableQuestions = useMemo(
    () => (survey?.questions ?? []).filter((q) => q.type !== 'free_text'),
    [survey]
  )
  const freeTextCount = useMemo(
    () => (survey?.questions ?? []).filter((q) => q.type === 'free_text').length,
    [survey]
  )

  const activeQId = selectedQuestion ?? chartableQuestions[0]?.id ?? null

  const { data: distData, isLoading } = useAnswerDistribution(surveyId ?? 0, activeQId ?? 0)

  const activeQuestion = chartableQuestions.find((q) => q.id === activeQId)

  if (!surveyId) {
    return (
      <ChartCard title="Answer Distribution" icon={BarChart2}>
        <ChartEmpty message="Select a survey from the filter bar to view answer distributions." />
      </ChartCard>
    )
  }

  return (
    <ChartCard
      title="Answer Distribution"
      icon={BarChart2}
      actions={
        chartableQuestions.length > 0 ? (
          <select
            value={activeQId ?? ''}
            onChange={(e) => setSelectedQuestion(Number(e.target.value))}
            className="text-xs bg-[var(--color-bg-tertiary)] border border-[var(--color-border)] rounded-lg px-2.5 py-1.5 text-[var(--color-text-primary)] outline-none max-w-[200px] truncate"
          >
            {chartableQuestions.map((q) => (
              <option key={q.id} value={q.id}>
                Q{q.order}: {q.text.substring(0, 40)}{q.text.length > 40 ? '…' : ''}
              </option>
            ))}
          </select>
        ) : undefined
      }
    >
      {freeTextCount > 0 && (
        <div className="flex items-center gap-2 mb-3 p-2.5 rounded-lg bg-[var(--color-bg-tertiary)] border border-[var(--color-border)]">
          <MessageSquare className="w-3.5 h-3.5 text-[var(--color-text-muted)] flex-shrink-0" />
          <p className="text-xs text-[var(--color-text-muted)]">
            {freeTextCount} free-text question{freeTextCount > 1 ? 's' : ''} not shown (no frequency chart for open-ended responses)
          </p>
        </div>
      )}

      {!activeQId || chartableQuestions.length === 0 ? (
        <ChartEmpty message="No single/multi-select questions found in this survey." />
      ) : isLoading ? (
        <ChartSkeleton />
      ) : !distData || distData.length === 0 ? (
        <ChartEmpty message="No answers recorded for this question yet." />
      ) : (
        <>
          {activeQuestion && (
            <p className="text-xs text-[var(--color-text-muted)] mb-3 line-clamp-2">{activeQuestion.text}</p>
          )}
          <div style={{ height: 280 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={distData}
                layout="vertical"
                margin={{ top: 5, right: 30, left: 10, bottom: 5 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" horizontal={false} />
                <XAxis type="number" tick={AXIS_TICK} tickLine={false} axisLine={false} allowDecimals={false} />
                <YAxis
                  dataKey="value"
                  type="category"
                  tick={AXIS_TICK}
                  tickLine={false}
                  axisLine={false}
                  width={130}
                  tickFormatter={(v: string) => (v.length > 18 ? v.slice(0, 18) + '…' : v)}
                />
                <Tooltip contentStyle={TOOLTIP_STYLE} cursor={{ fill: 'var(--color-bg-hover)' }} />
                <Bar dataKey="count" fill="var(--color-accent)" radius={[0, 4, 4, 0]} barSize={20} name="Responses" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </>
      )}
    </ChartCard>
  )
}

// ---------------------------------------------------------------------------
// Section 4: k-Anonymity metrics
// ---------------------------------------------------------------------------
function KAnonymityCard({ surveyId }: { surveyId?: number }) {
  const { data: runs, isLoading: runsLoading } = useSurveyAnonymizationRuns(surveyId ?? 0)

  const latestCompleted = useMemo(
    () => (runs ?? []).filter((r) => r.status === 'completed').sort((a, b) => b.id - a.id)[0] ?? null,
    [runs]
  )

  const { data: results, isLoading: resultsLoading } = useAnonymizationResults(
    latestCompleted?.id ?? null, 1
  )

  // Compute group size distribution from equivalence_class_key occurrences
  const { groupSizeDist, belowK, totalRecords, redactionFailed } = useMemo(() => {
    if (!results || !latestCompleted) {
      return { groupSizeDist: [], belowK: 0, totalRecords: 0, redactionFailed: 0 }
    }
    const k = latestCompleted.k_threshold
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
  }, [results, latestCompleted])

  if (!surveyId) {
    return (
      <ChartCard title="k-Anonymity Metrics" icon={Lock}>
        <ChartEmpty message="Select a survey to view anonymization metrics." />
      </ChartCard>
    )
  }

  return (
    <ChartCard title="k-Anonymity Metrics" icon={Lock}>
      {runsLoading ? (
        <ChartSkeleton />
      ) : !latestCompleted ? (
        <ChartEmpty message="No completed anonymization run found for this survey. Run the anonymization pipeline first." />
      ) : resultsLoading ? (
        <ChartSkeleton />
      ) : (
        <>
          {/* Stat chips row */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-5">
            <StatChip label="k Threshold" value={latestCompleted.k_threshold} color="accent" />
            <StatChip label="Total Records" value={totalRecords} color="info" />
            <StatChip
              label="Groups Below k"
              value={belowK}
              color={belowK === 0 ? 'accent' : 'danger'}
            />
            <StatChip
              label="Redaction Failures"
              value={redactionFailed}
              color={redactionFailed === 0 ? 'accent' : 'warning'}
            />
          </div>

          {belowK > 0 && (
            <div className="flex items-start gap-2 mb-4 p-3 rounded-xl bg-[var(--color-danger-muted)] border border-[var(--color-danger)]/30">
              <AlertTriangle className="w-4 h-4 text-[var(--color-danger)] flex-shrink-0 mt-0.5" />
              <p className="text-xs text-[var(--color-danger)]">
                <strong>{belowK} equivalence class{belowK > 1 ? 'es' : ''}</strong> have fewer than k={latestCompleted.k_threshold} records. These groups may have been suppressed in the output.
              </p>
            </div>
          )}

          {groupSizeDist.length === 0 ? (
            <ChartEmpty message="No group data in this page of results. Increase page size or check run results." />
          ) : (
            <div style={{ height: 220 }}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={groupSizeDist} margin={{ top: 5, right: 10, left: -10, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" vertical={false} />
                  <XAxis dataKey="size" tick={AXIS_TICK} tickLine={false} axisLine={false} label={{ value: 'Group Size', position: 'insideBottom', offset: -2, fill: 'var(--color-text-muted)', fontSize: 11 }} />
                  <YAxis tick={AXIS_TICK} tickLine={false} axisLine={false} allowDecimals={false} />
                  <Tooltip
                    contentStyle={TOOLTIP_STYLE}
                    cursor={{ fill: 'var(--color-bg-hover)' }}
                    formatter={(v: unknown, _name: unknown, entry: any) => {
                      const num = typeof v === 'number' ? v : 0
                      return [
                        `${num} group${num !== 1 ? 's' : ''} ${entry?.payload?.belowK ? '⚠ below k' : ''}`,
                        'Equivalence classes',
                      ]
                    }}
                  />
                  <ReferenceLine x={String(latestCompleted.k_threshold)} stroke="var(--color-warning)" strokeDasharray="4 2" strokeOpacity={0.7} />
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
          <p className="text-xs text-[var(--color-text-muted)] mt-2">
            Run #{latestCompleted.id} · k={latestCompleted.k_threshold}
            {latestCompleted.l_diversity_threshold ? ` · l=${latestCompleted.l_diversity_threshold}` : ''}
            {' · '}showing first 50 records. Dashed line = k threshold.
          </p>
        </>
      )}
    </ChartCard>
  )
}

// ---------------------------------------------------------------------------
// Main dashboard
// ---------------------------------------------------------------------------
function AnalyticsDashboard() {
  const [selectedSurvey, setSelectedSurvey] = useState<string>('')
  const [selectedEnumerator, setSelectedEnumerator] = useState<string | null>(null)

  const { data: surveys, isLoading: surveysLoading } = useSurveys()
  const { data: fraudSummary, isLoading: fraudLoading } = useFraudSummary()

  const surveyId = selectedSurvey ? parseInt(selectedSurvey) : undefined

  return (
    <>
      <Header title="Analytics">
        <div className="flex items-center gap-2">
          <Calendar className="w-4 h-4 text-[var(--color-text-muted)]" />
          <select
            value={selectedSurvey}
            onChange={(e) => {
              setSelectedSurvey(e.target.value)
              setSelectedEnumerator(null)
            }}
            disabled={surveysLoading}
            className="bg-[var(--color-bg-tertiary)] border border-[var(--color-border)] rounded-lg px-3 py-1.5 text-sm text-[var(--color-text-primary)] outline-none focus:border-[var(--color-accent)] transition-colors disabled:opacity-50"
          >
            <option value="">All Surveys</option>
            {surveys?.map((s) => (
              <option key={s.id} value={s.id}>{s.title}</option>
            ))}
          </select>
        </div>
      </Header>

      <PageContainer>
        <div className="space-y-6">

          {/* Row 1: Response Trends (full width) */}
          <ResponseTrendsCard surveyId={surveyId} />

          {/* Row 2: Fraud distribution + per-enumerator */}
          <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
            {fraudLoading ? (
              <Card className="p-6"><ChartSkeleton /></Card>
            ) : (
              <FraudHistogramCard data={fraudSummary ?? []} />
            )}

            {fraudLoading ? (
              <Card className="p-6"><ChartSkeleton /></Card>
            ) : (
              <FraudEnumeratorCard
                data={fraudSummary ?? []}
                selectedEnumerator={selectedEnumerator}
                onSelectEnumerator={setSelectedEnumerator}
              />
            )}
          </div>

          {/* Row 3: Answer Distribution + k-Anonymity side by side */}
          <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
            <AnswerDistributionCard surveyId={surveyId} />
            <KAnonymityCard surveyId={surveyId} />
          </div>

        </div>
      </PageContainer>
    </>
  )
}
