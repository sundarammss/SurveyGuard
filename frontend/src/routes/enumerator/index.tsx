import { createFileRoute, Link } from '@tanstack/react-router'
import { Header } from '@/components/layout/Header'
import { PageContainer } from '@/components/layout/PageContainer'
import { Card } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { ClipboardList } from 'lucide-react'
import { useOfflineSurveys } from '@/lib/offline-hooks'
import { SyncPanel } from '@/components/SyncPanel'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'

export const Route = createFileRoute('/enumerator/')({
  component: EnumeratorDashboard,
})

function EnumeratorDashboard() {
  const { data: surveys, isLoading } = useOfflineSurveys()

  return (
    <>
      <Header kicker="Field operations" title="My Assigned Surveys" />
      <PageContainer>
        <SyncPanel />
        {isLoading ? (
          <div className="flex justify-center py-20"><LoadingSpinner /></div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {(surveys || []).map((survey) => (
              <Card key={survey.id} className="p-6 flex flex-col">
                <div className="w-12 h-12 bg-[var(--color-accent-muted)] rounded-xl flex items-center justify-center mb-4">
                  <ClipboardList className="w-6 h-6 text-[var(--color-accent)]" />
                </div>
                <h3 className="text-xl font-semibold mb-2">{survey.title}</h3>
                <p className="text-[var(--color-text-secondary)] text-sm mb-6 flex-1 line-clamp-3">
                  {survey.description}
                </p>
                <Link to="/enumerator/surveys/$surveyId" params={{ surveyId: survey.id.toString() }}>
                  <Button className="w-full">Start Survey</Button>
                </Link>
              </Card>
            ))}
            
            {(!surveys || surveys.length === 0) && (
              <div className="col-span-full text-center py-12 text-[var(--color-text-muted)]">
                No surveys assigned to you currently.
              </div>
            )}
          </div>
        )}
      </PageContainer>
    </>
  )
}
