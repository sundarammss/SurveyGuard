import { createFileRoute, useNavigate } from '@tanstack/react-router'
import { useState, useEffect, useRef, useCallback } from 'react'
import { createActor } from 'xstate'
import { motion, AnimatePresence } from 'motion/react'
import { CheckCircle2, AlertCircle, RotateCcw, MapPin, MapPinOff } from 'lucide-react'
import { Header } from '@/components/layout/Header'
import { PageContainer } from '@/components/layout/PageContainer'
import { Card } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { createSurveyMachine } from '@/lib/survey-machine'
import { useSurvey, useSubmitResponse } from '@/lib/queries'

import { requestGpsPermission, type GpsCoordinates } from '@/lib/geolocation'
import type { QuestionTiming } from '@/lib/schemas'

export const Route = createFileRoute('/enumerator/surveys/$surveyId')({
  component: SurveyExecution,
})

function SurveyExecution() {
  const { surveyId } = Route.useParams()
  const id = parseInt(surveyId)
  const navigate = useNavigate()
  
  const { data: survey, isLoading: surveyLoading, isError: surveyError, error: surveyFetchError } = useSurvey(id)
  const { mutate: submitResponse, isSuccess, isError: submitIsError, error: submitError } = useSubmitResponse(id)

  const actorRef = useRef<any>(null)
  const submitRef = useRef(submitResponse)
  submitRef.current = submitResponse

  const gpsStartRef = useRef<GpsCoordinates | null>(null)
  const startTimeRef = useRef<number>(Date.now())

  const [state, setState] = useState<any>(undefined)
  const [machineError, setMachineError] = useState<string | null>(null)
  const [gpsState, setGpsState] = useState<'requesting' | 'granted' | 'denied'>('requesting')

  // Request GPS permission before allowing enumerator to start
  const checkGps = useCallback(async () => {
    setGpsState('requesting')
    const pos = await requestGpsPermission(8000)
    if (pos && pos.lat != null && pos.lng != null) {
      gpsStartRef.current = pos
      setGpsState('granted')
      startTimeRef.current = Date.now()
    } else {
      setGpsState('denied')
    }
  }, [])

  useEffect(() => {
    checkGps()
  }, [checkGps, id])

  // Initialize survey machine ONLY after GPS is granted
  useEffect(() => {
    if (gpsState !== 'granted' || !survey?.questions || survey.questions.length === 0 || actorRef.current) return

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
          const duration_seconds = total_duration_ms / 1000

          const gpsEnd = await requestGpsPermission()
          const gpsStart = gpsStartRef.current
          const gpsAvailable = !!(gpsStart || gpsEnd)

          const lat = gpsEnd?.lat ?? gpsStart?.lat ?? null
          const lng = gpsEnd?.lng ?? gpsStart?.lng ?? null
          
          const formattedAnswers = Object.entries(answers).map(([qId, val]) => ({
            question_id: parseInt(qId),
            value: val as string,
            answer_duration_seconds: timings[parseInt(qId)] || 0
          }))
          
          submitRef.current({
            duration_seconds,
            gps_lat: lat,
            gps_lng: lng,
            answers: formattedAnswers,
            question_timings: questionTimings,
            gps_start_lat: gpsStart?.lat ?? null,
            gps_start_lng: gpsStart?.lng ?? null,
            gps_end_lat: gpsEnd?.lat ?? null,
            gps_end_lng: gpsEnd?.lng ?? null,
            gps_available: gpsAvailable,
            total_duration_ms
          })
        }
      )
      
      const actor = createActor(machine)
      const sub = actor.subscribe((snapshot) => {
        setState(snapshot)
      })
      actorRef.current = actor
      actor.start()
      setState(actor.getSnapshot())
      
      return () => {
        sub.unsubscribe()
        actor.stop()
        actorRef.current = null
      }
    } catch (e: any) {
      setMachineError(e?.message || 'Failed to initialize survey')
    }
  }, [survey, gpsState])

  const send = useCallback((event: any) => {
    if (actorRef.current) {
      actorRef.current.send(event)
    }
  }, [])

  if (surveyLoading) {
    return (
      <>
        <Header title="Loading Survey..." />
        <PageContainer>
          <div className="flex justify-center py-20"><LoadingSpinner /></div>
        </PageContainer>
      </>
    )
  }

  // GPS Gate Rendering
  if (gpsState === 'requesting') {
    return (
      <>
        <Header title={survey?.title || 'Loading Survey...'} />
        <PageContainer>
          <div className="max-w-md mx-auto text-center py-20">
            <div className="w-20 h-20 bg-[var(--color-accent)]/10 rounded-full flex items-center justify-center mx-auto mb-6 animate-pulse">
              <MapPin className="w-10 h-10 text-[var(--color-accent)]" />
            </div>
            <h1 className="text-2xl font-bold mb-2">Requesting Location Access</h1>
            <p className="text-[var(--color-text-secondary)] text-sm mb-6">
              Field enumerators must grant GPS location access to start this survey. Please allow location permissions when prompted.
            </p>
            <LoadingSpinner />
          </div>
        </PageContainer>
      </>
    )
  }

  if (gpsState === 'denied') {
    return (
      <>
        <Header title={survey?.title || 'GPS Access Required'} />
        <PageContainer>
          <div className="max-w-md mx-auto text-center py-16">
            <div className="w-20 h-20 bg-red-500/10 rounded-full flex items-center justify-center mx-auto mb-6">
              <MapPinOff className="w-10 h-10 text-red-500" />
            </div>
            <h1 className="text-2xl font-bold mb-3">GPS Location Required</h1>
            <p className="text-[var(--color-text-secondary)] text-sm mb-8 leading-relaxed">
              Field enumerators are required to provide GPS location data. You cannot start or take this survey without granting location access in your browser or device settings.
            </p>
            <div className="flex flex-col sm:flex-row gap-3 justify-center">
              <Button variant="secondary" onClick={() => navigate({ to: '/enumerator' })}>
                Return to Dashboard
              </Button>
              <Button onClick={checkGps}>
                <RotateCcw className="w-4 h-4 mr-2" />
                Retry Location Access
              </Button>
            </div>
          </div>
        </PageContainer>
      </>
    )
  }


  if (surveyError) {
    return (
      <>
        <Header title="Survey Error" />
        <PageContainer>
          <div className="max-w-xl mx-auto text-center py-20">
            <div className="w-20 h-20 bg-red-500/10 rounded-full flex items-center justify-center mx-auto mb-6">
              <AlertCircle className="w-10 h-10 text-red-500" />
            </div>
            <h1 className="text-3xl font-bold mb-4">Failed to Load Survey</h1>
            <p className="text-text-secondary mb-8">
              {(surveyFetchError as any)?.message || 'Could not load the survey. Please try again.'}
            </p>
            <Button onClick={() => navigate({ to: '/enumerator' })}>Return to Dashboard</Button>
          </div>
        </PageContainer>
      </>
    )
  }

  if (machineError) {
    return (
      <>
        <Header title="Survey Error" />
        <PageContainer>
          <div className="max-w-xl mx-auto text-center py-20">
            <div className="w-20 h-20 bg-red-500/10 rounded-full flex items-center justify-center mx-auto mb-6">
              <AlertCircle className="w-10 h-10 text-red-500" />
            </div>
            <h1 className="text-3xl font-bold mb-4">Survey Error</h1>
            <p className="text-text-secondary mb-8">{machineError}</p>
            <Button onClick={() => navigate({ to: '/enumerator' })}>Return to Dashboard</Button>
          </div>
        </PageContainer>
      </>
    )
  }

  if (!survey?.questions || survey.questions.length === 0) {
    return (
      <>
        <Header title={survey?.title || 'Survey'} />
        <PageContainer>
          <div className="max-w-xl mx-auto text-center py-20">
            <p className="text-text-secondary">No questions in this survey.</p>
            <Button className="mt-4" onClick={() => navigate({ to: '/enumerator' })}>Return to Dashboard</Button>
          </div>
        </PageContainer>
      </>
    )
  }

  if (!state) {
    return (
      <>
        <Header title={survey.title} />
        <PageContainer>
          <div className="flex justify-center py-20"><LoadingSpinner /></div>
        </PageContainer>
      </>
    )
  }

  if (isSuccess) {
    return (
      <>
        <Header title="Survey Complete" />
        <PageContainer>
          <div className="max-w-xl mx-auto text-center py-20">
            <div className="w-20 h-20 bg-accent-muted rounded-full flex items-center justify-center mx-auto mb-6">
              <CheckCircle2 className="w-10 h-10 text-accent" />
            </div>
            <h1 className="text-3xl font-bold mb-4">Response Submitted</h1>
            <p className="text-text-secondary mb-8">
              Thank you. The data has been successfully recorded.
            </p>
            <Button onClick={() => navigate({ to: '/enumerator' })}>
              Return to Dashboard
            </Button>
          </div>
        </PageContainer>
      </>
    )
  }

  if (submitIsError) {
    return (
      <>
        <Header title="Submission Failed" />
        <PageContainer>
          <div className="max-w-xl mx-auto text-center py-20">
            <div className="w-20 h-20 bg-red-500/10 rounded-full flex items-center justify-center mx-auto mb-6">
              <AlertCircle className="w-10 h-10 text-red-500" />
            </div>
            <h1 className="text-3xl font-bold mb-4">Submission Failed</h1>
            <p className="text-text-secondary mb-8">
              {submitError?.message || 'Something went wrong while submitting your response. Please try again.'}
            </p>
            <div className="flex gap-4 justify-center">
              <Button variant="secondary" onClick={() => navigate({ to: '/enumerator' })}>
                Return to Dashboard
              </Button>
              <Button onClick={async () => {
                const ctx = actorRef.current?.getSnapshot()?.context
                const currentAnswers = ctx?.currentAnswers || {}
                const timings = ctx?.perQuestionTimings || {}
                const questionTimings = ctx?.questionTimings || []
                const total_duration_ms = Math.max(0, Date.now() - startTimeRef.current)
                const duration_seconds = total_duration_ms / 1000

                const gpsEnd = await requestGpsPermission()
                const gpsStart = gpsStartRef.current
                const gpsAvailable = !!(gpsStart || gpsEnd)
                const lat = gpsEnd?.lat ?? gpsStart?.lat ?? null
                const lng = gpsEnd?.lng ?? gpsStart?.lng ?? null

                const formattedAnswers = Object.entries(currentAnswers).map(([qId, val]) => ({
                  question_id: parseInt(qId),
                  value: val as string,
                  answer_duration_seconds: timings[parseInt(qId)] || 0
                }))

                submitResponse({
                  duration_seconds,
                  gps_lat: lat,
                  gps_lng: lng,
                  answers: formattedAnswers,
                  question_timings: questionTimings,
                  gps_start_lat: gpsStart?.lat ?? null,
                  gps_start_lng: gpsStart?.lng ?? null,
                  gps_end_lat: gpsEnd?.lat ?? null,
                  gps_end_lng: gpsEnd?.lng ?? null,
                  gps_available: gpsAvailable,
                  total_duration_ms
                })
              }}>
                <RotateCcw className="w-4 h-4" />
                Retry Submission
              </Button>
            </div>
          </div>
        </PageContainer>
      </>
    )
  }

  const isCompleted = state.matches('completed')
  if (isCompleted) {
    return (
      <>
        <Header title={survey.title} />
        <PageContainer>
          <div className="flex flex-col items-center justify-center py-20 space-y-4">
            <LoadingSpinner />
            <p className="text-text-secondary">Submitting response...</p>
          </div>
        </PageContainer>
      </>
    )
  }

  const currentQIdStr = state.value ? String(state.value).replace('q_', '') : null
  const currentQuestion = currentQIdStr ? survey.questions.find((q: any) => q.id === parseInt(currentQIdStr)) : null
  
  if (!currentQuestion) {
    return (
      <>
        <Header title={survey.title} />
        <PageContainer>
          <div className="max-w-xl mx-auto text-center py-20">
            <p className="text-text-secondary">Unable to load the current question. Please try again.</p>
            <Button className="mt-4" onClick={() => navigate({ to: '/enumerator' })}>Return to Dashboard</Button>
          </div>
        </PageContainer>
      </>
    )
  }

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
            <div className="flex justify-between text-xs text-text-muted mb-2">
              <span>Progress</span>
              <span>{Math.round(progress)}%</span>
            </div>
            <div className="h-2 bg-bg-tertiary rounded-full overflow-hidden">
              <motion.div 
                className="h-full bg-accent"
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
                  <span className="text-sm font-medium text-accent mb-2 block">
                    Question {currentIndex + 1}
                  </span>
                  <h2 className="text-2xl font-medium text-text-primary leading-tight">
                    {currentQuestion.text}
                  </h2>
                </div>

                <div className="space-y-4 min-h-50">
                  {currentQuestion.type === 'single_select' && (
                    <div className="space-y-3">
                      {(currentQuestion.options_json ? JSON.parse(currentQuestion.options_json) : []).map((opt: string) => (
                        <label 
                          key={opt}
                          className={`flex items-center p-4 border rounded-xl cursor-pointer transition-colors ${
                            currentAnswer === opt 
                              ? 'border-accent bg-accent-muted' 
                              : 'border-border bg-bg-secondary hover:border-border-light'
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
                            currentAnswer === opt ? 'border-accent' : 'border-text-muted'
                          }`}>
                            {currentAnswer === opt && <div className="w-2.5 h-2.5 rounded-full bg-accent" />}
                          </div>
                          <span className="text-lg">{opt}</span>
                        </label>
                      ))}
                    </div>
                  )}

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
                                ? 'border-info bg-info-muted'
                                : 'border-border bg-bg-secondary hover:border-border-light'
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
                              isChecked ? 'border-info bg-info' : 'border-text-muted'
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
                        className="w-full h-40 bg-bg-tertiary border border-border rounded-xl p-4 text-lg text-text-primary focus:outline-none focus:border-accent transition-colors resize-none"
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
