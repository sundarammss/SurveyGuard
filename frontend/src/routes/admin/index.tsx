import { createFileRoute } from '@tanstack/react-router'
import { Header } from '@/components/layout/Header'
import { PageContainer } from '@/components/layout/PageContainer'
import { Card } from '@/components/ui/Card'
import { ClipboardList, Users, ShieldAlert, Lock } from 'lucide-react'
import { useDashboardStats } from '@/lib/queries'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { WorkspacePanel } from '@/components/WorkspacePanel'

export const Route = createFileRoute('/admin/')({
  component: AdminDashboard,
})

function AdminDashboard() {
  const { data: stats, isLoading } = useDashboardStats()

  if (isLoading) {
    return (
      <>
        <Header kicker="Console" title="Operations Dashboard" />
        <PageContainer>
          <div className="flex justify-center py-20"><LoadingSpinner /></div>
        </PageContainer>
      </>
    )
  }

  const cards = [
    { title: 'Active Surveys', value: stats?.active_surveys || 0, icon: ClipboardList },
    { title: 'Total Responses', value: stats?.total_responses || 0, icon: Users },
    { title: 'Pending Reviews', value: stats?.pending_fraud_reviews || 0, icon: ShieldAlert },
    { title: 'Last Anonymized Run', value: stats?.last_anonymized_run ? new Date(stats.last_anonymized_run).toLocaleDateString() : 'Never', icon: Lock },
  ]

  return (
    <>
      <Header kicker="Console" title="Operations Dashboard" />
      <PageContainer>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
          {cards.map((card) => (
            <Card key={card.title} className="p-5 flex flex-col">
              <div className="flex items-center justify-between pb-4 border-b border-border">
                <p className="kicker">{card.title}</p>
                <card.icon className="w-4 h-4 text-text-muted" strokeWidth={1.5} />
              </div>
              <p className="font-display text-[40px] leading-none font-semibold tracking-tight text-text-primary mt-4">
                {card.value}
              </p>
            </Card>
          ))}
        </div>
        <WorkspacePanel />
      </PageContainer>
    </>
  )
}
