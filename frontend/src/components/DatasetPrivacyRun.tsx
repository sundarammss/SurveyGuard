import { useQuery } from '@tanstack/react-query'
import { ReleaseActions } from '@/components/ReleaseActions'
import { useAnonymizationRun } from '@/lib/queries'
import { api } from '@/lib/api'
import type { AnonymizationRun } from '@/lib/schemas'

interface Validation {
  k_satisfied: boolean
  l_satisfied: boolean | null
  minimum_class_size: number
  average_class_size: number
  minimum_sensitive_diversity: Record<string, number>
  violating_classes: number
  violating_records: number
}
interface Report {
  valid: boolean
  failure_code: string | null
  message?: string
  before?: Validation
  before_suppression?: Validation
  after?: Validation
  original_record_count: number
  final_record_count: number
  suppressed_record_count: number
  suppression_ratio: number
  suppression_budget_respected: boolean
  required_suppression_count: number
  suppression_reasons: Record<string, number>
  generalized_column_count: number
  generalization_levels: Record<string, number>
  normalized_information_loss: Record<string, number>
  redacted_value_count: number
  redaction_failure_count: number
  removed_identifier_column_count: number
  processing_seconds: number
}

const failures: Record<string, string> = {
  redaction_failed: 'A redaction request failed. No output was saved.',
  insufficient_sensitive_diversity: 'At least one sensitive column has too few distinct values for l-diversity.',
  no_releasable_rows: 'Every group violates the configured thresholds.',
  suppression_disabled: 'Some groups violate the thresholds and record suppression is off.',
  suppression_budget_exceeded: 'Too many records would need to be suppressed.',
  final_validation_failed: 'The final dataset did not pass validation.',
}
const percent = (value: number) => `${(value * 100).toFixed(1)}%`

export function DatasetPrivacyRun({ runId, onSelect }: { runId: number; onSelect: (id: number) => void }) {
  const run = useAnonymizationRun(runId)
  const datasetId = run.data?.dataset_id
  const history = useQuery({
    queryKey: ['anonymization-runs', 'dataset', datasetId],
    queryFn: () => api.get<AnonymizationRun[]>(`/api/anonymization-runs?dataset_id=${datasetId}`),
    enabled: !!datasetId,
  })
  const jobs = history.data ?? []
  const current = run.data
  const options = current && !jobs.some(({ id }) => id === current.id) ? [current, ...jobs] : jobs

  return (
    <div className="max-h-[72vh] space-y-4 overflow-y-auto">
      {options.length > 1 && <label className="block text-sm">Recent jobs{' '}
        <select className="rounded border border-border bg-bg-secondary px-2 py-1" value={runId}
          onChange={(event) => onSelect(Number(event.target.value))}>
          {options.map((job) => <option key={job.id} value={job.id}>#{job.id} · {job.status}</option>)}
        </select>
      </label>}
      <RunReport runId={runId} run={run} />
    </div>
  )
}

function RunReport({ runId, run }: { runId: number; run: ReturnType<typeof useAnonymizationRun> }) {
  const reportQuery = useQuery({
    queryKey: ['anonymization-runs', runId, 'privacy-report'],
    queryFn: () => api.get<Report>(`/api/anonymization-runs/${runId}/privacy-report`),
    enabled: !!run.data?.has_privacy_report,
  })
  if (run.isPending) return <p role="status">Loading job…</p>
  if (run.isError) return <p role="alert">{run.error.message}</p>
  const job = run.data
  if (job.status === 'queued' || job.status === 'running') return <p role="status">
    {job.status === 'queued' ? 'Waiting for a worker.' : 'Processing dataset…'}
  </p>
  if (job.has_privacy_report && reportQuery.isPending) return <p role="status">Loading privacy report…</p>
  if (job.has_privacy_report && reportQuery.isError) return <p role="alert">{reportQuery.error.message}</p>
  const report = reportQuery.data
  if (!report) return job.status === 'completed' ? <ReleaseActions runId={runId} /> :
    <p role="alert">{job.error_message || 'The job failed.'}</p>

  return (
    <div className="space-y-4 text-sm">
      {report.valid ? <p role="status">Passed the configured privacy checks. Review and approval are required before export.</p> :
        <p role="alert">{report.message || failures[report.failure_code ?? ''] || 'The job failed validation.'}</p>}
      {report.before && report.after && (
        <>
          <dl className="grid grid-cols-2 gap-2 sm:grid-cols-3">
            <div><dt>Input records</dt><dd>{report.original_record_count}</dd></div>
            <div><dt>Validated records</dt><dd>{report.final_record_count}</dd></div>
            <div><dt>Suppressed</dt><dd>{report.suppressed_record_count} ({percent(report.suppression_ratio)})</dd></div>
            <div><dt>Required suppression</dt><dd>{report.required_suppression_count}</dd></div>
            <div><dt>Suppression budget</dt><dd>{report.suppression_budget_respected ? 'Respected' : 'Exceeded or disabled'}</dd></div>
            <div><dt>Redacted or masked cells</dt><dd>{report.redacted_value_count}</dd></div>
            <div><dt>Redaction failures</dt><dd>{report.redaction_failure_count}</dd></div>
            <div><dt>Identifier columns removed</dt><dd>{report.removed_identifier_column_count}</dd></div>
            <div><dt>Processing time</dt><dd>{report.processing_seconds.toFixed(2)} s</dd></div>
          </dl>
          <div className="space-y-1">
            <p>{report.valid ? 'Final' : 'Candidate'} k-anonymity {report.after.k_satisfied ? 'passed' : 'failed'} · smallest group {report.after.minimum_class_size} · average group {report.after.average_class_size.toFixed(1)}</p>
            <p>Distinct l-diversity {report.after.l_satisfied === null ? 'disabled' : report.after.l_satisfied ? 'passed' : 'failed'}</p>
            {Object.entries(report.after.minimum_sensitive_diversity).map(([name, value]) =>
              <p key={name}>{name} · minimum distinct values {value}</p>)}
            <p>Violations before and after processing · {report.before.violating_classes} → {report.after.violating_classes} groups and {report.before.violating_records} → {report.after.violating_records} records</p>
            {Object.entries(report.suppression_reasons).map(([reason, count]) =>
              <p key={reason}>Suppressed for {reason === 'k_anonymity' ? 'k-anonymity' : 'l-diversity'} · {count} records</p>)}
            <p>Generalized columns · {report.generalized_column_count}</p>
            {Object.entries(report.generalization_levels).map(([name, level]) =>
              <p key={name}>{name} · level {level}
                {report.normalized_information_loss[name] !== undefined &&
                  ` · observed information loss ${percent(report.normalized_information_loss[name])}`}</p>)}
          </div>
          <p className="text-text-secondary">These checks measure the configured groups and sensitive attributes. Re-identification and attribute disclosure remain possible.</p>
        </>
      )}
      {report.valid && <ReleaseActions runId={runId} />}
    </div>
  )
}
