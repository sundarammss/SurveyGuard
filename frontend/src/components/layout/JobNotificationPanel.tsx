import { useState, useRef, useEffect } from 'react'
import { Link } from '@tanstack/react-router'
import {
  Activity,
  Database,
  Clock,
  CheckCircle2,
  XCircle,
  Loader2,
  ChevronRight,
  RefreshCw,
} from 'lucide-react'
import { useAllAnonymizationRuns, useRedisQueueInspector } from '@/lib/queries'
import { motion, AnimatePresence } from 'motion/react'

export function JobNotificationPanel() {
  const [isOpen, setIsOpen] = useState(false)
  const [activeTab, setActiveTab] = useState<'jobs' | 'redis'>('jobs')
  const panelRef = useRef<HTMLDivElement>(null)

  const { data: runs } = useAllAnonymizationRuns()
  const { data: redisInfo, refetch: refetchRedis } = useRedisQueueInspector()

  const activeRuns = (runs || []).filter(
    (r) => r.status === 'queued' || r.status === 'running'
  )

  // Close when clicking outside
  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (panelRef.current && !panelRef.current.contains(event.target as Node)) {
        setIsOpen(false)
      }
    }
    document.addEventListener('mousedown', handleClickOutside)
    return () => document.removeEventListener('mousedown', handleClickOutside)
  }, [])

  return (
    <div className="relative" ref={panelRef}>
      {/* Trigger Button */}
      <button
        onClick={() => setIsOpen(!isOpen)}
        className="relative p-2 rounded-lg bg-[var(--color-bg-tertiary)] border border-[var(--color-border)] text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] hover:bg-[var(--color-bg-hover)] transition-colors"
        title="Anonymization Jobs & Redis Status"
      >
        <Activity className="w-5 h-5" />
        {activeRuns.length > 0 && (
          <span className="absolute -top-1 -right-1 flex h-4 w-4 items-center justify-center rounded-full bg-[var(--color-accent)] text-[10px] font-bold text-white animate-pulse">
            {activeRuns.length}
          </span>
        )}
      </button>

      {/* Popover Panel */}
      <AnimatePresence>
        {isOpen && (
          <motion.div
            initial={{ opacity: 0, y: 10, scale: 0.95 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 10, scale: 0.95 }}
            transition={{ duration: 0.15 }}
            className="absolute right-0 mt-2 w-96 rounded-xl border border-[var(--color-border)] bg-[var(--color-bg-secondary)] shadow-2xl z-50 overflow-hidden"
          >
            {/* Header / Tabs */}
            <div className="flex items-center justify-between border-b border-[var(--color-border)] px-4 py-3 bg-[var(--color-bg-primary)]">
              <div className="flex space-x-2">
                <button
                  onClick={() => setActiveTab('jobs')}
                  className={`text-xs font-semibold px-2.5 py-1 rounded-md transition-colors ${
                    activeTab === 'jobs'
                      ? 'bg-[var(--color-accent-muted)] text-[var(--color-accent)]'
                      : 'text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]'
                  }`}
                >
                  Jobs ({runs?.length || 0})
                </button>
                <button
                  onClick={() => setActiveTab('redis')}
                  className={`text-xs font-semibold px-2.5 py-1 rounded-md transition-colors ${
                    activeTab === 'redis'
                      ? 'bg-[var(--color-accent-muted)] text-[var(--color-accent)]'
                      : 'text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]'
                  }`}
                >
                  Redis Queue
                </button>
              </div>

              {activeTab === 'redis' && (
                <button
                  onClick={() => refetchRedis()}
                  className="text-xs text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)] transition-colors p-1"
                  title="Refresh Redis Queue"
                >
                  <RefreshCw className="w-3.5 h-3.5" />
                </button>
              )}
            </div>

            {/* Jobs Tab Content */}
            {activeTab === 'jobs' && (
              <div className="max-h-80 overflow-y-auto divide-y divide-[var(--color-border)]">
                {(!runs || runs.length === 0) ? (
                  <div className="p-6 text-center text-xs text-[var(--color-text-muted)]">
                    No anonymization jobs executed yet.
                  </div>
                ) : (
                  runs.map((run) => (
                    <div
                      key={run.id}
                      className="p-3.5 hover:bg-[var(--color-bg-hover)] transition-colors flex items-center justify-between"
                    >
                      <div className="flex-1 min-w-0 pr-3">
                        <div className="flex items-center space-x-2">
                          <span className="text-xs font-mono font-bold text-[var(--color-text-primary)]">
                            Run #{run.id}
                          </span>
                          <span className="text-[10px] text-[var(--color-text-muted)]">
                            {run.source_type === 'uploaded_dataset'
                              ? `Dataset #${run.dataset_id ?? '?'}`
                              : `Survey #${run.survey_id ?? '?'}`}
                          </span>
                          <JobStatusIcon status={run.status} />
                        </div>

                        {run.status === 'running' && (
                          <div className="mt-2 space-y-1">
                            <div className="w-full h-1.5 bg-[var(--color-bg-tertiary)] rounded-full overflow-hidden">
                              <div
                                className="h-full bg-[var(--color-accent)] transition-all duration-300"
                                style={{ width: `${run.progress_pct}%` }}
                              />
                            </div>
                            <div className="text-[10px] text-[var(--color-text-secondary)] flex justify-between">
                              <span>{run.processed_records} / {run.total_records || 0}</span>
                              <span>{run.progress_pct}%</span>
                            </div>
                          </div>
                        )}

                        {run.status === 'failed' && (
                          <p className="text-[10px] text-[var(--color-danger)] mt-1 truncate">
                            {run.error_message || 'Job failed'}
                          </p>
                        )}
                      </div>

                      {run.source_type === 'uploaded_dataset' || run.survey_id == null ? (
                        <Link
                          to="/admin/datasets"
                          onClick={() => setIsOpen(false)}
                          className="p-1 text-[var(--color-text-secondary)] hover:text-[var(--color-accent)]"
                          title="View External Datasets"
                        >
                          <ChevronRight className="w-4 h-4" />
                        </Link>
                      ) : (
                        <Link
                          to="/admin/anonymization/$surveyId"
                          params={{ surveyId: String(run.survey_id) }}
                          onClick={() => setIsOpen(false)}
                          className="p-1 text-[var(--color-text-secondary)] hover:text-[var(--color-accent)]"
                          title="View Report"
                        >
                          <ChevronRight className="w-4 h-4" />
                        </Link>
                      )}
                    </div>
                  ))
                )}
              </div>
            )}

            {/* Redis Queue Tab Content */}
            {activeTab === 'redis' && (
              <div className="p-4 space-y-3 max-h-80 overflow-y-auto">
                <div className="flex items-center justify-between text-xs border-b border-[var(--color-border)] pb-2">
                  <span className="text-[var(--color-text-secondary)] flex items-center gap-1.5">
                    <Database className="w-3.5 h-3.5 text-[var(--color-accent)]" />
                    Redis Connection
                  </span>
                  <span
                    className={`font-semibold ${
                      redisInfo?.status === 'connected'
                        ? 'text-[var(--color-accent)]'
                        : 'text-[var(--color-danger)]'
                    }`}
                  >
                    {redisInfo?.status === 'connected' ? 'Connected' : 'Error'}
                  </span>
                </div>

                <div className="grid grid-cols-2 gap-2 text-xs">
                  <div className="bg-[var(--color-bg-tertiary)] p-2.5 rounded-lg border border-[var(--color-border)]">
                    <div className="text-[var(--color-text-muted)] text-[10px]">Celery Queue Length</div>
                    <div className="text-base font-bold font-mono text-[var(--color-text-primary)] mt-0.5">
                      {redisInfo?.celery_queue_length ?? 0} tasks
                    </div>
                  </div>

                  <div className="bg-[var(--color-bg-tertiary)] p-2.5 rounded-lg border border-[var(--color-border)]">
                    <div className="text-[var(--color-text-muted)] text-[10px]">Active Keys</div>
                    <div className="text-base font-bold font-mono text-[var(--color-text-primary)] mt-0.5">
                      {redisInfo?.redis_keys_count ?? 0} keys
                    </div>
                  </div>
                </div>

                {/* Key Inspection Details */}
                <div className="space-y-1 pt-1">
                  <div className="text-[10px] font-semibold text-[var(--color-text-muted)] uppercase tracking-wider">
                    Redis Enqueued Keys
                  </div>
                  {(!redisInfo?.keys || redisInfo.keys.length === 0) ? (
                    <div className="text-[10px] text-[var(--color-text-muted)] italic">
                      No active task keys in Redis.
                    </div>
                  ) : (
                    <div className="space-y-1">
                      {redisInfo.keys.map((k: { key: string; value: string }) => (
                        <div
                          key={k.key}
                          className="text-[10px] font-mono bg-[var(--color-bg-tertiary)] p-1.5 rounded flex justify-between items-center border border-[var(--color-border)]"
                        >
                          <span className="text-[var(--color-accent)] truncate max-w-[180px]">{k.key}</span>
                          <span className="text-[var(--color-text-primary)]">{k.value}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            )}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}

function JobStatusIcon({ status }: { status: string }) {
  if (status === 'queued') return <Clock className="w-3 h-3 text-[var(--color-text-muted)]" />
  if (status === 'running') return <Loader2 className="w-3 h-3 text-[var(--color-info)] animate-spin" />
  if (status === 'completed') return <CheckCircle2 className="w-3 h-3 text-[var(--color-accent)]" />
  if (status === 'failed') return <XCircle className="w-3 h-3 text-[var(--color-danger)]" />
  return null
}
