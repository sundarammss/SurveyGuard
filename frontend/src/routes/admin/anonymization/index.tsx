import { createFileRoute, Link } from '@tanstack/react-router'
import { Header } from '@/components/layout/Header'
import { PageContainer } from '@/components/layout/PageContainer'
import { Button } from '@/components/ui/Button'
import { Table } from '@/components/ui/Table'
import { Badge } from '@/components/ui/Badge'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { EmptyState } from '@/components/ui/EmptyState'
import { ClipboardList, Lock, ArrowRight, Database } from 'lucide-react'
import { useSurveys, useSurveyResponses, useLatestAnonymizationRun } from '@/lib/queries'
import type { Survey } from '@/lib/schemas'

export const Route = createFileRoute('/admin/anonymization/')({
  component: UnifiedAnonymizationPage,
})

function UnifiedAnonymizationPage() {
  return (
    <>
      <Header kicker="Privacy" title="Anonymization Hub" />
      <PageContainer>
        <nav aria-label="Anonymization sources" className="flex border-b border-[var(--color-border)] mb-6">
          <span aria-current="page" className="flex items-center gap-2 px-5 py-3 text-sm font-medium border-b-2 border-accent text-accent">
            <ClipboardList className="w-4 h-4" />
            Platform Surveys
          </span>
          <Link to="/admin/datasets" className="flex items-center gap-2 px-5 py-3 text-sm font-medium text-text-secondary hover:text-text-primary">
            <Database className="w-4 h-4" />
            External Datasets
          </Link>
        </nav>
        <SurveyAnonymizationTab />
      </PageContainer>
    </>
  )
}

function SurveyRowActions({ survey }: { survey: Survey }) {
  const { data: responses } = useSurveyResponses(survey.id)
  const { data: latestRun } = useLatestAnonymizationRun(survey.id)
  const responseCount = Array.isArray(responses) ? responses.length : 0

  return (
    <div className="flex items-center space-x-3 justify-between w-full">
      <div className="flex items-center space-x-4">
        <span className="text-xs text-[var(--color-text-muted)]">
          {responseCount.toLocaleString()} response{responseCount !== 1 ? 's' : ''}
        </span>
        {latestRun ? (
          <Badge
            variant={
              latestRun.status === 'completed'
                ? 'success'
                : latestRun.status === 'failed'
                ? 'danger'
                : 'info'
            }
          >
            Run #{latestRun.id}: {latestRun.status} (k={latestRun.k_threshold})
          </Badge>
        ) : (
          <Badge variant="neutral">No runs yet</Badge>
        )}
      </div>

      <Link to="/admin/anonymization/$surveyId" params={{ surveyId: survey.id.toString() }}>
        <Button variant="secondary" size="sm">
          <Lock className="w-3.5 h-3.5 mr-1" />
          Anonymize Pipeline
          <ArrowRight className="w-3.5 h-3.5 ml-1" />
        </Button>
      </Link>
    </div>
  )
}

function SurveyAnonymizationTab() {
  const { data: surveys, isLoading } = useSurveys()

  if (isLoading) {
    return (
      <div className="flex justify-center py-20">
        <LoadingSpinner />
      </div>
    )
  }

  if (!surveys || surveys.length === 0) {
    return (
      <EmptyState
        icon={ClipboardList}
        title="No Platform Surveys Found"
        description="Create surveys and collect responses to run them through the K-Anonymity & L-Diversity pipeline."
      />
    )
  }

  return (
    <div className="space-y-4">
      <Table
        keyExtractor={(item: Survey) => item.id}
        columns={[
          {
            key: 'survey',
            header: 'Survey Title',
            render: (s: Survey) => (
              <div>
                <div className="font-semibold text-sm text-[var(--color-text-primary)]">
                  {s.title}
                </div>
                {s.description && (
                  <div className="text-xs text-[var(--color-text-muted)] truncate max-w-md">
                    {s.description}
                  </div>
                )}
              </div>
            ),
          },
          {
            key: 'created',
            header: 'Created Date',
            render: (s: Survey) => (
              <span className="text-xs text-[var(--color-text-muted)]">
                {s.created_at ? new Date(s.created_at).toLocaleDateString() : 'N/A'}
              </span>
            ),
          },
          {
            key: 'pipeline',
            header: 'Anonymization Status & Action',
            render: (s: Survey) => <SurveyRowActions survey={s} />,
          },
        ]}
        data={surveys}
      />
    </div>
  )
}
