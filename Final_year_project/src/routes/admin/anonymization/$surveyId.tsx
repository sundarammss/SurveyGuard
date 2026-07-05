import { createFileRoute } from '@tanstack/react-router'
import { useState } from 'react'
import { Header } from '@/components/layout/Header'
import { PageContainer } from '@/components/layout/PageContainer'
import { Card } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { Tabs } from '@/components/ui/Tabs'
import { Table } from '@/components/ui/Table'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { Lock, AlertTriangle } from 'lucide-react'
import { useRawResponses, useAnonymizedData, useGenerateAnonymized } from '@/lib/queries'

export const Route = createFileRoute('/admin/anonymization/$surveyId')({
  component: AnonymizationDashboard,
})

function AnonymizationDashboard() {
  const { surveyId } = Route.useParams()
  const id = parseInt(surveyId)
  
  const [activeTab, setActiveTab] = useState('anonymized')
  
  const { data: rawResponses, isLoading: isRawLoading } = useRawResponses(id)
  const { data: anonymizedData, isLoading: isAnonLoading } = useAnonymizedData(id)
  const { mutate: generateAnon, isPending: isGenerating } = useGenerateAnonymized(id)

  const hasAnonymizedData = anonymizedData && anonymizedData.length > 0

  return (
    <>
      <Header title="Data Protection & Anonymization">
        <Button 
          onClick={() => generateAnon()} 
          loading={isGenerating}
          size="sm"
        >
          <Lock className="w-4 h-4 mr-2" />
          Generate Release
        </Button>
      </Header>
      
      <PageContainer>
        <div className="mb-6">
          <Tabs
            tabs={[
              { id: 'anonymized', label: 'Anonymized Release (Safe)' },
              { id: 'raw', label: 'Raw Data (Restricted)' }
            ]}
            activeTab={activeTab}
            onChange={setActiveTab}
          />
        </div>

        {activeTab === 'anonymized' && (
          <div className="space-y-4">
            {!hasAnonymizedData && !isAnonLoading ? (
              <Card className="p-12 text-center border-dashed">
                <Lock className="w-12 h-12 text-[var(--color-text-muted)] mx-auto mb-4" />
                <h3 className="text-xl font-semibold mb-2">No Anonymized Release Yet</h3>
                <p className="text-[var(--color-text-secondary)] mb-6">
                  Click 'Generate Release' to apply k-anonymity and generalization rules to the raw response data.
                </p>
                <Button onClick={() => generateAnon()} loading={isGenerating}>
                  Generate Now
                </Button>
              </Card>
            ) : isAnonLoading ? (
              <div className="flex justify-center py-20"><LoadingSpinner /></div>
            ) : (
              <Card className="p-0 overflow-hidden">
                <div className="p-4 bg-[var(--color-info-muted)] text-[var(--color-info)] border-b border-[var(--color-border)] flex items-center">
                  <Lock className="w-5 h-5 mr-3" />
                  <span className="text-sm font-medium">This data has been generalized (e.g. GPS to district level, ages to buckets) and is safe for analytical release.</span>
                </div>
                <Table
                  keyExtractor={(item: any) => item.id}
                  columns={[
                    { key: 'id', header: 'Record ID' },
                    { key: 'risk', header: 'Risk Metric' },
                    { key: 'data', header: 'Generalized Data Preview' }
                  ]}
                  data={(anonymizedData || []).map((d: any) => ({
                    id: `ANON-${d.id}`,
                    risk: <span className="font-mono">{d.risk_metric.toFixed(3)}</span>,
                    data: <div className="text-xs font-mono truncate max-w-lg text-[var(--color-text-secondary)]">{d.generalized_fields_json}</div>
                  }))}
                />
              </Card>
            )}
          </div>
        )}

        {activeTab === 'raw' && (
          <div className="space-y-4">
            <div className="bg-[var(--color-danger-muted)] border border-[var(--color-danger)] rounded-xl p-4 flex items-start">
              <AlertTriangle className="w-5 h-5 text-[var(--color-danger)] mr-3 flex-shrink-0 mt-0.5" />
              <div>
                <h4 className="text-sm font-bold text-[var(--color-danger)]">Restricted Access</h4>
                <p className="text-sm text-[var(--color-danger)] opacity-80 mt-1">
                  This table contains raw, un-anonymized PII including exact GPS coordinates. Do not export this view.
                </p>
              </div>
            </div>
            
            <Card className="p-0 overflow-hidden">
              {isRawLoading ? (
                <div className="flex justify-center py-20"><LoadingSpinner /></div>
              ) : (
                <Table
                  keyExtractor={(item: any) => item.id}
                  columns={[
                    { key: 'id', header: 'Resp ID' },
                    { key: 'enumerator', header: 'Enumerator' },
                    { key: 'gps', header: 'Exact GPS' },
                    { key: 'duration', header: 'Duration' }
                  ]}
                  data={(rawResponses || []).map((r: any) => ({
                    id: r.id,
                    enumerator: r.enumerator_name,
                    gps: <span className="font-mono text-xs">{r.gps_lat.toFixed(6)}, {r.gps_lng.toFixed(6)}</span>,
                    duration: `${r.duration_seconds.toFixed(0)}s`
                  }))}
                />
              )}
            </Card>
          </div>
        )}
      </PageContainer>
    </>
  )
}
