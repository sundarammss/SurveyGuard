import { createFileRoute } from '@tanstack/react-router'
import { useState, useEffect, useRef, useCallback } from 'react'
import { createActor } from 'xstate'
import { motion, AnimatePresence } from 'motion/react'
import { CheckCircle2, AlertCircle, Clock, Lock, AlertTriangle } from 'lucide-react'
import { Card } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { createSurveyMachine } from '@/lib/survey-machine'
import { usePublicSurvey, useSubmitPublicResponse } from '@/lib/queries'
import type { QuestionTiming } from '@/lib/schemas'

export const Route = createFileRoute('/public/survey/$publicToken')({
  component: PublicSurveyPage,
})

// ─── Error screen helper ───────────────────────────────────────────────────────

type ErrorCode = 'not_found' | 'closed' | 'expired' | 'limit_reached' | 'generic'

const ERROR_CONFIG: Record<ErrorCode, { icon: typeof AlertCircle; iconClass: string; bgClass: string; title: string; body: string }> = {
  not_found: {
    icon: AlertCircle,
    iconClass: 'text-red-400',
    bgClass: 'bg-red-500/10',
    title: 'Survey Not Found',
    body: 'The link you followed is invalid or the survey no longer exists.',
  },
  closed: {
    icon: Lock,
    iconClass: 'text-yellow-400',
    bgClass: 'bg-yellow-500/10',
    title: 'Survey Closed',
    body: 'This survey is no longer accepting responses.',
  },
  expired: {
    icon: Clock,
    iconClass: 'text-orange-400',
    bgClass: 'bg-orange-500/10',
    title: 'Survey Link Expired',
    body: 'This survey link has passed its expiry date.',
  },
  limit_reached: {
    icon: AlertTriangle,
    iconClass: 'text-yellow-400',
    bgClass: 'bg-yellow-500/10',
    title: 'Response Limit Reached',
    body: 'This survey has collected all the responses it needs. Thank you for your interest!',
  },
  generic: {
    icon: AlertCircle,
    iconClass: 'text-red-400',
    bgClass: 'bg-red-500/10',
    title: 'Something Went Wrong',
    body: 'An unexpected error occurred. Please try refreshing the page.',
  },
}

function ErrorScreen({ code }: { code: ErrorCode }) {
  const cfg = ERROR_CONFIG[code]
  const Icon = cfg.icon
  return (
    <div className="min-h-screen flex items-center justify-center bg-[var(--color-bg-primary)] p-6">
      <motion.div
        initial={{ opacity: 0, y: 24 }}
        animate={{ opacity: 1, y: 0 }}
        className="max-w-md w-full text-center"
      >
        <div className={`w-20 h-20 ${cfg.bgClass} rounded-full flex items-center justify-center mx-auto mb-6`}>
          <Icon className={`w-10 h-10 ${cfg.iconClass}`} />
        </div>
        <h1 className="text-3xl font-bold mb-3 text-[var(--color-text-primary)]">{cfg.title}</h1>
        <p className="text-[var(--color-text-secondary)]">{cfg.body}</p>
      </motion.div>
    </div>
  )
}

// ─── Thank-you screen ─────────────────────────────────────────────────────────

function ThankYouScreen({ title }: { title: string }) {
  return (
    <div className="min-h-screen flex items-center justify-center bg-[var(--color-bg-primary)] p-6">
      <motion.div
        initial={{ opacity: 0, scale: 0.95 }}
        animate={{ opacity: 1, scale: 1 }}
        className="max-w-md w-full text-center"
      >
        <div className="w-20 h-20 bg-green-500/10 rounded-full flex items-center justify-center mx-auto mb-6">
          <CheckCircle2 className="w-10 h-10 text-green-400" />
        </div>
        <h1 className="text-3xl font-bold mb-3 text-[var(--color-text-primary)]">Thank You!</h1>
        <p className="text-[var(--color-text-secondary)]">
          Your response to <strong>{title}</strong> has been recorded.
        </p>
      </motion.div>
    </div>
  )
}

// ─── Main component ───────────────────────────────────────────────────────────

function PublicSurveyPage() {
  const { publicToken } = Route.useParams()

  const {
    data: survey,
    isLoading,
    isError,
    error: fetchError,
  } = usePublicSurvey(publicToken)

  const { mutate: submitPublic, isSuccess, isError: submitIsError, error: submitError } = useSubmitPublicResponse(publicToken)

  // Generate an in-memory session UUID — not persisted, not used for security
  const sessionId = useRef<string>(crypto.randomUUID())
  const startTimeRef = useRef<number>(Date.now())
  const actorRef = useRef<any>(null)
  const submitRef = useRef(submitPublic)
  submitRef.current = submitPublic

  const [state, setState] = useState<any>(undefined)
  const [machineError, setMachineError] = useState<string | null>(null)

  // Determine error code for rejection screens
  const errorCode: ErrorCode | null = (() => {
    if (!isError) return null
    const detail = (fetchError as any)?.detail
    if (typeof detail === 'object' && detail?.code) return detail.code as ErrorCode
    const status = (fetchError as any)?.status
    if (status === 410) return 'closed'
    if (status === 404) return 'not_found'
    return 'generic'
  })()

  // Build and start the XState machine once survey data is available
  useEffect(() => {
    if (!survey?.questions || survey.questions.length === 0 || actorRef.current) return

    startTimeRef.current = Date.now()

    try {
      const machine = createSurveyMachine(
        survey.questions as any,
        (survey as any).branch_rules || [],
        async (
          answers: Record<number, string>,
          timings: Record<number, number>,
          questionTimings: QuestionTiming[]
        ) => {
          const total_duration_ms = Math.max(0, Date.now() - startTimeRef.current)
          const formattedAnswers = Object.entries(answers).map(([qId, val]) => ({
            question_id: parseInt(qId),
            value: val as string,
            answer_duration_seconds: timings[parseInt(qId)] || 0,
          }))

          submitRef.current({
            answers: formattedAnswers,
            question_timings: questionTimings,
            total_duration_ms,
            duration_seconds: total_duration_ms / 1000,
            respondent_session_id: sessionId.current,
            gps_available: false,
          })
        }
      )

      const actor = createActor(machine)
      actor.subscribe((snapshot) => setState(snapshot))
      actorRef.current = actor
      actor.start()
      setState(actor.getSnapshot())

      return () => {
        actor.stop()
        actorRef.current = null
      }
    } catch (e: any) {
      setMachineError(e?.message || 'Failed to initialize survey')
    }
  }, [survey])

  const send = useCallback((event: any) => {
    actorRef.current?.send(event)
  }, [])

  // ── Render states ──────────────────────────────────────────────────────────

  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[var(--color-bg-primary)]">
        <LoadingSpinner />
      </div>
    )
  }

  if (isError && errorCode) return <ErrorScreen code={errorCode} />

  if (machineError) return <ErrorScreen code="generic" />

  if (isSuccess) return <ThankYouScreen title={survey?.title || 'this survey'} />

  if (!survey?.questions || survey.questions.length === 0) {
    return <ErrorScreen code="generic" />
  }

  if (!state) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[var(--color-bg-primary)]">
        <LoadingSpinner />
      </div>
    )
  }

  if (submitIsError) {
    const detail = (submitError as any)?.detail
    const code = typeof detail === 'object' && detail?.code ? (detail.code as ErrorCode) : 'generic'
    return <ErrorScreen code={code} />
  }

  const isCompleted = state.matches('completed')
  if (isCompleted) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[var(--color-bg-primary)]">
        <div className="flex flex-col items-center gap-4">
          <LoadingSpinner />
          <p className="text-[var(--color-text-secondary)]">Submitting your response…</p>
        </div>
      </div>
    )
  }

  const currentQIdStr = state.value ? String(state.value).replace('q_', '') : null
  const currentQuestion = currentQIdStr
    ? survey.questions.find((q: any) => q.id === parseInt(currentQIdStr))
    : null

  if (!currentQuestion) return <ErrorScreen code="generic" />

  const currentAnswer = state.context.currentAnswers[currentQuestion.id] || ''
  const total = survey.questions.length
  const currentIndex = survey.questions.findIndex((q: any) => q.id === currentQuestion.id)
  const progress = ((currentIndex + 1) / total) * 100

  return (
    <div className="min-h-screen bg-[var(--color-bg-primary)] text-[var(--color-text-primary)]">
      {/* Minimal public header — no admin chrome */}
      <header className="border-b border-[var(--color-border)] bg-[var(--color-bg-secondary)] px-6 py-4">
        <div className="max-w-2xl mx-auto">
          <h1 className="text-lg font-semibold truncate">{survey.title}</h1>
          {survey.description && (
            <p className="text-sm text-[var(--color-text-secondary)] mt-0.5 line-clamp-1">{survey.description}</p>
          )}
        </div>
      </header>

      <main className="max-w-2xl mx-auto px-4 py-8">
        {/* Progress bar */}
        <div className="mb-8">
          <div className="flex justify-between text-xs text-[var(--color-text-muted)] mb-2">
            <span>Question {currentIndex + 1} of {total}</span>
            <span>{Math.round(progress)}%</span>
          </div>
          <div className="h-1.5 bg-[var(--color-bg-tertiary)] rounded-full overflow-hidden">
            <motion.div
              className="h-full bg-[var(--color-accent)]"
              initial={{ width: 0 }}
              animate={{ width: `${progress}%` }}
              transition={{ duration: 0.3 }}
            />
          </div>
        </div>

        {/* Question card */}
        <AnimatePresence mode="wait">
          <motion.div
            key={currentQuestion.id}
            initial={{ opacity: 0, x: 20 }}
            animate={{ opacity: 1, x: 0 }}
            exit={{ opacity: 0, x: -20 }}
            transition={{ duration: 0.2 }}
          >
            <Card className="p-8">
              <div className="mb-8">
                <span className="text-sm font-medium text-[var(--color-accent)] mb-2 block">
                  Question {currentIndex + 1}
                </span>
                <h2 className="text-2xl font-medium leading-tight">{currentQuestion.text}</h2>
              </div>

              <div className="space-y-4 min-h-[200px]">
                {/* Single select */}
                {currentQuestion.type === 'single_select' && (
                  <div className="space-y-3">
                    {(currentQuestion.options_json ? JSON.parse(currentQuestion.options_json) : []).map((opt: string) => (
                      <label
                        key={opt}
                        className={`flex items-center p-4 border rounded-xl cursor-pointer transition-colors ${
                          currentAnswer === opt
                            ? 'border-[var(--color-accent)] bg-[var(--color-accent-muted)]'
                            : 'border-[var(--color-border)] bg-[var(--color-bg-secondary)] hover:border-[var(--color-border-light)]'
                        }`}
                      >
                        <input
                          type="radio"
                          name={`q_${currentQuestion.id}`}
                          value={opt}
                          checked={currentAnswer === opt}
                          onChange={(e) => send({ type: 'ANSWER', questionId: currentQuestion.id, value: e.target.value })}
                          className="hidden"
                        />
                        <div className={`w-5 h-5 rounded-full border-2 mr-4 flex items-center justify-center ${
                          currentAnswer === opt ? 'border-[var(--color-accent)]' : 'border-[var(--color-text-muted)]'
                        }`}>
                          {currentAnswer === opt && <div className="w-2.5 h-2.5 rounded-full bg-[var(--color-accent)]" />}
                        </div>
                        <span className="text-lg">{opt}</span>
                      </label>
                    ))}
                  </div>
                )}

                {/* Multi select */}
                {currentQuestion.type === 'multi_select' && (
                  <div className="space-y-3">
                    {(currentQuestion.options_json ? JSON.parse(currentQuestion.options_json) : []).map((opt: string) => {
                      const answersArr = currentAnswer ? currentAnswer.split(',') : []
                      const isChecked = answersArr.includes(opt)
                      return (
                        <label
                          key={opt}
                          className={`flex items-center p-4 border rounded-xl cursor-pointer transition-colors ${
                            isChecked
                              ? 'border-[var(--color-info)] bg-[var(--color-info-muted)]'
                              : 'border-[var(--color-border)] bg-[var(--color-bg-secondary)] hover:border-[var(--color-border-light)]'
                          }`}
                        >
                          <input
                            type="checkbox"
                            value={opt}
                            checked={isChecked}
                            onChange={(e) => {
                              const newArr = e.target.checked
                                ? [...answersArr, opt]
                                : answersArr.filter((a: string) => a !== opt)
                              send({ type: 'ANSWER', questionId: currentQuestion.id, value: newArr.join(',') })
                            }}
                            className="hidden"
                          />
                          <div className={`w-5 h-5 rounded border-2 mr-4 flex items-center justify-center ${
                            isChecked ? 'border-[var(--color-info)] bg-[var(--color-info)]' : 'border-[var(--color-text-muted)]'
                          }`}>
                            {isChecked && <CheckCircle2 className="w-4 h-4 text-white" />}
                          </div>
                          <span className="text-lg">{opt}</span>
                        </label>
                      )
                    })}
                  </div>
                )}

                {/* Free text */}
                {currentQuestion.type === 'free_text' && (
                  <textarea
                    className="w-full h-40 bg-[var(--color-bg-tertiary)] border border-[var(--color-border)] rounded-xl p-4 text-lg text-[var(--color-text-primary)] focus:outline-none focus:border-[var(--color-accent)] transition-colors resize-none"
                    placeholder="Type your answer here…"
                    value={currentAnswer}
                    onChange={(e) => send({ type: 'ANSWER', questionId: currentQuestion.id, value: e.target.value })}
                  />
                )}
              </div>

              <div className="mt-8 flex justify-end">
                <Button
                  onClick={() => send({ type: 'NEXT', currentQuestionId: currentQuestion.id })}
                  disabled={!currentAnswer && currentQuestion.type !== 'free_text'}
                  size="lg"
                >
                  {currentIndex === total - 1 ? 'Submit Response' : 'Next Question'}
                </Button>
              </div>
            </Card>
          </motion.div>
        </AnimatePresence>
      </main>
    </div>
  )
}
