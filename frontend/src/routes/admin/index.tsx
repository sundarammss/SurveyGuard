import { createFileRoute } from '@tanstack/react-router'
import { Header } from '@/components/layout/Header'
import { PageContainer } from '@/components/layout/PageContainer'
import { Card } from '@/components/ui/Card'
import { ClipboardList, Users, ShieldAlert, Lock } from 'lucide-react'
import { useDashboardStats } from '@/lib/queries'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'

export const Route = createFileRoute('/admin/')({
  component: AdminDashboard,
})

function AdminDashboard() {
  const { data: stats, isLoading } = useDashboardStats()

  if (isLoading) {
    return (
      <>
        <Header title="Dashboard" />
        <PageContainer>
          <div className="flex justify-center py-20"><LoadingSpinner /></div>
        </PageContainer>
      </>
    )
  }

  const cards = [
    {
      title: 'Active Surveys',
      value: stats?.active_surveys || 0,
      icon: ClipboardList,
      color: 'text-[var(--color-accent)]',
      bg: 'bg-[var(--color-accent-muted)]',
    },
    {
      title: 'Total Responses',
      value: stats?.total_responses || 0,
      icon: Users,
      color: 'text-[var(--color-info)]',
      bg: 'bg-[var(--color-info-muted)]',
    },
    {
      title: 'Pending Reviews',
      value: stats?.pending_fraud_reviews || 0,
      icon: ShieldAlert,
      color: 'text-[var(--color-warning)]',
      bg: 'bg-[var(--color-warning-muted)]',
    },
    {
      title: 'Last Anonymized Run',
      value: stats?.last_anonymized_run ? new Date(stats.last_anonymized_run).toLocaleDateString() : 'Never',
      icon: Lock,
      color: 'text-[var(--color-text-secondary)]',
      bg: 'bg-[var(--color-bg-tertiary)]',
    },
  ]

  return (
    <>
      <Header title="Dashboard" />
      <PageContainer>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
          {cards.map((card, i) => (
            <Card key={i} className="p-6">
              <div className="flex items-center justify-between mb-4">
                <div className={`w-12 h-12 rounded-xl flex items-center justify-center ${card.bg}`}>
                  <card.icon className={`w-6 h-6 ${card.color}`} />
                </div>
              </div>
              <div>
                <p className="text-[var(--color-text-secondary)] text-sm font-medium mb-1">{card.title}</p>
                <h3 className="text-3xl font-bold text-[var(--color-text-primary)]">{card.value}</h3>
              </div>
            </Card>
          ))}
        </div>
      </PageContainer>
    </>
  )
}
