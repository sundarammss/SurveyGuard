import { useState, useEffect } from 'react'
import { X, GitBranch } from 'lucide-react'
import { Button } from '@/components/ui/Button'
import type { BranchCondition, Question } from '@/lib/schemas'

interface PendingEdge {
  edgeId: string
  fromQuestion: Question
  toQuestion: Question
  sourceHandle: string
  existingCondition?: BranchCondition
}

interface ConditionPanelProps {
  pending: PendingEdge | null
  onConfirm: (edgeId: string, condition: BranchCondition) => void
  onCancel: (edgeId: string) => void
}

const OPERATORS = [
  { value: 'equals', label: 'equals (=)', symbol: '=' },
  { value: 'not_equals', label: 'not equals (≠)', symbol: '≠' },
  { value: 'contains', label: 'contains (~)', symbol: '~' },
] as const

export function ConditionPanel({ pending, onConfirm, onCancel }: ConditionPanelProps) {
  const [operator, setOperator] = useState<'equals' | 'not_equals' | 'contains'>('equals')
  const [value, setValue] = useState('')

  useEffect(() => {
    if (pending) {
      if (pending.existingCondition) {
        setOperator(pending.existingCondition.operator)
        setValue(pending.existingCondition.value)
      } else if (pending.sourceHandle.startsWith('opt_')) {
        // Pre-fill value from the handle's option text
        const decoded = decodeURIComponent(pending.sourceHandle.replace('opt_', ''))
        setValue(decoded)
      } else {
        setValue('')
      }
    }
  }, [pending])

  if (!pending) return null

  const fromOptions: string[] = (() => {
    try {
      return pending.fromQuestion.options_json
        ? JSON.parse(pending.fromQuestion.options_json)
        : []
    } catch {
      return []
    }
  })()

  const hasOptions = fromOptions.length > 0
  const questionId = pending.fromQuestion.id

  const handleConfirm = () => {
    if (!value.trim()) return
    onConfirm(pending.edgeId, {
      question_id: questionId,
      operator,
      value: value.trim(),
    })
  }

  return (
    <div
      className="absolute bottom-4 left-1/2 z-50 -translate-x-1/2 w-[420px] animate-in fade-in slide-in-from-bottom-4 duration-200"
      style={{ filter: 'drop-shadow(0 8px 32px rgba(0,0,0,0.5))' }}
    >
      <div className="bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-2xl overflow-hidden">
        {/* Header */}
        <div className="flex items-center justify-between px-4 py-3 border-b border-[var(--color-border)] bg-[var(--color-bg-tertiary)]">
          <div className="flex items-center gap-2">
            <GitBranch className="w-4 h-4 text-[var(--color-accent)]" />
            <span className="text-sm font-semibold text-[var(--color-text-primary)]">
              {pending.existingCondition ? 'Edit Condition' : 'Set Branch Condition'}
            </span>
          </div>
          <button
            onClick={() => onCancel(pending.edgeId)}
            className="text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)] transition-colors rounded-lg p-1 hover:bg-[var(--color-bg-hover)]"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Connection info */}
        <div className="px-4 py-3 border-b border-[var(--color-border)]">
          <div className="flex items-center gap-2 text-xs text-[var(--color-text-secondary)]">
            <div className="flex-1 px-2.5 py-1.5 rounded-lg bg-[var(--color-bg-primary)] border border-[var(--color-border)] truncate">
              <span className="text-[var(--color-text-muted)]">From: </span>
              <span className="font-medium text-[var(--color-text-primary)]">Q{pending.fromQuestion.order} — {pending.fromQuestion.text}</span>
            </div>
            <span className="text-[var(--color-accent)] font-bold">→</span>
            <div className="flex-1 px-2.5 py-1.5 rounded-lg bg-[var(--color-bg-primary)] border border-[var(--color-border)] truncate">
              <span className="text-[var(--color-text-muted)]">To: </span>
              <span className="font-medium text-[var(--color-text-primary)]">Q{pending.toQuestion.order} — {pending.toQuestion.text}</span>
            </div>
          </div>
        </div>

        {/* Condition fields */}
        <div className="px-4 py-4 space-y-3">
          <p className="text-xs text-[var(--color-text-muted)]">
            Branch to <strong className="text-[var(--color-text-secondary)]">Q{pending.toQuestion.order}</strong> when answer to <strong className="text-[var(--color-text-secondary)]">Q{pending.fromQuestion.order}</strong>:
          </p>

          <div className="flex gap-2">
            {/* Operator */}
            <select
              value={operator}
              onChange={(e) => setOperator(e.target.value as typeof operator)}
              className="flex-shrink-0 bg-[var(--color-bg-tertiary)] border border-[var(--color-border)] text-[var(--color-text-primary)] text-sm rounded-lg px-3 py-2 outline-none focus:border-[var(--color-accent)] transition-colors"
            >
              {OPERATORS.map(op => (
                <option key={op.value} value={op.value}>{op.label}</option>
              ))}
            </select>

            {/* Value */}
            {hasOptions ? (
              <select
                value={value}
                onChange={(e) => setValue(e.target.value)}
                className="flex-1 bg-[var(--color-bg-tertiary)] border border-[var(--color-border)] text-[var(--color-text-primary)] text-sm rounded-lg px-3 py-2 outline-none focus:border-[var(--color-accent)] transition-colors"
              >
                <option value="">Select answer...</option>
                {fromOptions.map((opt: string) => (
                  <option key={opt} value={opt}>{opt}</option>
                ))}
              </select>
            ) : (
              <input
                type="text"
                value={value}
                onChange={(e) => setValue(e.target.value)}
                placeholder='e.g. "Yes" or "25"'
                className="flex-1 bg-[var(--color-bg-tertiary)] border border-[var(--color-border)] text-[var(--color-text-primary)] text-sm rounded-lg px-3 py-2 outline-none focus:border-[var(--color-accent)] transition-colors placeholder:text-[var(--color-text-muted)]"
                onKeyDown={(e) => e.key === 'Enter' && handleConfirm()}
              />
            )}
          </div>

          {/* Preview */}
          {value && (
            <div className="px-3 py-2 rounded-lg bg-[var(--color-accent-muted)] border border-[var(--color-accent)]/30 text-xs text-[var(--color-accent)]">
              <strong>Preview:</strong> If answer {OPERATORS.find(o => o.value === operator)?.symbol} &quot;{value}&quot; → go to Q{pending.toQuestion.order}
            </div>
          )}
        </div>

        {/* Actions */}
        <div className="px-4 py-3 border-t border-[var(--color-border)] flex justify-end gap-2">
          <Button
            variant="ghost"
            size="sm"
            onClick={() => onCancel(pending.edgeId)}
          >
            Cancel
          </Button>
          <Button
            size="sm"
            onClick={handleConfirm}
            disabled={!value.trim()}
          >
            {pending.existingCondition ? 'Update' : 'Add Branch'}
          </Button>
        </div>
      </div>
    </div>
  )
}
