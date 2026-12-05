import { setup, assign, enqueueActions } from 'xstate'
import type { Question, BranchCondition, BranchRule, QuestionTiming } from './schemas'

export interface SurveyContext {
  currentAnswers: Record<number, string>
  perQuestionTimings: Record<number, number>
  questionStartTimes: Record<number, number>
  questionTimings: QuestionTiming[]
}

export type SurveyEvent = 
  | { type: 'ANSWER'; questionId: number; value: string }
  | { type: 'NEXT'; currentQuestionId: number }

export interface SurveyNavigationStep {
  fromQuestionId: number
  toQuestionId: number | null
  condition: BranchCondition | null
}

export function createSurveyMachine(
  questions: Question[],
  branchRules: BranchRule[],
  onComplete: (
    answers: Record<number, string>,
    timings: Record<number, number>,
    questionTimings: QuestionTiming[]
  ) => void,
  onNavigate?: (step: SurveyNavigationStep) => void
) {
  const sortedQuestions = [...questions].sort((a, b) => a.order - b.order)
  const questionIds = new Set(questions.map(q => q.id))

  const validRules = branchRules.filter(
    r => questionIds.has(r.from_question_id) && questionIds.has(r.to_question_id)
  )
  
  const states: Record<string, any> = {}
  
  sortedQuestions.forEach((q, index) => {
    const isLast = index === sortedQuestions.length - 1
    const nextQuestion = isLast ? null : sortedQuestions[index + 1]
    const rules = validRules.filter(r => r.from_question_id === q.id)

    const recordTimingAction = assign(({ context }: { context: SurveyContext }) => {
      const now = typeof performance !== 'undefined' ? performance.now() : Date.now()
      const startTime = context.questionStartTimes[q.id] || now
      const duration_ms = Math.max(0, Math.round(now - startTime))
      const duration_sec = duration_ms / 1000

      return {
        perQuestionTimings: {
          ...context.perQuestionTimings,
          [q.id]: (context.perQuestionTimings[q.id] || 0) + duration_sec
        },
        questionTimings: [
          ...context.questionTimings,
          { question_id: q.id, duration_ms }
        ]
      }
    })

    const transitionActions = (toQuestionId: number | null, condition: BranchCondition | null) =>
      onNavigate
        ? [recordTimingAction, () => onNavigate({ fromQuestionId: q.id, toQuestionId, condition })]
        : recordTimingAction
    
    states[`q_${q.id}`] = {
      entry: assign({
        questionStartTimes: ({ context }) => ({
          ...context.questionStartTimes,
          [q.id]: typeof performance !== 'undefined' ? performance.now() : Date.now()
        })
      }),
      on: {
        ANSWER: {
          actions: assign({
            currentAnswers: ({ context, event }) => {
              if (event.type !== 'ANSWER') return context.currentAnswers
              return {
                ...context.currentAnswers,
                [event.questionId]: event.value
              }
            }
          })
        },
        NEXT: [
          ...rules.map(rule => {
            let condition: BranchCondition | null = null
            try {
              condition = typeof rule.condition_json === 'string'
                ? JSON.parse(rule.condition_json)
                : rule.condition_json
            } catch (e) {
              console.error('Failed to parse condition_json:', e)
            }

            if (!condition) {
              return {
                target: nextQuestion ? `q_${nextQuestion.id}` : 'completed',
                guard: () => false
              }
            }

            return {
              target: `q_${rule.to_question_id}`,
              guard: ({ context }: any) => {
                const answer = context.currentAnswers[condition.question_id]
                if (!answer) return false
                
                switch (condition.operator) {
                  case 'equals': return answer === condition.value
                  case 'not_equals': return answer !== condition.value
                  case 'contains': return answer.includes(condition.value)
                  default: return false
                }
              },
              actions: transitionActions(rule.to_question_id, condition)
            }
          }),
          {
            target: nextQuestion ? `q_${nextQuestion.id}` : 'completed',
            actions: transitionActions(nextQuestion?.id ?? null, null)
          }
        ]
      }
    }
  })
  
  states['completed'] = {
    type: 'final',
    entry: enqueueActions(({ context }) => {
      onComplete(context.currentAnswers, context.perQuestionTimings, context.questionTimings)
    })
  }

  const machine = setup({
    types: {
      context: {} as SurveyContext,
      events: {} as SurveyEvent,
    }
  }).createMachine({
    id: 'survey',
    initial: sortedQuestions.length > 0 ? `q_${sortedQuestions[0].id}` : 'completed',
    context: {
      currentAnswers: {},
      perQuestionTimings: {},
      questionStartTimes: {},
      questionTimings: []
    },
    states
  })

  return machine
}
