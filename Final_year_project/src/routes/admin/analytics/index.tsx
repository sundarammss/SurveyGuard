import { createFileRoute } from '@tanstack/react-router'
import { useState } from 'react'
import { Header } from '@/components/layout/Header'
import { PageContainer } from '@/components/layout/PageContainer'
import { Card } from '@/components/ui/Card'

import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { ResponsesOverTime } from '@/components/charts/ResponsesOverTime'
import { AnswerDistribution } from '@/components/charts/AnswerDistribution'
import { useSurveys, useResponsesOverTime, useAnswerDistribution, useSurvey } from '@/lib/queries'
import { useEffect } from 'react'

export const Route = createFileRoute('/admin/analytics/')({
  component: AnalyticsDashboard,
})

function AnalyticsDashboard() {
  const [selectedSurvey, setSelectedSurvey] = useState<string>('')
  const [selectedQuestion, setSelectedQuestion] = useState<string>('')
  
  const { data: surveys } = useSurveys()
  
  const surveyId = selectedSurvey ? parseInt(selectedSurvey) : undefined
  const questionId = selectedQuestion ? parseInt(selectedQuestion) : undefined

  const { data: surveyDetails } = useSurvey(surveyId || 0)
  
  const { data: timeData, isLoading: isTimeLoading } = useResponsesOverTime(surveyId)
  const { data: distData, isLoading: isDistLoading } = useAnswerDistribution(surveyId || 0, questionId || 0)

  // Automatically select first question when survey changes
  useEffect(() => {
    if (surveyDetails?.questions && surveyDetails.questions.length > 0 && !selectedQuestion) {
      setSelectedQuestion(surveyDetails.questions[0].id.toString())
    }
  }, [surveyDetails, selectedQuestion])

  return (
    <>
      <Header title="Analytics">
        <select 
          className="bg-[var(--color-bg-tertiary)] border border-[var(--color-border)] rounded-lg px-3 py-1.5 text-sm outline-none"
          value={selectedSurvey}
          onChange={(e) => {
            setSelectedSurvey(e.target.value)
            setSelectedQuestion('')
          }}
        >
          <option value="">All Surveys</option>
          {surveys?.map(s => (
            <option key={s.id} value={s.id}>{s.title}</option>
          ))}
        </select>
      </Header>
      
      <PageContainer>
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          
          <Card className="p-6 lg:col-span-2">
            <h3 className="text-lg font-semibold mb-6">Responses Over Time</h3>
            {isTimeLoading ? (
              <div className="h-[300px] flex justify-center items-center"><LoadingSpinner /></div>
            ) : timeData && timeData.length > 0 ? (
              <ResponsesOverTime data={timeData} />
            ) : (
              <div className="h-[300px] flex justify-center items-center text-[var(--color-text-muted)] border border-dashed border-[var(--color-border)] rounded-xl">
                No time series data available
              </div>
            )}
          </Card>

          <Card className="p-6 lg:col-span-2">
            <div className="flex justify-between items-center mb-6">
              <h3 className="text-lg font-semibold">Answer Distribution</h3>
              {surveyId && surveyDetails?.questions && (
                <select 
                  className="bg-[var(--color-bg-tertiary)] border border-[var(--color-border)] rounded-lg px-3 py-1.5 text-sm outline-none max-w-xs"
                  value={selectedQuestion}
                  onChange={(e) => setSelectedQuestion(e.target.value)}
                >
                  <option value="" disabled>Select a question...</option>
                  {surveyDetails.questions.map((q: any) => (
                    <option key={q.id} value={q.id}>{`Q${q.order}: ${q.text.substring(0, 30)}...`}</option>
                  ))}
                </select>
              )}
            </div>
            
            {isDistLoading ? (
              <div className="h-[300px] flex justify-center items-center"><LoadingSpinner /></div>
            ) : !surveyId || !questionId ? (
              <div className="h-[300px] flex justify-center items-center text-[var(--color-text-muted)] border border-dashed border-[var(--color-border)] rounded-xl">
                Select a survey and question to view distribution
              </div>
            ) : distData && distData.length > 0 ? (
              <AnswerDistribution data={distData} />
            ) : (
              <div className="h-[300px] flex justify-center items-center text-[var(--color-text-muted)] border border-dashed border-[var(--color-border)] rounded-xl">
                No answer data available for this question
              </div>
            )}
          </Card>

        </div>
      </PageContainer>
    </>
  )
}
