import { createFileRoute, Link } from '@tanstack/react-router'
import { useState } from 'react'
import { Header } from '@/components/layout/Header'
import { PageContainer } from '@/components/layout/PageContainer'
import { Card } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { Table } from '@/components/ui/Table'
import { StatusBadge } from '@/components/ui/StatusBadge'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'

import { FraudDistribution } from '@/components/charts/FraudDistribution'
import { useSurveys, useFraudScores, useTriggerScoring, useFraudSummary } from '@/lib/queries'
import type { FraudSummaryItem } from '@/lib/schemas'

export const Route = createFileRoute('/admin/fraud/')({
  component: FraudDashboard,
})

function FraudDashboard() {
  const [selectedSurvey, setSelectedSurvey] = useState<string>('')
  
  const { data: surveys } = useSurveys()
  const { data: summary } = useFraudSummary()
  
  // Convert selectedSurvey to number or undefined
  const surveyId = selectedSurvey ? parseInt(selectedSurvey) : undefined
  const { data: scores, isLoading } = useFraudScores({ survey_id: surveyId })
  
  const { mutate: triggerScoring, isPending: isScoring } = useTriggerScoring(surveyId || 0)

  return (
    <>
      <Header title="Fraud Detection Dashboard">
        <div className="flex items-center space-x-4">
          <select 
            className="bg-[var(--color-bg-tertiary)] border border-[var(--color-border)] rounded-lg px-3 py-1.5 text-sm outline-none"
            value={selectedSurvey}
            onChange={(e) => setSelectedSurvey(e.target.value)}
          >
            <option value="">All Surveys</option>
            {surveys?.map(s => (
              <option key={s.id} value={s.id}>{s.title}</option>
            ))}
          </select>
          <Button 
            size="sm" 
            onClick={() => triggerScoring()}
            disabled={!surveyId}
            loading={isScoring}
          >
            Run Scoring
          </Button>
        </div>
      </Header>
      
      <PageContainer>
        <div className="space-y-6">
          <Card className="p-6">
            <h3 className="text-lg font-semibold mb-4">Suspicion Score Distribution</h3>
            {summary && summary.length > 0 ? (
              <FraudDistribution data={summary as FraudSummaryItem[]} />
            ) : (
              <div className="h-[300px] flex items-center justify-center text-[var(--color-text-muted)] border border-dashed border-[var(--color-border)] rounded-xl">
                No scoring data available
              </div>
            )}
          </Card>

          <Card className="p-6">
            <h3 className="text-lg font-semibold mb-4">Flagged Responses</h3>
            {isLoading ? (
              <div className="flex justify-center py-10"><LoadingSpinner /></div>
            ) : (
              <Table
                keyExtractor={(item: any) => item.id}
                columns={[
                  { key: 'enumerator', header: 'Enumerator' },
                  { key: 'survey', header: 'Survey' },
                  { key: 'score', header: 'Score' },
                  { key: 'status', header: 'Status' },
                  { key: 'actions', header: '' }
                ]}
                data={(scores || []).map(s => ({
                  id: s.id,
                  enumerator: (s as any).enumerator_name || 'Unknown',
                  survey: (s as any).survey_title || 'Unknown',
                  score: (
                    <div className="flex items-center space-x-2">
                      <span className="font-mono text-sm">{s.score.toFixed(2)}</span>
                      <div className="w-16 h-2 rounded-full bg-[var(--color-bg-secondary)] overflow-hidden">
                        <div 
                          className="h-full rounded-full" 
                          style={{ 
                            width: `${s.score * 100}%`,
                            backgroundColor: s.score < 0.3 ? 'var(--color-accent)' : s.score < 0.7 ? 'var(--color-warning)' : 'var(--color-danger)'
                          }} 
                        />
                      </div>
                    </div>
                  ),
                  status: <StatusBadge status={s.status} />,
                  actions: (
                    <Link to="/admin/fraud/$scoreId" params={{ scoreId: s.id.toString() }}>
                      <Button variant="ghost" size="sm">Review</Button>
                    </Link>
                  )
                }))}
              />
            )}
          </Card>
        </div>
      </PageContainer>
    </>
  )
}
