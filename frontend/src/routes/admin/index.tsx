import { createFileRoute } from '@tanstack/react-router'
import { Header } from '@/components/layout/Header'
import { PageContainer } from '@/components/layout/PageContainer'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { ClipboardList, Users, ShieldAlert, Lock } from 'lucide-react'
import { useDashboardStats } from '@/lib/queries'
import { WorkspacePanel } from '@/components/WorkspacePanel'

export const Route = createFileRoute('/admin/')({
  component: AdminDashboard,
})

function AdminDashboard() {
  const { data: stats, isLoading, isError, refetch } = useDashboardStats()

  const cards = [
    { title: 'Active surveys', value: stats?.active_surveys.toLocaleString(), icon: ClipboardList },
    { title: 'Total responses', value: stats?.total_responses.toLocaleString(), icon: Users },
    { title: 'Pending reviews', value: stats?.pending_fraud_reviews.toLocaleString(), icon: ShieldAlert },
    {
      title: 'Last anonymization run',
      value: stats?.last_anonymized_run ? new Date(stats.last_anonymized_run).toLocaleDateString() : 'Never',
      icon: Lock,
    },
  ]

  return (
    <>
      <Header kicker="Console" title="Operations Dashboard" />
      <PageContainer>
        <div className="space-y-6 sm:space-y-8">
          {isError && !stats ? (
            <Card className="flex flex-wrap items-center justify-between gap-3 p-4">
              <p role="alert" className="text-sm text-danger">Could not load dashboard statistics.</p>
              <Button variant="secondary" size="sm" onClick={() => refetch()}>Try again</Button>
            </Card>
          ) : (
            <section aria-label="Dashboard statistics" aria-busy={isLoading} className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
              {cards.map(({ title, value, icon: Icon }) => (
                <Card key={title} className="flex min-w-0 flex-col gap-3 p-4 sm:p-5">
                  <span className="flex size-8 items-center justify-center rounded-md bg-accent-muted text-accent">
                    <Icon aria-hidden="true" className="size-4" strokeWidth={1.75} />
                  </span>
                  <dl>
                    <dt className="text-xs font-medium text-text-secondary sm:text-sm">{title}</dt>
                    <dd className="mt-1 break-words font-display text-xl font-semibold leading-tight tracking-tight text-text-primary tabular-nums sm:text-3xl">
                      {isLoading ? <span className="block h-[1.25em] w-16 rounded bg-bg-tertiary motion-safe:animate-pulse" /> : value}
                    </dd>
                  </dl>
                </Card>
              ))}
            </section>
          )}
          <WorkspacePanel />
        </div>
      </PageContainer>
    </>
  )
}
