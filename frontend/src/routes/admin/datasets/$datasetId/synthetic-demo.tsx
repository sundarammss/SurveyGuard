import { createFileRoute } from '@tanstack/react-router'
import { useState, useRef, useCallback } from 'react'
import { motion, AnimatePresence } from 'motion/react'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, Legend,
} from 'recharts'
import { toPng } from 'html-to-image'
import {
  Sliders, Play, Download, AlertTriangle, Info,
  RefreshCw, ShieldOff, BarChart2, Lock,
} from 'lucide-react'

import { Header } from '@/components/layout/Header'
import { PageContainer } from '@/components/layout/PageContainer'
import { Card } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { useDataset, useSyntheticDemo } from '@/lib/queries'
import type { SyntheticDemoColumn } from '@/lib/schemas'

export const Route = createFileRoute('/admin/datasets/$datasetId/synthetic-demo')({
  component: SyntheticDemoPage,
})

// ---------------------------------------------------------------------------
// Constants
// ---------------------------------------------------------------------------
const REAL_COLOR = 'var(--color-info)'
const NOISED_COLOR = 'var(--color-accent)'

const TOOLTIP_STYLE = {
  backgroundColor: 'var(--color-bg-secondary)',
  border: '1px solid var(--color-border)',
  borderRadius: '8px',
  color: 'var(--color-text-primary)',
  fontSize: '12px',
}

const AXIS_TICK = { fill: 'var(--color-text-secondary)', fontSize: 11 }

// ---------------------------------------------------------------------------
// Epsilon labelling
// ---------------------------------------------------------------------------
function epsilonLabel(eps: number): string {
  if (eps < 0.5) return 'Very strong privacy (very noisy)'
  if (eps < 1.5) return 'Strong privacy'
  if (eps < 3.0) return 'Moderate privacy'
  if (eps < 5.0) return 'Mild privacy'
  return 'Weak privacy (close to real distribution)'
}

// ---------------------------------------------------------------------------
// Export button
// ---------------------------------------------------------------------------
function ExportButton({ containerRef }: { containerRef: React.RefObject<HTMLDivElement | null> }) {
  const [busy, setBusy] = useState(false)
  const handle = useCallback(async () => {
    if (!containerRef.current || busy) return
    setBusy(true)
    try {
      const url = await toPng(containerRef.current, { cacheBust: true })
      const a = document.createElement('a')
      a.download = `dp-chart-${Date.now()}.png`
      a.href = url
      a.click()
    } finally {
      setBusy(false)
    }
  }, [containerRef, busy])
  return (
    <button
      onClick={handle}
      disabled={busy}
      title="Export as PNG"
      className="flex items-center gap-1.5 text-xs text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)] bg-[var(--color-bg-tertiary)] border border-[var(--color-border)] px-2.5 py-1.5 rounded-lg transition-colors disabled:opacity-50"
    >
      {busy ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Download className="w-3.5 h-3.5" />}
      PNG
    </button>
  )
}

// ---------------------------------------------------------------------------
// Single column chart card
// ---------------------------------------------------------------------------
function ColumnChart({ col }: { col: SyntheticDemoColumn }) {
  const ref = useRef<HTMLDivElement>(null)

  const chartData = col.is_numeric
    ? (col.bins ?? []).map((bin, i) => ({
        label: bin,
        Real: (col.real_counts ?? [])[i] ?? 0,
        Noised: (col.noised_counts ?? [])[i] ?? 0,
      }))
    : (col.categories ?? []).map((cat, i) => ({
        label: cat.length > 14 ? cat.slice(0, 14) + '…' : cat,
        Real: (col.real_counts ?? [])[i] ?? 0,
        Noised: (col.noised_counts ?? [])[i] ?? 0,
      }))

  return (
    <motion.div
      ref={ref}
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.25 }}
    >
      <Card className="p-5">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2">
            <div className={`p-1.5 rounded-lg ${col.is_numeric ? 'bg-[var(--color-info-muted)]' : 'bg-[var(--color-accent-muted)]'}`}>
              <BarChart2 className={`w-4 h-4 ${col.is_numeric ? 'text-[var(--color-info)]' : 'text-[var(--color-accent)]'}`} />
            </div>
            <div>
              <h4 className="text-sm font-semibold text-[var(--color-text-primary)]">{col.column_name}</h4>
              <span className="text-xs text-[var(--color-text-muted)]">
                {col.is_numeric ? 'Numeric · Laplace noise (OpenDP)' : 'Categorical · k-Randomized Response (OpenDP)'}
              </span>
            </div>
          </div>
          <ExportButton containerRef={ref} />
        </div>

        {chartData.length === 0 ? (
          <div className="h-48 flex items-center justify-center text-[var(--color-text-muted)] text-sm">
            No data for this column
          </div>
        ) : (
          <div style={{ height: 220 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} margin={{ top: 5, right: 10, left: -10, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" vertical={false} />
                <XAxis
                  dataKey="label"
                  tick={AXIS_TICK}
                  tickLine={false}
                  axisLine={false}
                  interval={0}
                  angle={col.is_numeric ? 0 : -20}
                  textAnchor={col.is_numeric ? 'middle' : 'end'}
                  height={col.is_numeric ? 30 : 50}
                />
                <YAxis tick={AXIS_TICK} tickLine={false} axisLine={false} allowDecimals={false} />
                <Tooltip contentStyle={TOOLTIP_STYLE} cursor={{ fill: 'var(--color-bg-hover)' }} />
                <Legend
                  wrapperStyle={{ fontSize: '11px', color: 'var(--color-text-secondary)' }}
                />
                <Bar dataKey="Real" fill={REAL_COLOR} radius={[3, 3, 0, 0]} maxBarSize={40} />
                <Bar dataKey="Noised" fill={NOISED_COLOR} radius={[3, 3, 0, 0]} maxBarSize={40} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </Card>
    </motion.div>
  )
}

// ---------------------------------------------------------------------------
// Main page
// ---------------------------------------------------------------------------
function SyntheticDemoPage() {
  const { datasetId } = Route.useParams()
  const id = parseInt(datasetId)

  const { data: dataset, isLoading: datasetLoading } = useDataset(id)
  const { mutate: runDemo, data: result, isPending, error, reset } = useSyntheticDemo(id)

  const [epsilon, setEpsilon] = useState(1.0)

  const handleGenerate = () => {
    reset()
    runDemo(epsilon)
  }

  if (datasetLoading) {
    return (
      <>
        <Header title="Synthetic Demo" />
        <PageContainer>
          <div className="flex justify-center py-20"><LoadingSpinner /></div>
        </PageContainer>
      </>
    )
  }

  const errorMessage = error
    ? (() => {
        const e = error as { message?: string; detail?: string }
        return e?.detail ?? e?.message ?? 'An unexpected error occurred.'
      })()
    : null

  return (
    <>
      <Header title={`Synthetic Demo — ${dataset?.filename ?? `Dataset #${id}`}`} />
      <PageContainer>
        <div className="space-y-6 max-w-6xl mx-auto">

          {/* ── Disclaimer banner ── */}
          <motion.div
            initial={{ opacity: 0, y: -8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.3 }}
            className="flex items-start gap-3 p-4 rounded-xl bg-[var(--color-warning-muted)] border border-[var(--color-warning)]/40"
          >
            <AlertTriangle className="w-5 h-5 text-[var(--color-warning)] flex-shrink-0 mt-0.5" />
            <div className="text-sm text-[var(--color-warning)] leading-relaxed">
              <strong>Important limitation:</strong> This demo perturbs each column <em>independently</em> using OpenDP's Laplace and Randomized Response mechanisms. <strong>Cross-column relationships are not preserved</strong> — for example, if your dataset has both Age and Income, the joint distribution (age vs. income correlation) will be destroyed. This is a <em>distribution-shape preview only</em>, not full synthetic data generation. Use this to verify that individual column shapes are preserved before publishing, not as a substitute for a full synthetic data pipeline.
            </div>
          </motion.div>

          {/* ── Controls card ── */}
          <Card className="p-6">
            <div className="flex items-center gap-2 mb-5">
              <div className="p-1.5 rounded-lg bg-[var(--color-accent-muted)]">
                <Lock className="w-4 h-4 text-[var(--color-accent)]" />
              </div>
              <h3 className="text-base font-semibold">Privacy Budget (ε)</h3>
            </div>

            <div className="space-y-4">
              {/* Epsilon slider */}
              <div>
                <div className="flex items-center justify-between mb-2">
                  <label className="text-sm text-[var(--color-text-secondary)]" htmlFor="epsilon-slider">
                    ε = <span className="font-mono font-bold text-[var(--color-text-primary)]">{epsilon.toFixed(1)}</span>
                  </label>
                  <span className="text-xs text-[var(--color-text-muted)]">{epsilonLabel(epsilon)}</span>
                </div>

                <input
                  id="epsilon-slider"
                  type="range"
                  min="0.1"
                  max="5.0"
                  step="0.1"
                  value={epsilon}
                  onChange={(e) => setEpsilon(parseFloat(e.target.value))}
                  className="w-full accent-[var(--color-accent)] h-2 rounded-full cursor-pointer"
                />

                <div className="flex justify-between text-xs text-[var(--color-text-muted)] mt-1">
                  <span>← More private (more noise)</span>
                  <span>Less private (closer to real) →</span>
                </div>
              </div>

              {/* Info row */}
              <div className="flex items-start gap-2 p-3 rounded-lg bg-[var(--color-bg-tertiary)] border border-[var(--color-border)]">
                <Info className="w-4 h-4 text-[var(--color-text-muted)] flex-shrink-0 mt-0.5" />
                <p className="text-xs text-[var(--color-text-muted)] leading-relaxed">
                  <strong>Numeric columns</strong> use OpenDP's discrete Laplace mechanism (scale = sensitivity/ε).
                  <strong> Categorical columns</strong> use k-Randomized Response — P(keep) = e^ε / (e^ε + k − 1).
                  Smaller ε = stronger formal ε-differential privacy guarantee; larger ε = less perturbation.
                </p>
              </div>

              {/* Mapping status */}
              {dataset?.status === 'pending_mapping' && (
                <div className="flex items-center gap-2 p-3 rounded-lg bg-[var(--color-danger-muted)] border border-[var(--color-danger)]/30">
                  <ShieldOff className="w-4 h-4 text-[var(--color-danger)]" />
                  <p className="text-xs text-[var(--color-danger)]">
                    This dataset has no column mapping yet. Please complete the column role mapping on the Datasets page first.
                  </p>
                </div>
              )}

              <Button
                onClick={handleGenerate}
                loading={isPending}
                disabled={isPending || dataset?.status === 'pending_mapping' || dataset?.status === 'purged'}
                className="gap-2"
              >
                <Play className="w-4 h-4" />
                Generate Comparison
              </Button>
            </div>
          </Card>

          {/* ── Loading ── */}
          {isPending && (
            <div className="flex flex-col items-center gap-3 py-16 text-[var(--color-text-muted)]">
              <RefreshCw className="w-8 h-8 animate-spin text-[var(--color-accent)]" />
              <p className="text-sm">Applying ε-differential privacy noise to all columns…</p>
            </div>
          )}

          {/* ── Error ── */}
          <AnimatePresence>
            {errorMessage && !isPending && (
              <motion.div
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0 }}
                className="flex items-start gap-3 p-4 rounded-xl bg-[var(--color-danger-muted)] border border-[var(--color-danger)]/40"
              >
                <AlertTriangle className="w-5 h-5 text-[var(--color-danger)] flex-shrink-0 mt-0.5" />
                <div>
                  <p className="text-sm font-medium text-[var(--color-danger)]">Generation failed</p>
                  <p className="text-xs text-[var(--color-danger)] mt-0.5 opacity-80">{errorMessage}</p>
                </div>
              </motion.div>
            )}
          </AnimatePresence>

          {/* ── Results ── */}
          <AnimatePresence>
            {result && !isPending && (
              <motion.div
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                className="space-y-4"
              >
                {/* Summary row */}
                <div className="flex flex-wrap gap-3">
                  <div className="px-4 py-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-bg-secondary)] text-center">
                    <p className="text-xl font-bold text-[var(--color-info)]">{result.total_rows.toLocaleString()}</p>
                    <p className="text-xs text-[var(--color-text-muted)] mt-0.5">Total rows</p>
                  </div>
                  <div className="px-4 py-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-bg-secondary)] text-center">
                    <p className="text-xl font-bold text-[var(--color-accent)]">{result.columns.length}</p>
                    <p className="text-xs text-[var(--color-text-muted)] mt-0.5">Columns charted</p>
                  </div>
                  <div className="px-4 py-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-bg-secondary)] text-center">
                    <p className="text-xl font-bold text-[var(--color-danger)]">{result.dropped_columns.length}</p>
                    <p className="text-xs text-[var(--color-text-muted)] mt-0.5">Dropped (direct ID)</p>
                  </div>
                  <div className="px-4 py-2.5 rounded-xl border border-[var(--color-border)] bg-[var(--color-bg-secondary)] text-center">
                    <p className="text-xl font-bold font-mono text-[var(--color-text-primary)]">ε={epsilon.toFixed(1)}</p>
                    <p className="text-xs text-[var(--color-text-muted)] mt-0.5">Privacy budget</p>
                  </div>
                </div>

                {/* Legend */}
                <div className="flex items-center gap-4 text-xs text-[var(--color-text-muted)]">
                  <span className="flex items-center gap-1.5">
                    <span className="w-3 h-3 rounded-sm inline-block" style={{ background: REAL_COLOR }} />
                    Real distribution
                  </span>
                  <span className="flex items-center gap-1.5">
                    <span className="w-3 h-3 rounded-sm inline-block" style={{ background: NOISED_COLOR }} />
                    DP-noised distribution (ε={epsilon.toFixed(1)})
                  </span>
                </div>

                {/* Dropped/passthrough info */}
                {result.dropped_columns.length > 0 && (
                  <div className="p-3 rounded-lg bg-[var(--color-bg-tertiary)] border border-[var(--color-border)]">
                    <p className="text-xs text-[var(--color-text-muted)]">
                      <strong>Dropped columns</strong> (direct identifiers — never included in output):{' '}
                      {result.dropped_columns.join(', ')}
                    </p>
                    {result.passthrough_columns.length > 0 && (
                      <p className="text-xs text-[var(--color-text-muted)] mt-1">
                        <strong>Passed through unchanged</strong> (free text, GPS, dates):{' '}
                        {result.passthrough_columns.join(', ')}
                      </p>
                    )}
                  </div>
                )}

                {/* Charts grid */}
                <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
                  {result.columns.map((col) => (
                    <ColumnChart key={col.column_name} col={col} />
                  ))}
                </div>

                {/* Scrollable legend of Sliders icon */}
                <p className="text-xs text-center text-[var(--color-text-muted)] pt-2">
                  <Sliders className="w-3 h-3 inline mr-1" />
                  Adjust ε and click "Generate Comparison" again to see how the privacy budget affects the distribution shape.
                </p>
              </motion.div>
            )}
          </AnimatePresence>

        </div>
      </PageContainer>
    </>
  )
}
