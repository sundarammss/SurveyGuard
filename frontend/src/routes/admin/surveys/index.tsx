import { createFileRoute, Link } from '@tanstack/react-router'
import { Header } from '@/components/layout/Header'
import { PageContainer } from '@/components/layout/PageContainer'
import { Button } from '@/components/ui/Button'
import { Table } from '@/components/ui/Table'
import { Badge } from '@/components/ui/Badge'
import { Plus, Lock } from 'lucide-react'
import { useSurveys } from '@/lib/queries'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'

export const Route = createFileRoute('/admin/surveys/')({
  component: SurveyList,
})

function SurveyList() {
  const { data: surveys, isLoading } = useSurveys()

  return (
    <>
      <Header kicker="Instruments" title="Surveys">
        <Link to="/admin/surveys/new">
          <Button size="sm">
            <Plus className="w-4 h-4 mr-2" />
            Create Survey
          </Button>
        </Link>
      </Header>
      <PageContainer>
        {isLoading ? (
          <div className="flex justify-center py-20"><LoadingSpinner /></div>
        ) : (
          <Table
            keyExtractor={(item: any) => item.id}
            columns={[
              { key: 'title', header: 'Title' },
              { key: 'status', header: 'Status' },
              { key: 'created', header: 'Created At' },
              { key: 'actions', header: '' }
            ]}
            data={(surveys || []).map(s => ({
              id: s.id,
              title: (
                <div>
                  <div className="font-medium">{s.title}</div>
                  <div className="text-xs text-[var(--color-text-muted)] truncate max-w-md">{s.description}</div>
                </div>
              ),
              status: <Badge variant={(s as any).is_active ? 'success' : 'neutral'}>{(s as any).is_active ? 'Active' : 'Draft'}</Badge>,
              created: new Date(s.created_at).toLocaleDateString(),
              actions: (
                <div className="flex items-center space-x-2 justify-end">
                  <Link to="/admin/surveys/$surveyId" params={{ surveyId: s.id.toString() }}>
                    <Button variant="ghost" size="sm">View / Edit</Button>
                  </Link>
                  <Link to="/admin/anonymization/$surveyId" params={{ surveyId: s.id.toString() }}>
                    <Button variant="secondary" size="sm">
                      <Lock className="w-3.5 h-3.5 mr-1" />
                      Anonymize
                    </Button>
                  </Link>
                </div>
              )
            }))}
          />
        )}
      </PageContainer>
    </>
  )
}
