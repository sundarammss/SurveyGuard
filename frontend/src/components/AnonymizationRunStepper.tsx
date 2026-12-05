import { Check, Clock, Loader2, Lock, ShieldCheck, XCircle } from 'lucide-react'
import type { AnonymizationRun } from '@/lib/schemas'

const RUN_STEPS = [
  { label: 'Queue', icon: Clock },
  { label: 'Anonymize', icon: ShieldCheck },
  { label: 'Results', icon: Lock },
] as const

const STEP_STYLES = {
  complete: { marker: 'border-accent bg-accent text-white', label: 'text-text-primary' },
  current: { marker: 'border-accent bg-accent-muted text-accent ring-4 ring-accent-muted', label: 'text-text-primary' },
  failed: { marker: 'border-danger bg-danger-muted text-danger ring-4 ring-danger-muted', label: 'text-danger' },
  pending: { marker: 'border-border-light bg-bg-secondary text-text-secondary', label: 'text-text-secondary' },
}

export function AnonymizationRunStepper({ status }: { status: AnonymizationRun['status'] }) {
  const activeStep = { queued: 0, running: 1, failed: 1, completed: RUN_STEPS.length }[status]

  return (
    <ol aria-label="Anonymization progress" className="grid grid-cols-3 py-3">
      {RUN_STEPS.map((step, index) => {
        const isCurrent = index === activeStep
        const isComplete = index < activeStep
        let state: keyof typeof STEP_STYLES = 'pending'
        if (isComplete) state = 'complete'
        if (isCurrent) state = status === 'failed' ? 'failed' : 'current'
        const isProcessing = isCurrent && status === 'running'
        const Icon = { complete: Check, current: isProcessing ? Loader2 : step.icon, failed: XCircle, pending: step.icon }[state]
        const description = {
          complete: 'Complete',
          current: isProcessing ? 'In progress' : 'Waiting for worker',
          failed: 'Failed',
          pending: 'Pending',
        }[state]
        const style = STEP_STYLES[state]

        return (
          <li key={step.label} aria-current={isCurrent ? 'step' : undefined} className="relative flex flex-col items-center text-center">
            {index < RUN_STEPS.length - 1 && (
              <span aria-hidden="true" className={`absolute top-5 left-1/2 h-px w-full ${isComplete ? 'bg-accent/55' : 'bg-border-light'}`} />
            )}
            <span className={`relative z-10 flex size-10 items-center justify-center rounded-full border ${style.marker}`}>
              <Icon aria-hidden="true" className={`size-4.5 ${isProcessing ? 'motion-safe:animate-spin' : ''}`} />
            </span>
            <span className={`mt-2.5 text-xs font-semibold sm:text-sm ${style.label}`}>
              {step.label}
            </span>
            <span className={isCurrent ? 'mt-0.5 text-[11px] text-text-secondary' : 'sr-only'}>{description}</span>
          </li>
        )
      })}
    </ol>
  )
}
