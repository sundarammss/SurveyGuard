import { DatasetPrivacyPolicy } from '@/components/DatasetPrivacyPolicy'
import { DatasetPrivacyRun } from '@/components/DatasetPrivacyRun'
import { useState } from 'react'
import { createFileRoute } from '@tanstack/react-router'
import { Header } from '@/components/layout/Header'
import { PageContainer } from '@/components/layout/PageContainer'
import { Button } from '@/components/ui/Button'
import { Table } from '@/components/ui/Table'
import { Badge } from '@/components/ui/Badge'
import { Card } from '@/components/ui/Card'
import { Modal } from '@/components/ui/Modal'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { EmptyState } from '@/components/ui/EmptyState'
import { useToast } from '@/components/ui/Toast'
import {
  UploadCloud,
  FileSpreadsheet,
  Play,
  Trash2,
  AlertTriangle,
  Eye,
  ShieldCheck,
} from 'lucide-react'
import {
  useDatasets,
  useUploadDataset,
  usePurgeDataset,
} from '@/lib/queries'
import type { AnonymizationRun, DatasetColumnMappingItem, UploadedDataset } from '@/lib/schemas'
import { api } from '@/lib/api'

export const Route = createFileRoute('/admin/datasets/')({
  component: DatasetsPage,
})

function DatasetsPage() {
  const { showToast } = useToast()
  const { data, isLoading } = useDatasets()
  const [isUploadOpen, setIsUploadOpen] = useState(false)
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const { mutate: uploadFile, isPending: isUploading } = useUploadDataset()
  const [policyDataset, setPolicyDataset] = useState<{ id: number; mappings?: DatasetColumnMappingItem[] } | null>(null)
  const [purgeTarget, setPurgeTarget] = useState<UploadedDataset | null>(null)
  const { mutate: purgeDataset, isPending: isPurging } = usePurgeDataset()
  const [viewRunId, setViewRunId] = useState<number | null>(null)
  const [isLoadingResults, setIsLoadingResults] = useState(false)

  // Handle file select & upload
  const handleUpload = () => {
    if (!selectedFile) return
    uploadFile(selectedFile, {
      onSuccess: (res) => {
        showToast({
          type: 'success',
          message: `Uploaded ${res.row_count} rows. Review the suggested classifications to continue.`,
        })
        setSelectedFile(null)
        setIsUploadOpen(false)
        setPolicyDataset({ id: res.dataset_id })
      },
      onError: (err: Error) => {
        showToast({
          type: 'error',
          message: err.message || 'Failed to upload dataset',
        })
      },
    })
  }

  // Purge dataset
  const handlePurge = () => {
    if (!purgeTarget) return
    purgeDataset(purgeTarget.id, {
      onSuccess: () => {
        showToast({
          type: 'success',
          message: `Raw pre-anonymization rows for '${purgeTarget.filename}' purged.`,
        })
        setPurgeTarget(null)
      },
      onError: (err: Error) => {
        showToast({
          type: 'error',
          message: err.message || 'Failed to purge dataset',
        })
      },
    })
  }

  // View anonymization results for dataset
  const handleViewResults = async (datasetId: number) => {
    setIsLoadingResults(true)
    try {
      const runs = await api.get<AnonymizationRun[]>(`/api/anonymization-runs?dataset_id=${datasetId}&limit=1`)
      if (!runs.length) {
        showToast({ type: 'error', message: 'No anonymization job found for this dataset.' })
        return
      }
      setViewRunId(runs[0].id)
    } catch (err) {
      showToast({
        type: 'error',
        message: err instanceof Error ? err.message : 'Failed to fetch anonymization results',
      })
    } finally {
      setIsLoadingResults(false)
    }
  }

  return (
    <>
      <Header kicker="Field data / Intake" title="External Datasets">
        <Button size="sm" onClick={() => setIsUploadOpen(true)}>
          <UploadCloud className="w-4 h-4 mr-2" />
          Upload CSV / Excel
        </Button>
      </Header>

      <PageContainer>
        {/* Banner Info */}
        <Card className="mb-6 border-l-4 border-l-[var(--color-accent)] bg-[var(--color-bg-tertiary)]/50">
          <div className="flex items-start justify-between">
            <div className="flex items-start space-x-3">
              <ShieldCheck className="w-6 h-6 text-[var(--color-accent)] mt-1 shrink-0" />
              <div>
                <h3 className="font-semibold text-lg text-[var(--color-text-primary)]">
                  External Data Anonymization Pipeline
                </h3>
                <p className="text-sm text-[var(--color-text-secondary)] mt-1">
                  Profile CSV and Excel datasets, configure privacy thresholds, and review validation results before export.
                </p>
              </div>
            </div>
          </div>
        </Card>

        {/* Datasets List */}
        {isLoading ? (
          <div className="flex justify-center py-20">
            <LoadingSpinner />
          </div>
        ) : !data?.items || data.items.length === 0 ? (
          <EmptyState
            icon={UploadCloud}
            title="No External Datasets Uploaded"
            description="Upload a CSV or Excel dataset to configure an anonymization job."
            action={{
              label: "Upload CSV / Excel",
              onClick: () => setIsUploadOpen(true),
            }}
          />
        ) : (
          <Table
            keyExtractor={(item: UploadedDataset) => item.id}
            columns={[
              {
                key: 'filename',
                header: 'Dataset File',
                render: (item: UploadedDataset) => (
                  <div className="flex items-center space-x-3">
                    <FileSpreadsheet className="w-5 h-5 text-[var(--color-accent)]" />
                    <div>
                      <span className="font-medium text-[var(--color-text-primary)] block">
                        {item.filename}
                      </span>
                      <span className="text-xs text-[var(--color-text-muted)]">
                        ID: #{item.id} • {(item.column_names || []).length} columns
                      </span>
                    </div>
                  </div>
                ),
              },
              {
                key: 'row_count',
                header: 'Rows',
                render: (item: UploadedDataset) => (
                  <span className="text-sm text-[var(--color-text-secondary)] font-mono">
                    {item.row_count.toLocaleString()} rows
                  </span>
                ),
              },
              {
                key: 'status',
                header: 'Status',
                render: (item: UploadedDataset) => {
                  return item.status === 'purged'
                    ? <Badge variant="neutral">Purged</Badge>
                    : <Badge variant="success">Available</Badge>
                },
              },
              {
                key: 'created_at',
                header: 'Uploaded Date',
                render: (item: UploadedDataset) => (
                  <span className="text-xs text-[var(--color-text-muted)]">
                    {item.created_at ? new Date(item.created_at).toLocaleString() : 'N/A'}
                  </span>
                ),
              },
              {
                key: 'actions',
                header: 'Actions',
                render: (item: UploadedDataset) => (
                  <div className="flex items-center space-x-2 justify-end">
                    {item.status !== 'purged' && (
                      <Button size="sm" onClick={() => setPolicyDataset(item)}>
                        <Play className="w-4 h-4 mr-1" />
                        Configure privacy
                      </Button>
                    )}

                    <Button size="sm" variant="secondary" onClick={() => handleViewResults(item.id)}
                      disabled={isLoadingResults}>
                      <Eye className="w-4 h-4 mr-1" />
                      Jobs
                    </Button>

                    {item.status !== 'purged' && (
                      <Button
                        size="sm"
                        variant="danger"
                        onClick={() => setPurgeTarget(item)}
                        title="Purge Raw Data"
                      >
                        <Trash2 className="w-4 h-4" />
                      </Button>
                    )}
                  </div>
                ),
              },
            ]}
            data={data.items}
          />
        )}
      </PageContainer>

      {/* 1. Upload Modal */}
      <Modal open={isUploadOpen} onClose={() => setIsUploadOpen(false)} title="Upload External Dataset">
        <div className="space-y-4">
          <div className="border-2 border-dashed border-[var(--color-border)] rounded-xl p-8 text-center hover:border-[var(--color-accent)] transition-colors">
            <UploadCloud className="w-12 h-12 text-[var(--color-text-muted)] mx-auto mb-3" />
            <p className="text-sm text-[var(--color-text-primary)] font-medium">
              Select a CSV or Excel file to upload
            </p>
            <p className="text-xs text-[var(--color-text-muted)] mt-1">
              CSV or .xlsx · Up to 10,000 rows and 10 MiB
            </p>
            <input
              type="file"
              accept=".csv,.xlsx"
              onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
              className="mt-4 text-xs text-[var(--color-text-secondary)] file:mr-4 file:py-2 file:px-4 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-[var(--color-accent-muted)] file:text-[var(--color-accent)] hover:file:bg-[var(--color-accent)] hover:file:text-white"
            />
          </div>

          {selectedFile && (
            <div className="p-3 bg-[var(--color-bg-tertiary)] rounded-lg text-xs flex justify-between items-center text-[var(--color-text-secondary)]">
              <span>Selected: <strong>{selectedFile.name}</strong></span>
              <span>{(selectedFile.size / 1024).toFixed(1)} KB</span>
            </div>
          )}

          <div className="flex justify-end space-x-3 pt-4 border-t border-[var(--color-border)]">
            <Button variant="secondary" onClick={() => setIsUploadOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" onClick={handleUpload} disabled={!selectedFile || isUploading}>
              {isUploading ? <LoadingSpinner /> : 'Upload & Parse'}
            </Button>
          </div>
        </div>
      </Modal>

      <Modal open={!!policyDataset} onClose={() => setPolicyDataset(null)} size="lg" title="Dataset privacy policy">
        {policyDataset && (
          <DatasetPrivacyPolicy key={policyDataset.id} datasetId={policyDataset.id} mappings={policyDataset.mappings}
            onStarted={(run) => {
              setPolicyDataset(null)
              setViewRunId(run.id)
            }} />
        )}
      </Modal>

      {/* 4. Purge Modal */}
      <Modal open={!!purgeTarget} onClose={() => setPurgeTarget(null)} title="Purge Raw Dataset Rows">
        <div className="space-y-4">
          <div className="flex items-center space-x-3 text-warning">
            <AlertTriangle className="w-6 h-6 shrink-0" />
            <p className="text-sm font-medium">
              Are you sure you want to purge raw data for '{purgeTarget?.filename}'?
            </p>
          </div>
          <p className="text-xs text-[var(--color-text-secondary)]">
            This will permanently delete all raw pre-anonymization rows from database storage for privacy compliance. The dataset status will be updated to <strong>Purged</strong>.
          </p>
          <div className="flex justify-end space-x-3 pt-4 border-t border-[var(--color-border)]">
            <Button variant="secondary" onClick={() => setPurgeTarget(null)}>
              Cancel
            </Button>
            <Button variant="danger" onClick={handlePurge} disabled={isPurging}>
              {isPurging ? <LoadingSpinner /> : 'Purge Raw Data'}
            </Button>
          </div>
        </div>
      </Modal>

      <Modal open={!!viewRunId} onClose={() => setViewRunId(null)} size="lg" title={`Privacy job #${viewRunId}`}>
        {viewRunId && <DatasetPrivacyRun runId={viewRunId} onSelect={setViewRunId} />}
      </Modal>
    </>
  )
}
