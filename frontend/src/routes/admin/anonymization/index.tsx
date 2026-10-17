import { useState } from 'react'
import { createFileRoute, Link } from '@tanstack/react-router'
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
  ShieldCheck,
  ClipboardList,
  UploadCloud,
  FileSpreadsheet,
  Settings,
  Play,
  Trash2,
  AlertTriangle,
  Eye,
  Download,
  Lock,
  ArrowRight,
  Database,
} from 'lucide-react'
import {
  useSurveys,
  useDatasets,
  useUploadDataset,
  useSaveDatasetMapping,
  useStartDatasetAnonymizationRun,
  usePurgeDataset,
  useSurveyResponses,
  useLatestAnonymizationRun,
} from '@/lib/queries'
import type {
  Survey,
  UploadedDataset,
  DatasetRole,
  DatasetColumnMappingItem,
  DatasetUploadResponse,
} from '@/lib/schemas'
import { api } from '@/lib/api'

export const Route = createFileRoute('/admin/anonymization/')({
  component: UnifiedAnonymizationPage,
})

const ROLE_OPTIONS: { role: DatasetRole; label: string; desc: string }[] = [
  { role: 'quasi_identifier', label: 'Quasi-Identifier', desc: 'Grouped for K-Anonymity (Age, Gender, ZIP)' },
  { role: 'free_text', label: 'Free Text PII', desc: 'Redacted using Presidio HTTP AI engine' },
  { role: 'direct_identifier', label: 'Direct Identifier', desc: 'Dropped completely from output (Name, SSN)' },
  { role: 'gps_lat', label: 'GPS Latitude', desc: 'Generalized to 1 decimal place' },
  { role: 'gps_lon', label: 'GPS Longitude', desc: 'Generalized to 1 decimal place' },
  { role: 'date', label: 'Date', desc: 'Truncated to date-only' },
  { role: 'duration_seconds', label: 'Duration (Seconds)', desc: 'Bucketized into ranges (0-5m, 5-10m...)' },
  { role: 'sensitive', label: 'Sensitive', desc: 'Passed through unchanged (Medical code)' },
  { role: 'ignore', label: 'Ignore', desc: 'Passed through unchanged' },
]

function UnifiedAnonymizationPage() {
  const [activeTab, setActiveTab] = useState<'surveys' | 'datasets'>('surveys')

  return (
    <>
      <Header title="Anonymization Hub" />

      <PageContainer>
        {/* Banner Info */}
        <Card className="mb-6 border-l-4 border-l-[var(--color-accent)] bg-gradient-to-r from-[var(--color-bg-secondary)] to-[var(--color-bg-tertiary)]">
          <div className="flex items-start space-x-3">
            <ShieldCheck className="w-6 h-6 text-[var(--color-accent)] mt-1 shrink-0" />
            <div>
              <h3 className="font-semibold text-lg text-[var(--color-text-primary)]">
                Privacy-Preserving Anonymization Pipeline
              </h3>
              <p className="text-sm text-[var(--color-text-secondary)] mt-1">
                Enforce K-Anonymity, L-Diversity, PII Redaction (via Presidio AI), GPS Generalization, and Differential Privacy Noise (OpenDP) across both internal survey responses and external dataset releases.
              </p>
            </div>
          </div>
        </Card>

        {/* Navigation Tabs */}
        <div className="flex border-b border-[var(--color-border)] mb-6">
          <button
            onClick={() => setActiveTab('surveys')}
            className={`flex items-center space-x-2 py-3 px-5 font-medium text-sm border-b-2 transition-colors ${
              activeTab === 'surveys'
                ? 'border-[var(--color-accent)] text-[var(--color-accent)]'
                : 'border-transparent text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]'
            }`}
          >
            <ClipboardList className="w-4 h-4" />
            <span>Platform Surveys</span>
          </button>
          <button
            onClick={() => setActiveTab('datasets')}
            className={`flex items-center space-x-2 py-3 px-5 font-medium text-sm border-b-2 transition-colors ${
              activeTab === 'datasets'
                ? 'border-[var(--color-accent)] text-[var(--color-accent)]'
                : 'border-transparent text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]'
            }`}
          >
            <Database className="w-4 h-4" />
            <span>External Datasets</span>
          </button>
        </div>

        {/* Tab Content */}
        {activeTab === 'surveys' ? <SurveyAnonymizationTab /> : <ExternalDatasetsTab />}
      </PageContainer>
    </>
  )
}

// ---------------------------------------------------------------------------
// Tab 1: Platform Surveys Anonymization
// ---------------------------------------------------------------------------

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

// ---------------------------------------------------------------------------
// Tab 2: External CSV/Excel Datasets Anonymization & DP Demo
// ---------------------------------------------------------------------------

function ExternalDatasetsTab() {
  const { showToast } = useToast()
  const [page] = useState(1)
  const { data, isLoading } = useDatasets(page, 20)

  // Upload modal state
  const [isUploadOpen, setIsUploadOpen] = useState(false)
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const { mutate: uploadFile, isPending: isUploading } = useUploadDataset()

  // Active dataset for mapping / run / results
  const [activeDatasetId, setActiveDatasetId] = useState<number | null>(null)
  const [uploadedPreview, setUploadedPreview] = useState<DatasetUploadResponse | null>(null)

  // Mapping state
  const [isMappingOpen, setIsMappingOpen] = useState(false)
  const [columnRoles, setColumnRoles] = useState<Record<string, DatasetRole>>({})
  const { mutate: saveMapping, isPending: isSavingMapping } = useSaveDatasetMapping(activeDatasetId || 0)

  // Run state
  const [isRunOpen, setIsRunOpen] = useState(false)
  const [kThreshold, setKThreshold] = useState(3)
  const { mutate: startRun, isPending: isStartingRun } = useStartDatasetAnonymizationRun(activeDatasetId || 0)

  // Purge state
  const [purgeTarget, setPurgeTarget] = useState<UploadedDataset | null>(null)
  const { mutate: purgeDataset, isPending: isPurging } = usePurgeDataset()

  // Results state
  const [viewRunId, setViewRunId] = useState<number | null>(null)
  const [runResults, setRunResults] = useState<any>(null)
  const [isLoadingResults, setIsLoadingResults] = useState(false)

  // Handle file select & upload
  const handleUpload = () => {
    if (!selectedFile) return
    uploadFile(selectedFile, {
      onSuccess: (res) => {
        showToast({
          type: 'success',
          message: `Uploaded '${res.filename}' with ${res.row_count} rows. Configure column mapping now.`,
        })
        setSelectedFile(null)
        setIsUploadOpen(false)
        setUploadedPreview(res)
        setActiveDatasetId(res.dataset_id)

        // Initialize default column roles
        const initialRoles: Record<string, DatasetRole> = {}
        res.column_names.forEach((col) => {
          const lower = col.toLowerCase()
          if (lower.includes('name') || lower.includes('ssn') || lower.includes('phone') || lower.includes('email')) {
            initialRoles[col] = 'direct_identifier'
          } else if (lower.includes('lat')) {
            initialRoles[col] = 'gps_lat'
          } else if (lower.includes('lon') || lower.includes('lng')) {
            initialRoles[col] = 'gps_lon'
          } else if (lower.includes('comment') || lower.includes('text') || lower.includes('feedback') || lower.includes('answer')) {
            initialRoles[col] = 'free_text'
          } else if (lower.includes('date') || lower.includes('time')) {
            initialRoles[col] = 'date'
          } else if (lower.includes('duration') || lower.includes('sec')) {
            initialRoles[col] = 'duration_seconds'
          } else {
            initialRoles[col] = 'quasi_identifier'
          }
        })
        setColumnRoles(initialRoles)
        setIsMappingOpen(true)
      },
      onError: (err: any) => {
        showToast({
          type: 'error',
          message: err.message || 'Failed to upload dataset',
        })
      },
    })
  }

  // Open mapping for existing dataset
  const openMappingForDataset = (ds: UploadedDataset) => {
    setActiveDatasetId(ds.id)
    setUploadedPreview(null)
    const existingRoles: Record<string, DatasetRole> = {}
    if (ds.mappings && ds.mappings.length > 0) {
      ds.mappings.forEach((m) => {
        existingRoles[m.column_name] = m.role
      })
    } else {
      ds.column_names.forEach((col) => {
        existingRoles[col] = 'quasi_identifier'
      })
    }
    setColumnRoles(existingRoles)
    setIsMappingOpen(true)
  }

  // Submit mapping
  const handleSaveMapping = () => {
    if (!activeDatasetId) return
    const mappings: DatasetColumnMappingItem[] = Object.entries(columnRoles).map(([col, role]) => ({
      column_name: col,
      role,
    }))

    // Client-side validations
    const gpsLatCount = Object.values(columnRoles).filter((r) => r === 'gps_lat').length
    const gpsLonCount = Object.values(columnRoles).filter((r) => r === 'gps_lon').length

    if (gpsLatCount > 1 || gpsLonCount > 1) {
      showToast({
        type: 'error',
        message: 'At most one column can be mapped as GPS Latitude and one as GPS Longitude.',
      })
      return
    }

    if ((gpsLatCount === 1 && gpsLonCount === 0) || (gpsLatCount === 0 && gpsLonCount === 1)) {
      showToast({
        type: 'error',
        message: 'GPS Latitude and Longitude must be mapped as a pair. You cannot map one without the other.',
      })
      return
    }

    saveMapping(mappings, {
      onSuccess: () => {
        showToast({
          type: 'success',
          message: 'Column mapping saved. Dataset is ready for anonymization.',
        })
        setIsMappingOpen(false)
      },
      onError: (err: any) => {
        showToast({
          type: 'error',
          message: err.message || 'Failed to save column mapping',
        })
      },
    })
  }

  // Trigger anonymization run
  const handleStartRun = () => {
    if (!activeDatasetId) return
    startRun(
      { k_threshold: kThreshold },
      {
        onSuccess: (run) => {
          showToast({
            type: 'success',
            message: `Anonymization job #${run.id} queued. Monitor progress in top notification panel.`,
          })
          setIsRunOpen(false)
        },
        onError: (err: any) => {
          showToast({
            type: 'error',
            message: err.message || 'Failed to start anonymization run',
          })
        },
      }
    )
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
      onError: (err: any) => {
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
      const runs: any[] = await api.get('/api/anonymization-runs')
      const datasetRun = runs.find((r) => r.dataset_id === datasetId && r.status === 'completed')
      if (!datasetRun) {
        showToast({
          type: 'error',
          message: 'No completed anonymization run found for this dataset.',
        })
        setIsLoadingResults(false)
        return
      }
      setViewRunId(datasetRun.id)
      const res = await api.get(`/api/anonymization-runs/${datasetRun.id}/results?page=1&page_size=20`)
      setRunResults(res)
    } catch (err: any) {
      showToast({
        type: 'error',
        message: err.message || 'Failed to fetch anonymization results',
      })
    } finally {
      setIsLoadingResults(false)
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <div>
          <h3 className="text-base font-semibold text-[var(--color-text-primary)]">
            External File Uploads
          </h3>
          <p className="text-xs text-[var(--color-text-muted)]">
            Upload CSV/Excel files (up to 10,000 rows) to run K-Anonymity & Differential Privacy simulations.
          </p>
        </div>
        <Button size="sm" onClick={() => setIsUploadOpen(true)}>
          <UploadCloud className="w-4 h-4 mr-2" />
          Upload CSV / Excel
        </Button>
      </div>

      {isLoading ? (
        <div className="flex justify-center py-20">
          <LoadingSpinner />
        </div>
      ) : !data?.items || data.items.length === 0 ? (
        <EmptyState
          icon={UploadCloud}
          title="No External Datasets Uploaded"
          description="Upload raw CSV/Excel survey files to run them through the privacy-preserving anonymization pipeline."
          action={{
            label: 'Upload CSV / Excel',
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
                if (item.status === 'ready') return <Badge variant="success">Ready to Anonymize</Badge>
                if (item.status === 'pending_mapping') return <Badge variant="warning">Pending Mapping</Badge>
                return <Badge variant="neutral">Purged</Badge>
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
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => openMappingForDataset(item)}
                      title="Configure Column Roles"
                    >
                      <Settings className="w-4 h-4 mr-1" />
                      Map Roles
                    </Button>
                  )}

                  {item.status === 'ready' && (
                    <Button
                      size="sm"
                      variant="primary"
                      onClick={() => {
                        setActiveDatasetId(item.id)
                        setIsRunOpen(true)
                      }}
                      title="Start Anonymization Job"
                    >
                      <Play className="w-4 h-4 mr-1" />
                      Run Pipeline
                    </Button>
                  )}

                  {item.status === 'ready' && (
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => handleViewResults(item.id)}
                      disabled={isLoadingResults}
                    >
                      <Eye className="w-4 h-4 mr-1" />
                      Results
                    </Button>
                  )}

                  {item.status === 'ready' && (
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => window.open(`/api/datasets/${item.id}/anonymized/download?format=csv`, '_blank')}
                      title="Download Anonymized Release"
                    >
                      <Download className="w-4 h-4 mr-1" />
                      Download
                    </Button>
                  )}

                  {item.status !== 'purged' && (
                    <Link
                      to="/admin/datasets/$datasetId/synthetic-demo"
                      params={{ datasetId: String(item.id) }}
                      className="inline-flex items-center px-2.5 py-1.5 text-xs font-medium rounded-md border border-[var(--color-accent)]/40 bg-[var(--color-accent-muted)] text-[var(--color-accent)] hover:bg-[var(--color-accent)]/20 transition-colors gap-1"
                      title="DP Synthetic Distribution Demo"
                    >
                      <Lock className="w-3 h-3" />
                      DP Demo
                    </Link>
                  )}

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

      {/* Upload Modal */}
      <Modal open={isUploadOpen} onClose={() => setIsUploadOpen(false)} title="Upload External Dataset">
        <div className="space-y-4">
          <div className="border-2 border-dashed border-[var(--color-border)] rounded-xl p-8 text-center hover:border-[var(--color-accent)] transition-colors">
            <UploadCloud className="w-12 h-12 text-[var(--color-text-muted)] mx-auto mb-3" />
            <p className="text-sm text-[var(--color-text-primary)] font-medium">
              Select a CSV or Excel file to upload
            </p>
            <p className="text-xs text-[var(--color-text-muted)] mt-1">
              Supports .csv, .xlsx, .xls • Hard cap: max 10,000 rows
            </p>
            <input
              type="file"
              accept=".csv,.xlsx,.xls"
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

      {/* Column Role Mapping Modal */}
      <Modal
        open={isMappingOpen}
        onClose={() => setIsMappingOpen(false)}
        title={`Configure Column Roles — Dataset #${activeDatasetId}`}
      >
        <div className="space-y-4 max-h-[70vh] overflow-y-auto pr-1">
          <p className="text-xs text-[var(--color-text-secondary)]">
            Assign a privacy role to every column in the dataset. At least one column must be mapped as a <strong>Quasi-Identifier</strong> for K-Anonymity.
          </p>

          <div className="space-y-3">
            {Object.keys(columnRoles).map((col) => {
              const sampleVal = uploadedPreview?.preview_rows?.[0]?.[col] ?? 'Sample Data'
              return (
                <div
                  key={col}
                  className="p-3 bg-[var(--color-bg-tertiary)] rounded-lg border border-[var(--color-border)] flex flex-col md:flex-row md:items-center justify-between gap-3"
                >
                  <div className="min-w-0 flex-1">
                    <span className="font-medium text-sm text-[var(--color-text-primary)] block truncate">
                      {col}
                    </span>
                    <span className="text-xs text-[var(--color-text-muted)] truncate block">
                      Sample: <code className="text-emerald-400 font-mono">{String(sampleVal)}</code>
                    </span>
                  </div>

                  <select
                    value={columnRoles[col]}
                    onChange={(e) => setColumnRoles({ ...columnRoles, [col]: e.target.value as DatasetRole })}
                    className="bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-lg px-3 py-1.5 text-xs text-[var(--color-text-primary)] focus:outline-none focus:border-[var(--color-accent)]"
                  >
                    {ROLE_OPTIONS.map((opt) => (
                      <option key={opt.role} value={opt.role}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>
              )
            })}
          </div>

          <div className="flex justify-end space-x-3 pt-4 border-t border-[var(--color-border)]">
            <Button variant="secondary" onClick={() => setIsMappingOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" onClick={handleSaveMapping} disabled={isSavingMapping}>
              {isSavingMapping ? <LoadingSpinner /> : 'Save Column Mapping'}
            </Button>
          </div>
        </div>
      </Modal>

      {/* Run Pipeline Modal */}
      <Modal open={isRunOpen} onClose={() => setIsRunOpen(false)} title="Start Dataset Anonymization">
        <div className="space-y-4">
          <p className="text-sm text-[var(--color-text-secondary)]">
            This will trigger a Celery background job to anonymize dataset #{activeDatasetId} using the Presidio HTTP engine and generalize quasi-identifiers.
          </p>

          <div>
            <label className="block text-xs font-medium text-[var(--color-text-secondary)] mb-1">
              K-Anonymity Threshold (k)
            </label>
            <input
              type="number"
              min={2}
              max={20}
              value={kThreshold}
              onChange={(e) => setKThreshold(parseInt(e.target.value) || 3)}
              className="w-full bg-[var(--color-bg-tertiary)] border border-[var(--color-border)] rounded-lg px-3 py-2 text-sm text-[var(--color-text-primary)]"
            />
            <span className="text-xs text-[var(--color-text-muted)] mt-1 block">
              Every equivalence class will have at least {kThreshold} indistinguishable records.
            </span>
          </div>

          <div className="flex justify-end space-x-3 pt-4 border-t border-[var(--color-border)]">
            <Button variant="secondary" onClick={() => setIsRunOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" onClick={handleStartRun} disabled={isStartingRun}>
              {isStartingRun ? <LoadingSpinner /> : 'Start Anonymization Job'}
            </Button>
          </div>
        </div>
      </Modal>

      {/* Purge Modal */}
      <Modal open={!!purgeTarget} onClose={() => setPurgeTarget(null)} title="Purge Raw Dataset Rows">
        <div className="space-y-4">
          <div className="flex items-center space-x-3 text-amber-400">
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

      {/* Results Modal */}
      <Modal
        open={!!viewRunId}
        onClose={() => setViewRunId(null)}
        title={`Anonymized Dataset Results — Run #${viewRunId}`}
      >
        <div className="space-y-4 max-h-[70vh] overflow-y-auto pr-1">
          {runResults ? (
            <div>
              <div className="flex items-center justify-between bg-[var(--color-bg-tertiary)] p-3 rounded-lg border border-[var(--color-border)] mb-3">
                <span className="text-xs font-medium text-[var(--color-text-primary)]">Download Anonymized Release</span>
                <div className="flex space-x-2">
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() => window.open(`/api/anonymization-runs/${viewRunId}/download?format=csv`, '_blank')}
                  >
                    <Download className="w-3.5 h-3.5 mr-1" />
                    CSV
                  </Button>
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() => window.open(`/api/anonymization-runs/${viewRunId}/download?format=json`, '_blank')}
                  >
                    <Download className="w-3.5 h-3.5 mr-1" />
                    JSON
                  </Button>
                </div>
              </div>

              <div className="text-xs text-[var(--color-text-secondary)] mb-3 flex justify-between">
                <span>Total Anonymized Records: <strong>{runResults.total}</strong></span>
                <span>Presidio Redaction Failures: <strong>{runResults.redaction_failed_count}</strong></span>
              </div>

              <div className="space-y-2">
                {runResults.items?.slice(0, 10).map((item: any) => (
                  <div
                    key={item.id}
                    className="p-3 bg-[var(--color-bg-tertiary)] rounded-lg text-xs border border-[var(--color-border)] font-mono"
                  >
                    <div className="text-[var(--color-accent)] font-semibold mb-1">
                      Equivalence Key: {item.equivalence_class_key?.substring(0, 16)}...
                    </div>
                    <pre className="text-[var(--color-text-primary)] whitespace-pre-wrap overflow-x-auto">
                      {JSON.stringify(item.anonymized_payload, null, 2)}
                    </pre>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <div className="flex justify-center py-10">
              <LoadingSpinner />
            </div>
          )}
        </div>
      </Modal>
    </div>
  )
}
