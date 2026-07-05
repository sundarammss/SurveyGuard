import { createFileRoute, useNavigate } from '@tanstack/react-router'
import { useState, useEffect, useRef } from 'react'
import { createActor } from 'xstate'
import { motion, AnimatePresence } from 'motion/react'
import { CheckCircle2 } from 'lucide-react'
import { Header } from '@/components/layout/Header'
import { PageContainer } from '@/components/layout/PageContainer'
import { Card } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { createSurveyMachine } from '@/lib/survey-machine'
import { useSurvey, useSubmitResponse } from '@/lib/queries'

export const Route = createFileRoute('/enumerator/surveys/$surveyId')({
  component: SurveyExecution,
})

function SurveyExecution() {
  const { surveyId } = Route.useParams()
  const id = parseInt(surveyId)
  const navigate = useNavigate()
  
  const { data: survey, isLoading } = useSurvey(id)
  const { mutate: submitResponse, isSuccess } = useSubmitResponse(id)

  const actorRef = useRef<any>(null)
  const [state, setState] = useState<any>(undefined)

  useEffect(() => {
    if (survey && survey.questions && survey.questions.length > 0 && !actorRef.current) {
      const machine = createSurveyMachine(
        survey.questions as any,
        (survey as any).branch_rules || [],
        (answers, timings) => {
          const duration = Object.values(timings).reduce((a: any, b: any) => a + b, 0) as number
          
          const baseLat = 12.9716
          const baseLng = 77.5946
          const lat = baseLat + (Math.random() - 0.5) * 0.01
          const lng = baseLng + (Math.random() - 0.5) * 0.01
          
          const formattedAnswers = Object.entries(answers).map(([qId, val]) => ({
            question_id: parseInt(qId),
            value: val as string,
            answer_duration_seconds: timings[parseInt(qId)] || 0
          }))
          
          submitResponse({
            paradata: {
              total_duration_seconds: duration,
              gps_latitude: lat,
              gps_longitude: lng,
              per_question_timings: timings
            },
            answers: formattedAnswers
          } as any)
        }
      )
      
      const actor = createActor(machine).start()
      actorRef.current = actor
      
      const sub = actor.subscribe((snapshot) => {
        setState(snapshot)
      })
      
      return () => {
        sub.unsubscribe()
        actor.stop()
        actorRef.current = null
      }
    }
  }, [survey, submitResponse])

  const send = (event: any) => {
    if (actorRef.current) {
      actorRef.current.send(event)
    }
  }

  if (isLoading || !state) {
    return <div className="flex justify-center py-20"><LoadingSpinner /></div>
  }

  if (isSuccess) {
    return (
      <PageContainer>
        <div className="max-w-xl mx-auto text-center py-20">
          <div className="w-20 h-20 bg-[var(--color-accent-muted)] rounded-full flex items-center justify-center mx-auto mb-6">
            <CheckCircle2 className="w-10 h-10 text-[var(--color-accent)]" />
          </div>
          <h1 className="text-3xl font-bold mb-4">Response Submitted</h1>
          <p className="text-[var(--color-text-secondary)] mb-8">
            Thank you. The data has been successfully recorded.
          </p>
          <Button onClick={() => navigate({ to: '/enumerator' })}>
            Return to Dashboard
          </Button>
        </div>
      </PageContainer>
    )
  }

  if (!survey?.questions || survey.questions.length === 0) {
    return <PageContainer><div>No questions in this survey.</div></PageContainer>
  }

  const isCompleted = state.matches('completed')
  if (isCompleted) {
    return (
      <PageContainer>
        <div className="flex flex-col items-center justify-center py-20 space-y-4">
          <LoadingSpinner />
          <p className="text-[var(--color-text-secondary)]">Submitting response...</p>
        </div>
      </PageContainer>
    )
  }

  const currentQIdStr = state.value ? String(state.value).replace('q_', '') : null
  const currentQuestion = currentQIdStr ? survey.questions.find((q: any) => q.id === parseInt(currentQIdStr)) : null
  
  if (!currentQuestion) return null

  const currentAnswer = state.context.currentAnswers[currentQuestion.id] || ''

  const handleNext = () => {
    send({ type: 'NEXT', currentQuestionId: currentQuestion.id })
  }

  const total = survey.questions.length
  const currentIndex = survey.questions.findIndex((q: any) => q.id === currentQuestion.id)
  const progress = ((currentIndex + 1) / total) * 100

  return (
    <>
      <Header title={survey.title} />
      <PageContainer>
        <div className="max-w-2xl mx-auto">
          <div className="mb-8">
            <div className="flex justify-between text-xs text-[var(--color-text-muted)] mb-2">
              <span>Progress</span>
              <span>{Math.round(progress)}%</span>
            </div>
            <div className="h-2 bg-[var(--color-bg-tertiary)] rounded-full overflow-hidden">
              <motion.div 
                className="h-full bg-[var(--color-accent)]"
                initial={{ width: 0 }}
                animate={{ width: `${progress}%` }}
              />
            </div>
          </div>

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
                  <h2 className="text-2xl font-medium text-[var(--color-text-primary)] leading-tight">
                    {currentQuestion.text}
                  </h2>
                </div>

                <div className="space-y-4 min-h-[200px]">
                  {currentQuestion.type === 'single_select' && (
                    <div className="space-y-3">
                      {(currentQuestion.options || []).map((opt: string) => (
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

                  {currentQuestion.type === 'multi_select' && (
                    <div className="space-y-3">
                      {(currentQuestion.options || []).map((opt: string) => {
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

                  {currentQuestion.type === 'free_text' && (
                    <div>
                      <textarea
                        className="w-full h-40 bg-[var(--color-bg-tertiary)] border border-[var(--color-border)] rounded-xl p-4 text-lg text-[var(--color-text-primary)] focus:outline-none focus:border-[var(--color-accent)] transition-colors resize-none"
                        placeholder="Type your answer here..."
                        value={currentAnswer}
                        onChange={(e) => send({ type: 'ANSWER', questionId: currentQuestion.id, value: e.target.value })}
                      />
                    </div>
                  )}
                </div>

                <div className="mt-8 flex justify-end">
                  <Button 
                    onClick={handleNext} 
                    disabled={!currentAnswer && currentQuestion.type !== 'free_text'}
                    size="lg"
                  >
                    {currentIndex === total - 1 ? 'Submit Response' : 'Next Question'}
                  </Button>
                </div>
              </Card>
            </motion.div>
          </AnimatePresence>
        </div>
      </PageContainer>
    </>
  )
}
