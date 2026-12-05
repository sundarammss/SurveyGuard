import { useEffect, useId, useRef, useState } from 'react'
import { createActor, type ActorRefFrom, type SnapshotFrom } from 'xstate'
import { ArrowRight, CheckCircle2, GitBranch, RotateCcw } from 'lucide-react'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import type { BranchCondition, Question, Survey } from '@/lib/schemas'
import { createSurveyMachine, type SurveyNavigationStep } from '@/lib/survey-machine'

const CONDITION_LABELS: Record<BranchCondition['operator'], string> = {
  equals: 'equals',
  not_equals: 'does not equal',
  contains: 'contains',
}

function readOptions(optionsJson: Question['options_json']): string[] {
  try {
    const options: unknown = optionsJson ? JSON.parse(optionsJson) : []
    return Array.isArray(options) ? options.filter((option): option is string => typeof option === 'string' && option.length > 0) : []
  } catch {
    return []
  }
}

interface TestAnswerProps {
  question: Question
  answer: string
  labelId: string
  onAnswer: (value: string) => void
}

function TestAnswer({ question, answer, labelId, onAnswer }: TestAnswerProps) {
  if (question.type === 'free_text') {
    return (
      <textarea
        aria-labelledby={labelId}
        className="min-h-28 w-full rounded-lg border border-border-light bg-bg-primary px-3 py-2.5 text-sm text-text-primary"
        placeholder="Enter a sample answer"
        value={answer}
        onChange={(event) => onAnswer(event.target.value)}
      />
    )
  }

  const options = readOptions(question.options_json)
  if (options.length === 0) {
    return <p role="alert" className="rounded-md bg-warning-muted p-3 text-sm text-warning">This question needs answer options. Add them in Questions &amp; Builder.</p>
  }

  const multiSelect = question.type === 'multi_select'
  const selected = answer ? (multiSelect ? answer.split(',') : [answer]) : []

  return (
    <fieldset aria-labelledby={labelId} className="grid gap-2">
      {options.map((option, index) => {
        const checked = selected.includes(option)
        return (
          <label
            key={index}
            className={`flex cursor-pointer items-start gap-3 rounded-lg border px-3.5 py-3 text-sm transition-colors ${
              checked ? 'border-accent/50 bg-accent-muted' : 'border-border bg-bg-primary hover:bg-bg-hover'
            }`}
          >
            <input
              className="mt-0.5 size-4 shrink-0 accent-accent"
              name={labelId}
              type={multiSelect ? 'checkbox' : 'radio'}
              checked={checked}
              value={option}
              onChange={(event) => {
                if (!multiSelect) {
                  onAnswer(option)
                  return
                }
                const next = event.target.checked ? [...selected, option] : selected.filter((value) => value !== option)
                onAnswer(next.join(','))
              }}
            />
            <span className="min-w-0 break-words">{option}</span>
          </label>
        )
      })}
    </fieldset>
  )
}

function TestPath({ trace, questions }: { trace: SurveyNavigationStep[]; questions: Map<number, Question> }) {
  const questionLabel = (id: number) => `Q${questions.get(id)?.order ?? id}`

  return (
    <Card className="min-w-0 p-4 sm:p-5">
      <h3 className="flex items-center gap-2 font-display text-lg font-semibold text-text-primary">
        <GitBranch aria-hidden="true" className="size-4 text-accent" />
        Question path
      </h3>
      {trace.length === 0 ? (
        <p className="mt-2 text-sm text-text-secondary">Continue past the first question to see how the next one was chosen.</p>
      ) : (
        <ol aria-label="Question transitions" className="mt-3 max-h-96 space-y-2 overflow-y-auto">
          {trace.map(({ fromQuestionId, toQuestionId, condition }, index) => (
            <li key={index} className="rounded-md border border-border bg-bg-primary px-3 py-2.5">
              <p className="flex items-center gap-2 text-sm font-semibold text-text-primary">
                {questionLabel(fromQuestionId)}
                <ArrowRight aria-hidden="true" className="size-3.5 text-accent" />
                {toQuestionId === null ? 'Finish' : questionLabel(toQuestionId)}
              </p>
              <p className="mt-0.5 break-words text-xs leading-relaxed text-text-secondary">
                {condition
                  ? `Rule matched · ${questionLabel(condition.question_id)} ${CONDITION_LABELS[condition.operator]} “${condition.value}”`
                  : toQuestionId === null ? 'End of survey' : 'Continued in question order'}
              </p>
            </li>
          ))}
        </ol>
      )}
    </Card>
  )
}

type TestMachine = ReturnType<typeof createSurveyMachine>
type TestDefinition = Pick<Survey, 'questions' | 'branch_rules'>

function SurveyTestRun({
  questions,
  branch_rules,
  onRestart,
}: TestDefinition & { onRestart: () => void }) {
  const [definition] = useState(() => ({
    questions: [...(questions ?? [])].sort((a, b) => a.order - b.order),
    rules: branch_rules ?? [],
  }))
  const [snapshot, setSnapshot] = useState<SnapshotFrom<TestMachine> | null>(null)
  const [trace, setTrace] = useState<SurveyNavigationStep[]>([])
  const actorRef = useRef<ActorRefFrom<TestMachine> | null>(null)
  const headingRef = useRef<HTMLHeadingElement>(null)
  const questionLabelId = useId()

  useEffect(() => {
    const machine = createSurveyMachine(
      definition.questions,
      definition.rules,
      () => undefined,
      (step) => setTrace((previous) => [...previous, step]),
    )
    const actor = createActor(machine)
    actorRef.current = actor
    const subscription = actor.subscribe(setSnapshot)
    actor.start()

    return () => {
      subscription.unsubscribe()
      actor.stop()
      actorRef.current = null
    }
  }, [definition])

  const stateValue: unknown = snapshot?.value
  const question = definition.questions.find(({ id }) => stateValue === `q_${id}`)
  const completed = snapshot?.status === 'done'
  const questionId = question?.id

  useEffect(() => {
    if (questionId !== undefined || completed) headingRef.current?.focus()
  }, [questionId, completed])

  const questionsById = new Map(definition.questions.map((item) => [item.id, item]))
  const visited = new Set(trace.map((step) => step.fromQuestionId))
  const skipped = definition.questions.filter((item) => !visited.has(item.id))
  const answers = snapshot?.context.currentAnswers
  const answeredCount = definition.questions.filter((item) => Boolean(answers?.[item.id])).length
  const answer = question ? answers?.[question.id] ?? '' : ''

  return (
    <section aria-label="Survey test" className="mx-auto max-w-5xl space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="font-display text-xl font-semibold text-text-primary">Test Survey</h2>
          <p className="mt-1 text-sm text-text-secondary">Try the saved questions and branch rules. Test answers stay in this tab.</p>
        </div>
        <Button type="button" variant="secondary" size="sm" onClick={onRestart}>
          <RotateCcw aria-hidden="true" className="size-3.5" />
          Restart test
        </Button>
      </div>

      <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <Card className="min-w-0 p-4 sm:p-6">
          {completed && (
            <div className="space-y-4">
              <h3 ref={headingRef} tabIndex={-1} className="flex items-center gap-2 font-display text-xl font-semibold text-text-primary">
                <CheckCircle2 aria-hidden="true" className="size-5 text-accent" />
                Test complete
              </h3>
              <dl className="grid grid-cols-3 gap-2 rounded-lg border border-border bg-bg-primary p-3">
                {[
                  { label: 'Answered', value: answeredCount },
                  { label: 'Skipped', value: skipped.length },
                  { label: 'Rules matched', value: trace.filter((step) => step.condition !== null).length },
                ].map(({ label, value }) => (
                  <div key={label} className="text-center">
                    <dt className="text-xs text-text-secondary">{label}</dt>
                    <dd className="mt-1 font-mono text-lg font-semibold text-text-primary">{value}</dd>
                  </div>
                ))}
              </dl>
              {visited.size > answeredCount && (
                <p className="text-sm text-text-secondary">{visited.size - answeredCount} visited without an answer.</p>
              )}
              {skipped.length > 0 && (
                <div>
                  <h4 className="text-sm font-semibold text-text-primary">Skipped questions</h4>
                  <ul className="mt-1 space-y-1 text-sm text-text-secondary">
                    {skipped.map(({ id, order, text }) => (
                      <li key={id} className="break-words"><span className="font-mono text-xs">Q{order}</span> {text}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}

          {question && (
            <form
              className="space-y-4"
              onSubmit={(event) => {
                event.preventDefault()
                if (!answer && question.type !== 'free_text') return
                actorRef.current?.send({ type: 'NEXT', currentQuestionId: question.id })
              }}
            >
              <div>
                <p className="font-mono text-xs text-accent">Question {question.order}</p>
                <h3 ref={headingRef} id={questionLabelId} tabIndex={-1} className="mt-1 break-words font-display text-xl font-semibold text-text-primary">
                  {question.text}
                </h3>
              </div>
              <TestAnswer
                key={question.id}
                question={question}
                answer={answer}
                labelId={questionLabelId}
                onAnswer={(value) => actorRef.current?.send({ type: 'ANSWER', questionId: question.id, value })}
              />
              <div className="flex justify-end">
                <Button type="submit" disabled={!answer && question.type !== 'free_text'}>
                  Continue
                  <ArrowRight aria-hidden="true" className="size-4" />
                </Button>
              </div>
            </form>
          )}

          {!snapshot && <p role="status" className="text-sm text-text-secondary">Preparing preview…</p>}
        </Card>
        <TestPath trace={trace} questions={questionsById} />
      </div>
    </section>
  )
}

export function SurveyTestPanel({ survey }: { survey: Survey }) {
  const [attempt, setAttempt] = useState(0)

  if (!survey.questions?.length) {
    return (
      <Card className="p-5">
        <h2 className="font-display text-xl font-semibold text-text-primary">Test Survey</h2>
        <p className="mt-1 text-sm text-text-secondary">Add a question in Questions &amp; Builder to start a test.</p>
      </Card>
    )
  }

  return (
    <SurveyTestRun
      key={`${survey.id}:${attempt}`}
      questions={survey.questions}
      branch_rules={survey.branch_rules}
      onRestart={() => setAttempt((previous) => previous + 1)}
    />
  )
}
