import { setup, assign, enqueueActions } from 'xstate'
import type { Question, BranchRule } from './schemas'

export interface SurveyContext {
  currentAnswers: Record<number, string>
  perQuestionTimings: Record<number, number>
  questionStartTimes: Record<number, number>
}

export type SurveyEvent = 
  | { type: 'ANSWER'; questionId: number; value: string }
  | { type: 'NEXT'; currentQuestionId: number }

export function createSurveyMachine(
  questions: Question[],
  branchRules: BranchRule[],
  onComplete: (answers: Record<number, string>, timings: Record<number, number>) => void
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
    
    states[`q_${q.id}`] = {
      entry: assign({
        questionStartTimes: ({ context }) => ({
          ...context.questionStartTimes,
          [q.id]: Date.now()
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
            let condition: any = null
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
              actions: assign({
                perQuestionTimings: ({ context }) => {
                  const startTime = context.questionStartTimes[q.id] || Date.now()
                  const duration = (Date.now() - startTime) / 1000
                  return {
                    ...context.perQuestionTimings,
                    [q.id]: (context.perQuestionTimings[q.id] || 0) + duration
                  }
                }
              })
            }
          }),
          {
            target: nextQuestion ? `q_${nextQuestion.id}` : 'completed',
            actions: assign({
              perQuestionTimings: ({ context }) => {
                const startTime = context.questionStartTimes[q.id] || Date.now()
                const duration = (Date.now() - startTime) / 1000
                return {
                  ...context.perQuestionTimings,
                  [q.id]: (context.perQuestionTimings[q.id] || 0) + duration
                }
              }
            })
          }
        ]
      }
    }
  })
  
  states['completed'] = {
    type: 'final',
    entry: enqueueActions(({ context }) => {
      onComplete(context.currentAnswers, context.perQuestionTimings)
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
      questionStartTimes: {}
    },
    states
  })

  return machine
}
