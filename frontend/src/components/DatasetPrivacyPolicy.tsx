import { useState, type FormEvent } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Button } from '@/components/ui/Button'
import { api } from '@/lib/api'
import { useStartDatasetAnonymizationRun } from '@/lib/queries'
import type { AnonymizationRun, DatasetColumnMappingItem } from '@/lib/schemas'

type Role = 'direct_identifier' | 'quasi_identifier' | 'sensitive' | 'non_sensitive' | 'free_text'
type Method = 'bucket' | 'age' | 'duration' | 'prefix' | 'date' | 'geographic' | 'hierarchy'
type Rule = { method: Method; interval?: number; length?: number; unit?: string; precision?: number; mapping?: Record<string, string> }
type DraftRule = { method: Method; first?: string; coarser?: string }
interface Column {
  column_name: string
  data_type: string
  missing_count: number
  distinct_count: number
  cardinality_ratio: number
  identifier_patterns: string[]
  potential_sensitive: boolean
  numerical_range: { min: number; max: number } | null
  suggested_role: Role
  suggested_transformations: string[]
  generalization_options: Method[]
}

const roles: Record<Role, string> = {
  direct_identifier: 'Direct identifier',
  quasi_identifier: 'Quasi-identifier',
  sensitive: 'Sensitive',
  non_sensitive: 'Non-sensitive',
  free_text: 'Free-text redaction',
}
const methods: Record<Method, [string, string, string]> = {
  bucket: ['Numerical interval', '10', 'Interval width'],
  age: ['Age range', '10', 'Age interval in years'],
  duration: ['Duration range', '5', 'Interval in minutes (input in seconds)'],
  prefix: ['String / postal prefix', '3', 'Characters to retain'],
  date: ['Date', 'month', 'day, month, or year'],
  geographic: ['Coordinate grid', '1', 'Decimal places'],
  hierarchy: ['Categorical hierarchy', '{}', 'JSON mapping from source categories to labels'],
}
const inputClass = 'rounded border border-border bg-bg-secondary px-2 py-1 text-sm'

function buildRule(method: Method, input: string): Rule {
  if (method === 'hierarchy') {
    try {
      return { method, mapping: JSON.parse(input) }
    } catch {
      throw new Error('Enter a valid JSON object for the categorical hierarchy.')
    }
  }
  if (method === 'date') return { method, unit: input.trim() }
  const value = Number(input)
  if (!input.trim() || !Number.isInteger(value)) throw new Error('Generalization levels must be whole numbers.')
  if (method === 'prefix') return { method, length: value }
  if (method === 'geographic') return { method, precision: value }
  return { method, interval: value }
}

export function DatasetPrivacyPolicy({ datasetId, mappings, onStarted }: {
  datasetId: number
  mappings?: DatasetColumnMappingItem[]
  onStarted: (run: AnonymizationRun) => void
}) {
  const profile = useQuery({
    queryKey: ['dataset-profile', datasetId],
    queryFn: () => api.get<{ row_count: number; columns: Column[] }>(`/api/datasets/${datasetId}/profile`),
  })

  if (profile.isPending) return <p role="status">Profiling dataset…</p>
  if (profile.isError) return <p role="alert">{profile.error.message}</p>
  return <PolicyForm datasetId={datasetId} columns={profile.data.columns} rowCount={profile.data.row_count}
    mappings={mappings} onStarted={onStarted} />
}

function PolicyForm({ datasetId, columns, rowCount, mappings, onStarted }: {
  datasetId: number
  columns: Column[]
  rowCount: number
  mappings?: DatasetColumnMappingItem[]
  onStarted: (run: AnonymizationRun) => void
}) {
  const [classification, setClassification] = useState<Record<string, Role>>(() => {
    const mapped = Object.fromEntries(mappings?.map(({ column_name, role }) => [column_name, role]) ?? [])
    return Object.fromEntries(columns.map(({ column_name, suggested_role }) => {
      const previous = mapped[column_name]
      const role = previous === 'ignore' ? 'non_sensitive'
        : previous && Object.hasOwn(roles, previous) ? previous as Role
        : previous ? 'quasi_identifier' : suggested_role
      return [column_name, role]
    }))
  })
  const [extraRedaction, setExtraRedaction] = useState<Record<string, boolean>>({})
  const [rules, setRules] = useState<Record<string, DraftRule | undefined>>({})
  const [identifierActions, setIdentifierActions] = useState<Record<string, 'remove' | 'mask'>>({})
  const [k, setK] = useState(String(Math.min(3, Math.max(2, rowCount))))
  const [l, setL] = useState('')
  const [suppression, setSuppression] = useState(false)
  const [maxPercent, setMaxPercent] = useState('10')
  const [error, setError] = useState('')
  const start = useStartDatasetAnonymizationRun(datasetId)

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError('')
    const group = (role: Role) => columns.filter(({ column_name }) => classification[column_name] === role)
      .map(({ column_name }) => column_name)
    const quasiIdentifiers = group('quasi_identifier')
    const sensitive = group('sensitive')
    if (!quasiIdentifiers.length || (l && !sensitive.length)) {
      setError('Choose a quasi-identifier and, when l is enabled, a sensitive attribute.')
      return
    }
    const generalization: Record<string, Rule> = {}
    const coarserGeneralization: Record<string, Rule[]> = {}
    try {
      for (const name of quasiIdentifiers) {
        const rule = rules[name]
        if (!rule) continue
        generalization[name] = buildRule(rule.method, rule.first ?? methods[rule.method][1])
        if (rule.coarser?.trim()) {
          const levels = rule.method === 'hierarchy' ? rule.coarser.trim().split('\n') : rule.coarser.split(',')
          coarserGeneralization[name] = levels.map((input) => buildRule(rule.method, input))
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Check the generalization values.')
      return
    }
    const identifiers = group('direct_identifier')
    start.mutate({ policy: {
      identifiers,
      quasi_identifiers: quasiIdentifiers,
      sensitive_attributes: sensitive,
      non_sensitive_attributes: group('non_sensitive'),
      redact_text: [...group('free_text'), ...[...sensitive, ...group('non_sensitive')].filter((name) => extraRedaction[name])],
      identifier_actions: Object.fromEntries(identifiers.map((name) => [name, identifierActions[name] ?? 'remove'])),
      k: Number(k),
      l: l ? Number(l) : null,
      generalization,
      coarser_generalization: coarserGeneralization,
      suppression: { enabled: suppression, max_suppression_ratio: suppression ? Number(maxPercent) / 100 : 0 },
    } }, { onSuccess: onStarted })
  }

  return (
    <form onSubmit={submit} className="space-y-4 max-h-[72vh] overflow-y-auto pr-1">
      <p className="text-sm text-text-secondary">{rowCount} records. Review each suggested classification against your disclosure risks.</p>
      {columns.map((column) => {
        const name = column.column_name
        const role = classification[name]
        const rule = rules[name]
        return (
          <fieldset key={name} className="space-y-2 rounded border border-border p-3 text-sm">
            <legend className="px-1 font-medium break-all">{name}</legend>
            <p className="text-text-secondary">
              {column.data_type} · {column.missing_count} missing · {column.distinct_count} distinct ({Math.round(column.cardinality_ratio * 100)}% of non-missing)
              {column.numerical_range && ` · range ${column.numerical_range.min} to ${column.numerical_range.max}`}
            </p>
            <p className="text-text-secondary">Suggested {roles[column.suggested_role].toLowerCase()}
              {column.identifier_patterns.length > 0 && ` · patterns ${column.identifier_patterns.join(', ')}`}
              {column.potential_sensitive && ' · potentially sensitive'}
              {column.suggested_transformations.length > 0 && ` · actions ${column.suggested_transformations.join(', ')}`}
            </p>
            <div className="flex flex-wrap gap-3">
              <label>Classification <select className={inputClass} value={role}
                onChange={(event) => setClassification({ ...classification, [name]: event.target.value as Role })}>
                {Object.entries(roles).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select></label>
              {role === 'direct_identifier' && <label>Action <select className={inputClass} value={identifierActions[name] ?? 'remove'}
                onChange={(event) => setIdentifierActions({ ...identifierActions, [name]: event.target.value as 'remove' | 'mask' })}>
                <option value="remove">Remove column</option><option value="mask">Mask entire value</option>
              </select></label>}
              {(role === 'sensitive' || role === 'non_sensitive') && <label className="py-1">
                <input type="checkbox" checked={extraRedaction[name] ?? false}
                  onChange={(event) => setExtraRedaction({ ...extraRedaction, [name]: event.target.checked })} /> Redact embedded PII
              </label>}
              {role === 'quasi_identifier' && <label>Generalization <select className={inputClass} value={rule?.method ?? ''}
                onChange={(event) => {
                  const method = event.target.value as Method | ''
                  setRules({ ...rules, [name]: method ? { method } : undefined })
                }}>
                <option value="">Keep exact values</option>
                {column.generalization_options.map((method) => <option key={method} value={method}>{methods[method][0]}</option>)}
              </select></label>}
            </div>
            {role === 'quasi_identifier' && rule && (
              <div className="grid gap-2 sm:grid-cols-2">
                <label>{methods[rule.method][2]}
                  <input required className={`${inputClass} block w-full`} value={rule.first ?? methods[rule.method][1]}
                    onChange={(event) => setRules({ ...rules, [name]: { ...rule, first: event.target.value } })} />
                </label>
                <label>Coarser levels ({rule.method === 'hierarchy' ? 'one JSON object per line' : 'comma-separated'})
                  <textarea rows={1} className={`${inputClass} block w-full`} value={rule.coarser ?? ''}
                    onChange={(event) => setRules({ ...rules, [name]: { ...rule, coarser: event.target.value } })} />
                </label>
              </div>
            )}
          </fieldset>
        )
      })}
      <div className="flex flex-wrap items-end gap-3 text-sm">
        <label>Minimum group size (k)<input className={`${inputClass} block w-24`} type="number" min={2}
          max={rowCount} required value={k} onChange={(event) => setK(event.target.value)} /></label>
        <label>Distinct sensitive values (l)<input className={`${inputClass} block w-24`} type="number" min={2}
          max={rowCount} placeholder="Off" value={l} onChange={(event) => setL(event.target.value)} /></label>
        <label className="py-1"><input type="checkbox" checked={suppression}
          onChange={(event) => setSuppression(event.target.checked)} /> Allow record suppression</label>
        {suppression && <label>Max suppression (%)<input className={`${inputClass} block w-24`} type="number" min={0}
          max={99.99} step={0.01} required value={maxPercent} onChange={(event) => setMaxPercent(event.target.value)} /></label>}
      </div>
      {(error || start.isError) && <p role="alert" className="text-sm">{error || start.error?.message}</p>}
      <Button type="submit" disabled={start.isPending}>{start.isPending ? 'Queuing…' : 'Start anonymization'}</Button>
    </form>
  )
}
