import { createFileRoute, Link, useNavigate } from '@tanstack/react-router'
import { motion } from 'motion/react'
import { Header } from '@/components/layout/Header'
import { PageContainer } from '@/components/layout/PageContainer'
import { Card } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { StatusBadge } from '@/components/ui/StatusBadge'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { ChevronLeft, BrainCircuit } from 'lucide-react'
import { useFraudDetail, useUpdateFraudStatus } from '@/lib/queries'

export const Route = createFileRoute('/admin/fraud/$scoreId')({
  component: FraudDetail,
})

function FraudDetail() {
  const { scoreId } = Route.useParams()
  const id = parseInt(scoreId)
  const navigate = useNavigate()
  
  const { data: scoreDetail, isLoading } = useFraudDetail(id)
  const { mutate: updateStatus, isPending } = useUpdateFraudStatus(id)

  if (isLoading) {
    return <div className="flex justify-center py-20"><LoadingSpinner /></div>
  }

  if (!scoreDetail) return <div>Score not found</div>

  const features = (() => {
    try {
      return scoreDetail.features_json ? JSON.parse(scoreDetail.features_json) : {}
    } catch {
      // features_json may be absent or malformed — render without it
      return {}
    }
  })()

  const handleUpdate = (status: string) => {
    updateStatus(status, {
      onSuccess: () => navigate({ to: '/admin/fraud' })
    })
  }

  return (
    <>
      <Header kicker="Integrity / Case file" title="Review Flagged Response">
        <Link to="/admin/fraud">
          <Button variant="ghost" size="sm">
            <ChevronLeft className="w-4 h-4 mr-2" />
            Back to Dashboard
          </Button>
        </Link>
      </Header>
      
      <PageContainer>
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          
          <div className="lg:col-span-2 space-y-6">
            <Card className="p-6">
              <div className="flex justify-between items-start mb-6">
                <div>
                  <h2 className="text-xl font-bold">{scoreDetail.enumerator_name}</h2>
                  <div className="h-2 w-48 bg-[var(--color-bg-secondary)] rounded-full overflow-hidden mt-2">
                    <motion.div 
                      className="h-full rounded-full"
                      initial={{ width: 0 }}
                      animate={{ width: `${scoreDetail.score * 100}%` }}
                      style={{ 
                        backgroundColor: scoreDetail.score < 0.3 ? 'var(--color-accent)' : scoreDetail.score < 0.7 ? 'var(--color-warning)' : 'var(--color-danger)'
                      }}
                      transition={{ duration: 0.5 }}
                    />
                  </div>
                </div>
                <div className="text-4xl font-mono font-bold text-[var(--color-text-primary)]">
                  {scoreDetail.score.toFixed(2)}
                </div>
              </div>

              <div className="bg-[var(--color-bg-tertiary)] p-4 rounded-xl border border-[var(--color-border)] mb-6 flex items-start">
                <BrainCircuit className="w-5 h-5 text-[var(--color-info)] mr-3 flex-shrink-0 mt-0.5" />
                <div>
                  <h4 className="text-sm font-semibold text-[var(--color-text-primary)] mb-1">AI Explanation</h4>
                  <p className="text-sm text-[var(--color-text-secondary)] leading-relaxed">
                    {scoreDetail.explanation || 'No explanation generated.'}
                  </p>
                </div>
              </div>

              <h3 className="font-semibold mb-4 border-b border-[var(--color-border)] pb-2">Feature Breakdown</h3>
              <div className="grid grid-cols-2 gap-4">
                {Object.entries(features).map(([key, value]) => (
                  <div key={key} className="bg-[var(--color-bg-primary)] border border-[var(--color-border)] p-3 rounded-lg">
                    <p className="text-xs text-[var(--color-text-muted)] mb-1 capitalize">{key.replace(/_/g, ' ')}</p>
                    <p className="font-mono text-[var(--color-text-primary)]">{Number(value).toFixed(3)}</p>
                  </div>
                ))}
              </div>
            </Card>
          </div>

          <div className="space-y-6">
            <Card className="p-6">
              <h3 className="font-semibold mb-4">Current Status</h3>
              <div className="mb-6">
                <StatusBadge status={scoreDetail.status} />
              </div>
              
              <div className="space-y-3">
                <Button 
                  className="w-full" 
                  variant="secondary"
                  onClick={() => handleUpdate('reviewed')}
                  loading={isPending}
                >
                  Mark as Reviewed
                </Button>
                <Button 
                  className="w-full bg-danger text-white hover:bg-[#b9453c]" 
                  onClick={() => handleUpdate('confirmed_fraud')}
                  loading={isPending}
                >
                  Confirm Fraud
                </Button>
                <Button 
                  className="w-full" 
                  variant="ghost"
                  onClick={() => handleUpdate('dismissed')}
                  loading={isPending}
                >
                  Dismiss Flag
                </Button>
              </div>
            </Card>
          </div>
          
        </div>
      </PageContainer>
    </>
  )
}
