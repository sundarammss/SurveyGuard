import { setup, assign } from 'xstate'
import type { Question, BranchRule } from './schemas'

export interface SurveyContext {
  currentAnswers: Record<number, string>
  perQuestionTimings: Record<number, number>
  questionStartTimes: Record<number, number>
}

export type SurveyEvent = 
  | { type: 'ANSWER'; questionId: number; value: string }
  | { type: 'NEXT'; currentQuestionId: number }
  | { type: 'PREVIOUS'; targetQuestionId: number }

export function createSurveyMachine(
  questions: Question[],
  branchRules: BranchRule[],
  onComplete: (answers: Record<number, string>, timings: Record<number, number>) => void
) {
  // Sort questions by order
  const sortedQuestions = [...questions].sort((a, b) => a.order - b.order)
  
  // Build state definitions dynamically
  const states: Record<string, any> = {}
  
  sortedQuestions.forEach((q, index) => {
    const isLast = index === sortedQuestions.length - 1
    const nextQuestion = isLast ? null : sortedQuestions[index + 1]
    
    // Find branch rules for this question
    const rules = branchRules.filter(r => r.from_question_id === q.id)
    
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
          // First check branch rules
          ...rules.map(rule => {
            const condition = rule.condition_json as any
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
          // Default transition to next question in order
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
        ],
        PREVIOUS: {
          target: ({ event }: any) => `q_${event.targetQuestionId}`,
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
      }
    }
  })
  
  states['completed'] = {
    type: 'final',
    entry: ({ context }: any) => {
      onComplete(context.currentAnswers, context.perQuestionTimings)
    }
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
