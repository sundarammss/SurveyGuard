import { createFileRoute, Link } from '@tanstack/react-router'
import { useState, useRef, useMemo } from 'react'
import {
  BarChart, Bar, XAxis, YAxis,
  CartesianGrid, Tooltip, ResponsiveContainer, Cell, ReferenceLine,
} from 'recharts'
import {
  useReactTable, getCoreRowModel, getSortedRowModel,
  flexRender, createColumnHelper,
} from '@tanstack/react-table'
import type { SortingState } from '@tanstack/react-table'
import {
  ShieldAlert, Users, ChevronUp, ChevronDown, BarChart2,
} from 'lucide-react'

import { Header } from '@/components/layout/Header'
import { PageContainer } from '@/components/layout/PageContainer'
import { Card } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { Table } from '@/components/ui/Table'
import { StatusBadge } from '@/components/ui/StatusBadge'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { ExportPngButton } from '@/components/ui/ExportPngButton'

import { useSurveys, useFraudScores, useTriggerScoring, useFraudSummary } from '@/lib/queries'
import type { FraudSummaryItem } from '@/lib/schemas'

export const Route = createFileRoute('/admin/fraud/')({
  component: FraudDashboard,
})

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

function ChartEmpty({ message }: { message: string }) {
  return (
    <div
      className="flex flex-col items-center justify-center gap-2 border border-dashed border-[var(--color-border)] rounded-xl text-[var(--color-text-muted)] px-6 text-center"
      style={{ height: 240 }}
    >
      <BarChart2 className="w-8 h-8 opacity-30" />
      <p className="text-sm">{message}</p>
    </div>
  )
}

function ChartCard({
  title, icon: Icon, children, actions, containerRef,
}: {
  title: string
  icon: React.ElementType
  children: React.ReactNode
  actions?: React.ReactNode
  containerRef?: React.RefObject<HTMLDivElement | null>
}) {
  return (
    <Card className="p-6" >
      <div className="flex flex-wrap items-center justify-between gap-3 mb-5">
        <div className="flex items-center gap-2">
          <div className="p-1.5 rounded-lg bg-[var(--color-accent-muted)]">
            <Icon className="w-4 h-4 text-[var(--color-accent)]" />
          </div>
          <h3 className="text-base font-semibold text-[var(--color-text-primary)] whitespace-nowrap">{title}</h3>
        </div>
        <div className="flex items-center gap-2">
          {actions}
          {containerRef && <ExportPngButton targetRef={containerRef} />}
        </div>
      </div>
      <div ref={containerRef}>{children}</div>
    </Card>
  )
}

// ---------------------------------------------------------------------------
// Suspicion score histogram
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

function SuspicionScoreDistributionCard({ data }: { data: FraudSummaryItem[] }) {
  const ref = useRef<HTMLDivElement>(null)
  const allScores = useMemo(() => data.flatMap((d) => d.scores), [data])
  const histogram = useMemo(() => buildHistogram(allScores), [allScores])

  const getHistColor = (label: string) => {
    if (label.startsWith('0') || label.startsWith('20')) return 'var(--color-accent)'
    if (label.startsWith('40') || label.startsWith('60')) return 'var(--color-warning)'
    return 'var(--color-danger)'
  }

  return (
    <ChartCard title="Suspicion Score Distribution" icon={ShieldAlert} containerRef={ref}>
      {allScores.length === 0 ? (
        <ChartEmpty message="No fraud scores computed yet. Run fraud detection first." />
      ) : (
        <>
          <div className="flex flex-wrap gap-3 mb-4 text-xs text-[var(--color-text-muted)]">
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
// Per-enumerator average score (bar chart + sortable table, click to filter)
// ---------------------------------------------------------------------------
interface EnumeratorRow {
  name: string
  avgScore: number
  count: number
  flaggedCount: number
}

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
  const ref = useRef<HTMLDivElement>(null)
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
      containerRef={ref}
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

function FraudDashboard() {
  const [selectedSurvey, setSelectedSurvey] = useState<string>('')
  const [selectedEnumerator, setSelectedEnumerator] = useState<string | null>(null)

  const { data: surveys } = useSurveys()
  const { data: summary, isLoading: fraudLoading } = useFraudSummary()

  // Convert selectedSurvey to number or undefined
  const surveyId = selectedSurvey ? parseInt(selectedSurvey) : undefined
  const { data: scores, isLoading } = useFraudScores({ survey_id: surveyId })

  const { mutate: triggerScoring, isPending: isScoring } = useTriggerScoring(surveyId || 0)

  return (
    <>
      <Header kicker="Integrity" title="Fraud Detection">
        <div className="flex items-center space-x-4">
          <select
            className="bg-[var(--color-bg-tertiary)] border border-[var(--color-border)] rounded-lg px-3 py-1.5 text-sm outline-none"
            value={selectedSurvey}
            onChange={(e) => {
              setSelectedSurvey(e.target.value)
              setSelectedEnumerator(null)
            }}
          >
            <option value="">All Surveys</option>
            {surveys?.map(s => (
              <option key={s.id} value={s.id}>{s.title}</option>
            ))}
          </select>
          <Button
            size="sm"
            onClick={() => triggerScoring()}
            disabled={!surveyId}
            loading={isScoring}
          >
            Run Scoring
          </Button>
        </div>
      </Header>

      <PageContainer>
        <div className="space-y-6">
          {/* Row 1: suspicion distribution + per-enumerator breakdown */}
          <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
            {fraudLoading ? (
              <Card className="p-6"><div className="h-[280px] rounded-xl bg-[var(--color-bg-tertiary)] animate-pulse" /></Card>
            ) : (
              <SuspicionScoreDistributionCard data={summary ?? []} />
            )}

            {fraudLoading ? (
              <Card className="p-6"><div className="h-[280px] rounded-xl bg-[var(--color-bg-tertiary)] animate-pulse" /></Card>
            ) : (
              <FraudEnumeratorCard
                data={summary ?? []}
                selectedEnumerator={selectedEnumerator}
                onSelectEnumerator={setSelectedEnumerator}
              />
            )}
          </div>

          <Card className="p-6">
            <h3 className="text-lg font-semibold mb-4">Flagged Responses</h3>
            {isLoading ? (
              <div className="flex justify-center py-10"><LoadingSpinner /></div>
            ) : (
              <Table
                keyExtractor={(item) => item.id}
                columns={[
                  { key: 'enumerator', header: 'Enumerator' },
                  { key: 'survey', header: 'Survey' },
                  { key: 'score', header: 'Score' },
                  { key: 'status', header: 'Status' },
                  { key: 'actions', header: '' }
                ]}
                data={(scores || []).map(s => ({
                  id: s.id,
                  enumerator: s.enumerator_name || 'Unknown',
                  survey: s.survey_title || 'Unknown',
                  score: (
                    <div className="flex items-center space-x-2">
                      <span className="font-mono text-sm">{s.score.toFixed(2)}</span>
                      <div className="w-16 h-2 rounded-full bg-[var(--color-bg-secondary)] overflow-hidden">
                        <div
                          className="h-full rounded-full"
                          style={{
                            width: `${s.score * 100}%`,
                            backgroundColor: s.score < 0.3 ? 'var(--color-accent)' : s.score < 0.7 ? 'var(--color-warning)' : 'var(--color-danger)'
                          }}
                        />
                      </div>
                    </div>
                  ),
                  status: <StatusBadge status={s.status} />,
                  actions: (
                    <Link to="/admin/fraud/$scoreId" params={{ scoreId: s.id.toString() }}>
                      <Button variant="ghost" size="sm">Review</Button>
                    </Link>
                  )
                }))}
              />
            )}
          </Card>
        </div>
      </PageContainer>
    </>
  )
}
