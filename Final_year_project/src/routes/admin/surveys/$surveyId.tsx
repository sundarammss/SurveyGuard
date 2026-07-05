import { createFileRoute } from '@tanstack/react-router'
import { useState } from 'react'
import { Header } from '@/components/layout/Header'
import { PageContainer } from '@/components/layout/PageContainer'
import { Tabs } from '@/components/ui/Tabs'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { Table } from '@/components/ui/Table'
import { Badge } from '@/components/ui/Badge'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { FlowEditor } from '@/components/survey-builder/FlowEditor'
import { Sparkles, Plus, Trash2 } from 'lucide-react'
import { useSurvey, useSurveyResponses, useDeleteQuestion } from '@/lib/queries'

export const Route = createFileRoute('/admin/surveys/$surveyId')({
  component: SurveyDetail,
})

function SurveyDetail() {
  const { surveyId } = Route.useParams()
  const id = parseInt(surveyId)
  
  const { data: survey, isLoading: isSurveyLoading } = useSurvey(id)
  const { data: responses, isLoading: isResponsesLoading } = useSurveyResponses(id)
  const { mutate: deleteQuestion } = useDeleteQuestion(id)

  const [activeTab, setActiveTab] = useState('questions')

  if (isSurveyLoading) {
    return <div className="flex justify-center py-20"><LoadingSpinner /></div>
  }

  if (!survey) return <div>Survey not found</div>

  return (
    <>
      <Header title={survey.title}>
        <Badge variant={survey.is_active ? 'success' : 'neutral'}>
          {survey.is_active ? 'Active' : 'Draft'}
        </Badge>
      </Header>
      
      <PageContainer>
        <div className="mb-6">
          <Tabs
            tabs={[
              { id: 'questions', label: 'Questions & Builder' },
              { id: 'flow', label: 'Branch Logic' },
              { id: 'responses', label: 'Responses' }
            ]}
            activeTab={activeTab}
            onChange={setActiveTab}
          />
        </div>

        {activeTab === 'questions' && (
          <div className="space-y-6">
            <div className="flex justify-between items-center">
              <h2 className="text-xl font-semibold">Questions</h2>
              <div className="flex space-x-3">
                <Button variant="secondary" size="sm">
                  <Sparkles className="w-4 h-4 mr-2" />
                  Generate with AI
                </Button>
                <Button size="sm">
                  <Plus className="w-4 h-4 mr-2" />
                  Add Question
                </Button>
              </div>
            </div>

            <div className="grid gap-4">
              {survey.questions?.map((q: any) => (
                <Card key={q.id} className="p-4 flex justify-between items-center">
                  <div>
                    <div className="flex items-center space-x-3 mb-1">
                      <span className="text-sm font-medium text-[var(--color-text-muted)]">Q{q.order}</span>
                      <span className="text-xs px-2 py-0.5 rounded-full bg-[var(--color-bg-tertiary)] text-[var(--color-text-secondary)] capitalize">
                        {q.type.replace('_', ' ')}
                      </span>
                      {q.ai_generated && (
                        <span className="text-xs text-[var(--color-accent)] font-medium flex items-center">
                          <Sparkles className="w-3 h-3 mr-1" /> AI Generated
                        </span>
                      )}
                    </div>
                    <p className="font-medium text-[var(--color-text-primary)]">{q.text}</p>
                    {q.options_json && (
                      <p className="text-sm text-[var(--color-text-secondary)] mt-2">
                        Options: {JSON.parse(q.options_json).join(', ')}
                      </p>
                    )}
                  </div>
                  <div className="flex space-x-2">
                    <Button variant="ghost" size="sm">Edit</Button>
                    <Button 
                      variant="ghost" 
                      size="sm" 
                      className="text-[var(--color-danger)] hover:bg-[var(--color-danger-muted)] hover:text-[var(--color-danger)]"
                      onClick={() => deleteQuestion(q.id)}
                    >
                      <Trash2 className="w-4 h-4" />
                    </Button>
                  </div>
                </Card>
              ))}
              
              {(!survey.questions || survey.questions.length === 0) && (
                <div className="text-center py-12 text-[var(--color-text-muted)] bg-[var(--color-bg-secondary)] rounded-xl border border-[var(--color-border)]">
                  No questions yet. Add one or generate with AI.
                </div>
              )}
            </div>
          </div>
        )}

        {activeTab === 'flow' && (
          <div className="space-y-4">
            <h2 className="text-xl font-semibold">Branch Logic Editor</h2>
            <p className="text-sm text-[var(--color-text-secondary)]">
              Connect questions to create conditional branching logic.
            </p>
            <FlowEditor surveyId={survey.id} questions={survey.questions || []} branchRules={survey.branch_rules || []} />
          </div>
        )}

        {activeTab === 'responses' && (
          <div className="space-y-4">
            <h2 className="text-xl font-semibold">Recent Responses</h2>
            {isResponsesLoading ? (
              <div className="flex justify-center py-10"><LoadingSpinner /></div>
            ) : (
              <Table
                keyExtractor={(item: any) => item.id}
                columns={[
                  { key: 'enumerator', header: 'Enumerator' },
                  { key: 'submitted', header: 'Submitted At' },
                  { key: 'duration', header: 'Duration' },
                  { key: 'actions', header: '' }
                ]}
                data={(responses || []).map((r: any) => ({
                  id: r.id,
                  enumerator: r.enumerator_name || `Enum #${r.enumerator_id}`,
                  submitted: new Date(r.submitted_at).toLocaleString(),
                  duration: `${Math.round(r.duration_seconds / 60)} mins`,
                  actions: (
                    <Button variant="ghost" size="sm">View</Button>
                  )
                }))}
              />
            )}
          </div>
        )}
      </PageContainer>
    </>
  )
}
