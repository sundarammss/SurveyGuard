import { createFileRoute } from '@tanstack/react-router'
import { useState, useEffect, useRef } from 'react'
import { Header } from '@/components/layout/Header'
import { PageContainer } from '@/components/layout/PageContainer'
import { Tabs } from '@/components/ui/Tabs'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { Table } from '@/components/ui/Table'
import { Badge } from '@/components/ui/Badge'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { Modal } from '@/components/ui/Modal'
import { FlowEditor } from '@/components/survey-builder/FlowEditor'
import { Sparkles, Plus, Trash2, Pencil, X, Check, GripVertical, MapPin, Clock, Calendar, User, ClipboardList } from 'lucide-react'
import { useSurvey, useSurveyResponses, useDeleteQuestion, useUpdateQuestion, useAddQuestion, useResponseDetail } from '@/lib/queries'
import type { Question } from '@/lib/schemas'

export const Route = createFileRoute('/admin/surveys/$surveyId')({
  component: SurveyDetail,
})

// ─── Types ────────────────────────────────────────────────────────────────────
type QuestionType = 'single_select' | 'multi_select' | 'free_text'

interface QuestionFormState {
  text: string
  type: QuestionType
  order: number
  options: string[]       // parsed from options_json for editing
  ai_generated: boolean
}

const BLANK_FORM: QuestionFormState = {
  text: '',
  type: 'single_select',
  order: 1,
  options: ['', ''],
  ai_generated: false,
}

// ─── Helpers ──────────────────────────────────────────────────────────────────
function questionToForm(q: Question): QuestionFormState {
  let options: string[] = []
  try {
    options = q.options_json ? JSON.parse(q.options_json) : []
  } catch { /* */ }
  return {
    text: q.text,
    type: q.type,
    order: q.order,
    options: options.length ? options : ['', ''],
    ai_generated: q.ai_generated ?? false,
  }
}

function formToPayload(form: QuestionFormState) {
  const needsOptions = form.type === 'single_select' || form.type === 'multi_select'
  const validOptions = form.options.map(o => o.trim()).filter(Boolean)
  return {
    text: form.text.trim(),
    type: form.type,
    order: form.order,
    options_json: needsOptions && validOptions.length ? JSON.stringify(validOptions) : null,
    ai_generated: form.ai_generated,
  }
}

// ─── QuestionModal ────────────────────────────────────────────────────────────
interface QuestionModalProps {
  mode: 'add' | 'edit'
  initial: QuestionFormState
  isLoading: boolean
  onSave: (data: QuestionFormState) => void
  onClose: () => void
}

function QuestionModal({ mode, initial, isLoading, onSave, onClose }: QuestionModalProps) {
  const [form, setForm] = useState<QuestionFormState>(initial)
  const textRef = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    textRef.current?.focus()
  }, [])

  const set = <K extends keyof QuestionFormState>(key: K, val: QuestionFormState[K]) =>
    setForm(f => ({ ...f, [key]: val }))

  const updateOption = (idx: number, val: string) =>
    set('options', form.options.map((o, i) => i === idx ? val : o))

  const addOption = () => set('options', [...form.options, ''])

  const removeOption = (idx: number) =>
    set('options', form.options.filter((_, i) => i !== idx))

  const needsOptions = form.type === 'single_select' || form.type === 'multi_select'

  const canSave =
    form.text.trim().length >= 3 &&
    (!needsOptions || form.options.filter(o => o.trim()).length >= 2)

  const TYPE_OPTIONS: { value: QuestionType; label: string; desc: string }[] = [
    { value: 'single_select', label: 'Single Select', desc: 'One answer from a list' },
    { value: 'multi_select', label: 'Multi Select', desc: 'Multiple answers from a list' },
    { value: 'free_text', label: 'Free Text', desc: 'Open-ended text answer' },
  ]

  return (
    /* Backdrop */
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
      style={{ background: 'rgba(0,0,0,0.6)', backdropFilter: 'blur(4px)' }}
      onClick={(e) => { if (e.target === e.currentTarget) onClose() }}
    >
      <div
        className="w-full max-w-xl bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-2xl overflow-hidden shadow-2xl"
        style={{ maxHeight: '90vh', display: 'flex', flexDirection: 'column' }}
      >
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-[var(--color-border)] bg-[var(--color-bg-tertiary)] flex-shrink-0">
          <h2 className="text-base font-semibold text-[var(--color-text-primary)]">
            {mode === 'add' ? 'Add New Question' : 'Edit Question'}
          </h2>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)] hover:bg-[var(--color-bg-hover)] transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Body — scrollable */}
        <div className="flex-1 overflow-y-auto px-6 py-5 space-y-5">

          {/* Question text */}
          <div className="space-y-1.5">
            <label className="text-sm font-medium text-[var(--color-text-secondary)]">
              Question Text <span className="text-[var(--color-danger)]">*</span>
            </label>
            <textarea
              ref={textRef}
              value={form.text}
              onChange={e => set('text', e.target.value)}
              rows={3}
              placeholder="e.g. What is your primary source of drinking water?"
              className="w-full rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-tertiary)] px-3.5 py-2.5 text-sm text-[var(--color-text-primary)] placeholder:text-[var(--color-text-muted)] focus:outline-none focus:ring-2 focus:ring-[var(--color-accent)]/40 focus:border-[var(--color-accent)] resize-none transition-all"
            />
            <p className="text-xs text-[var(--color-text-muted)]">{form.text.trim().length} chars (min 3)</p>
          </div>

          {/* Type selector */}
          <div className="space-y-1.5">
            <label className="text-sm font-medium text-[var(--color-text-secondary)]">
              Question Type <span className="text-[var(--color-danger)]">*</span>
            </label>
            <div className="grid grid-cols-3 gap-2">
              {TYPE_OPTIONS.map(opt => (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => set('type', opt.value)}
                  className={`
                    flex flex-col items-start px-3 py-2.5 rounded-xl border text-left transition-all duration-150
                    ${form.type === opt.value
                      ? 'border-[var(--color-accent)] bg-[var(--color-accent-muted)] text-[var(--color-accent)]'
                      : 'border-[var(--color-border)] bg-[var(--color-bg-tertiary)] text-[var(--color-text-secondary)] hover:border-[var(--color-border-light)]'
                    }
                  `}
                >
                  <span className="text-xs font-semibold">{opt.label}</span>
                  <span className="text-[10px] mt-0.5 opacity-70">{opt.desc}</span>
                </button>
              ))}
            </div>
          </div>

          {/* Order */}
          <div className="space-y-1.5">
            <label className="text-sm font-medium text-[var(--color-text-secondary)]">
              Order / Position
            </label>
            <input
              type="number"
              min={0}
              value={form.order}
              onChange={e => set('order', Math.max(0, parseInt(e.target.value) || 0))}
              className="w-24 rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-tertiary)] px-3.5 py-2 text-sm text-[var(--color-text-primary)] focus:outline-none focus:ring-2 focus:ring-[var(--color-accent)]/40 focus:border-[var(--color-accent)] transition-all"
            />
          </div>

          {/* Answer options (only for select types) */}
          {needsOptions && (
            <div className="space-y-2">
              <label className="text-sm font-medium text-[var(--color-text-secondary)]">
                Answer Options <span className="text-[var(--color-danger)]">*</span>
                <span className="text-[var(--color-text-muted)] font-normal ml-1">(min 2)</span>
              </label>
              <div className="space-y-2">
                {form.options.map((opt, idx) => (
                  <div key={idx} className="flex items-center gap-2">
                    <GripVertical className="w-4 h-4 text-[var(--color-text-muted)] flex-shrink-0" />
                    <input
                      type="text"
                      value={opt}
                      onChange={e => updateOption(idx, e.target.value)}
                      placeholder={`Option ${idx + 1}`}
                      className="flex-1 rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-tertiary)] px-3 py-2 text-sm text-[var(--color-text-primary)] placeholder:text-[var(--color-text-muted)] focus:outline-none focus:ring-2 focus:ring-[var(--color-accent)]/40 focus:border-[var(--color-accent)] transition-all"
                      onKeyDown={e => {
                        if (e.key === 'Enter') {
                          e.preventDefault()
                          addOption()
                        }
                      }}
                    />
                    <button
                      onClick={() => removeOption(idx)}
                      disabled={form.options.length <= 2}
                      className="p-1.5 rounded-lg text-[var(--color-text-muted)] hover:text-[var(--color-danger)] hover:bg-[var(--color-danger-muted)] disabled:opacity-30 disabled:cursor-not-allowed transition-colors"
                      title="Remove option"
                    >
                      <X className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))}
              </div>
              <button
                onClick={addOption}
                className="flex items-center gap-1.5 text-xs text-[var(--color-accent)] hover:text-[var(--color-accent-hover)] font-medium mt-1 transition-colors"
              >
                <Plus className="w-3.5 h-3.5" />
                Add option
              </button>
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="px-6 py-4 border-t border-[var(--color-border)] flex justify-end gap-2 flex-shrink-0 bg-[var(--color-bg-tertiary)]">
          <Button variant="ghost" size="sm" onClick={onClose} disabled={isLoading}>
            Cancel
          </Button>
          <Button
            size="sm"
            onClick={() => onSave(form)}
            loading={isLoading}
            disabled={!canSave}
          >
            <Check className="w-3.5 h-3.5 mr-1.5" />
            {mode === 'add' ? 'Add Question' : 'Save Changes'}
          </Button>
        </div>
      </div>
    </div>
  )
}

// ─── Response Detail Modal ───────────────────────────────────────────────────
interface ResponseDetailModalProps {
  responseId: number
  onClose: () => void
}

function ResponseDetailModal({ responseId, onClose }: ResponseDetailModalProps) {
  const { data: response, isLoading, error } = useResponseDetail(responseId)

  return (
    <Modal
      open={true}
      onClose={onClose}
      title={`Response Details — ID #${responseId}`}
      size="lg"
    >
      {isLoading ? (
        <div className="flex justify-center py-20">
          <LoadingSpinner />
        </div>
      ) : error || !response ? (
        <div className="text-center py-10 text-[var(--color-danger)]">
          Failed to load response details.
        </div>
      ) : (
        <div className="space-y-6 max-h-[70vh] overflow-y-auto pr-2">
          {/* Metadata Section */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 bg-[var(--color-bg-primary)] border border-[var(--color-border)] p-4 rounded-xl">
            <div className="flex items-center space-x-3">
              <User className="w-5 h-5 text-[var(--color-accent)]" />
              <div>
                <p className="text-xs text-[var(--color-text-muted)] font-medium">Enumerator</p>
                <p className="text-sm font-semibold text-[var(--color-text-primary)]">
                  {response.enumerator_name || `Enumerator #${response.enumerator_id}`}
                </p>
              </div>
            </div>
            <div className="flex items-center space-x-3">
              <Calendar className="w-5 h-5 text-[var(--color-accent)]" />
              <div>
                <p className="text-xs text-[var(--color-text-muted)] font-medium">Submitted At</p>
                <p className="text-sm font-semibold text-[var(--color-text-primary)]">
                  {new Date(response.submitted_at).toLocaleString()}
                </p>
              </div>
            </div>
            <div className="flex items-center space-x-3">
              <Clock className="w-5 h-5 text-[var(--color-accent)]" />
              <div>
                <p className="text-xs text-[var(--color-text-muted)] font-medium">Duration</p>
                <p className="text-sm font-semibold text-[var(--color-text-primary)]">
                  {response.duration_seconds != null
                    ? `${Math.floor(response.duration_seconds / 60)}m ${Math.round(response.duration_seconds % 60)}s`
                    : '—'}
                </p>
              </div>
            </div>
            <div className="flex items-center space-x-3">
              <MapPin className="w-5 h-5 text-[var(--color-accent)]" />
              <div>
                <p className="text-xs text-[var(--color-text-muted)] font-medium">GPS Location</p>
                <p className="text-sm font-mono text-[var(--color-text-primary)]">
                  {response.gps_lat != null && response.gps_lng != null
                    ? `${response.gps_lat.toFixed(6)}, ${response.gps_lng.toFixed(6)}`
                    : 'Not Available'}
                </p>
              </div>
            </div>
          </div>

          {/* Answers Section */}
          <div className="space-y-4">
            <h3 className="text-base font-semibold text-[var(--color-text-primary)] flex items-center gap-2">
              <ClipboardList className="w-5 h-5 text-[var(--color-accent)]" />
              Question & Answer Details
            </h3>

            <div className="space-y-3">
              {response.answers && response.answers.length > 0 ? (
                response.answers.map((answer, index) => (
                  <div
                    key={answer.id || index}
                    className="p-4 rounded-xl border border-[var(--color-border)] bg-[var(--color-bg-tertiary)] hover:border-[var(--color-border-light)] transition-all duration-200"
                  >
                    <div className="flex items-start justify-between gap-4 mb-2">
                      <p className="text-xs text-[var(--color-accent)] font-semibold tracking-wider uppercase">
                        Question {index + 1}
                      </p>
                      {answer.answer_duration_seconds != null && (
                        <p className="text-xs text-[var(--color-text-muted)] flex items-center gap-1 font-mono">
                          <Clock className="w-3.5 h-3.5" />
                          {answer.answer_duration_seconds.toFixed(1)}s
                        </p>
                      )}
                    </div>
                    <p className="text-sm font-medium text-[var(--color-text-primary)] mb-3">
                      {answer.question_text || `Question #${answer.question_id}`}
                    </p>
                    <div className="p-3 bg-[var(--color-bg-primary)] border border-[var(--color-border)] rounded-lg">
                      <p className="text-xs text-[var(--color-text-muted)] mb-1 font-medium">Answer Given:</p>
                      <p className="text-sm font-semibold text-[var(--color-text-primary)] whitespace-pre-wrap">
                        {answer.value || <span className="italic text-[var(--color-text-muted)]">No response provided</span>}
                      </p>
                    </div>
                  </div>
                ))
              ) : (
                <div className="text-center py-8 text-[var(--color-text-muted)] border border-dashed border-[var(--color-border)] rounded-xl">
                  No answers found for this response.
                </div>
              )}
            </div>
          </div>

          <div className="flex justify-end pt-4 border-t border-[var(--color-border)]">
            <Button variant="secondary" onClick={onClose}>
              Close
            </Button>
          </div>
        </div>
      )}
    </Modal>
  )
}

// ─── Main Page ────────────────────────────────────────────────────────────────
function SurveyDetail() {
  const { surveyId } = Route.useParams()
  const id = parseInt(surveyId)

  const { data: survey, isLoading: isSurveyLoading } = useSurvey(id)
  const { data: responses, isLoading: isResponsesLoading } = useSurveyResponses(id)
  const { mutate: deleteQuestion, isPending: isDeleting } = useDeleteQuestion(id)
  const { mutate: updateQuestion, isPending: isUpdating } = useUpdateQuestion(id)
  const { mutate: addQuestion, isPending: isAdding } = useAddQuestion(id)

  const [activeTab, setActiveTab] = useState('questions')
  const [editingQuestion, setEditingQuestion] = useState<Question | null>(null)
  const [isAddingNew, setIsAddingNew] = useState(false)
  const [deletingId, setDeletingId] = useState<number | null>(null)
  const [selectedResponseId, setSelectedResponseId] = useState<number | null>(null)

  if (isSurveyLoading) {
    return <div className="flex justify-center py-20"><LoadingSpinner /></div>
  }

  if (!survey) return <div>Survey not found</div>

  const handleEdit = (q: Question) => {
    setEditingQuestion(q)
  }

  const handleSaveEdit = (form: QuestionFormState) => {
    if (!editingQuestion) return
    updateQuestion(
      { questionId: editingQuestion.id, data: formToPayload(form) },
      { onSuccess: () => setEditingQuestion(null) },
    )
  }

  const handleSaveAdd = (form: QuestionFormState) => {
    const nextOrder = survey.questions ? survey.questions.length + 1 : 1
    addQuestion(
      { ...formToPayload(form), order: form.order || nextOrder },
      { onSuccess: () => setIsAddingNew(false) },
    )
  }

  const handleDelete = (qId: number) => {
    setDeletingId(qId)
    deleteQuestion(qId, { onSettled: () => setDeletingId(null) })
  }

  const TYPE_BADGE: Record<string, string> = {
    single_select: 'bg-emerald-500/15 text-emerald-400',
    multi_select: 'bg-blue-500/15 text-blue-400',
    free_text: 'bg-purple-500/15 text-purple-400',
  }

  return (
    <>
      <Header title={survey.title}>
        <Badge variant={survey.is_active ? 'success' : 'neutral'}>
          {survey.is_active ? 'Active' : 'Draft'}
        </Badge>
      </Header>

      <PageContainer>
        <div className="mb-6">
          <Tabs
            tabs={[
              { id: 'questions', label: 'Questions & Builder' },
              { id: 'flow', label: 'Branch Logic' },
              { id: 'responses', label: 'Responses' },
            ]}
            activeTab={activeTab}
            onChange={setActiveTab}
          />
        </div>

        {/* ── Questions Tab ── */}
        {activeTab === 'questions' && (
          <div className="space-y-6">
            <div className="flex justify-between items-center">
              <div>
                <h2 className="text-xl font-semibold">Questions</h2>
                <p className="text-sm text-[var(--color-text-muted)] mt-0.5">
                  {survey.questions?.length ?? 0} question{survey.questions?.length !== 1 ? 's' : ''}
                </p>
              </div>
              <div className="flex space-x-3">
                <Button variant="secondary" size="sm">
                  <Sparkles className="w-4 h-4 mr-2" />
                  Generate with AI
                </Button>
                <Button size="sm" onClick={() => setIsAddingNew(true)}>
                  <Plus className="w-4 h-4 mr-2" />
                  Add Question
                </Button>
              </div>
            </div>

            <div className="grid gap-3">
              {survey.questions?.map((q: Question) => {
                const parsedOptions: string[] = (() => {
                  try { return q.options_json ? JSON.parse(q.options_json) : [] }
                  catch { return [] }
                })()

                return (
                  <Card
                    key={q.id}
                    className="p-4 flex items-start justify-between gap-4 group transition-all hover:border-[var(--color-border-light)]"
                  >
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 mb-1.5 flex-wrap">
                        <span className="text-xs font-bold text-[var(--color-text-muted)] uppercase tracking-wider">
                          Q{q.order}
                        </span>
                        <span className={`text-[10px] px-2 py-0.5 rounded-full font-medium ${TYPE_BADGE[q.type] ?? 'bg-[var(--color-bg-tertiary)] text-[var(--color-text-secondary)]'} capitalize`}>
                          {q.type.replace(/_/g, ' ')}
                        </span>
                        {q.ai_generated && (
                          <span className="text-[10px] text-[var(--color-accent)] font-medium flex items-center gap-1">
                            <Sparkles className="w-2.5 h-2.5" /> AI
                          </span>
                        )}
                        {q.validation_status === 'invalid' && (
                          <span className="text-[10px] text-[var(--color-danger)] font-medium px-1.5 py-0.5 bg-[var(--color-danger-muted)] rounded-full">
                            Invalid
                          </span>
                        )}
                      </div>

                      <p className="font-medium text-[var(--color-text-primary)] leading-snug">{q.text}</p>

                      {parsedOptions.length > 0 && (
                        <div className="mt-2 flex flex-wrap gap-1.5">
                          {parsedOptions.map((opt: string) => (
                            <span
                              key={opt}
                              className="text-xs px-2 py-0.5 rounded-full bg-[var(--color-bg-primary)] border border-[var(--color-border)] text-[var(--color-text-secondary)]"
                            >
                              {opt}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>

                    <div className="flex items-center gap-1.5 flex-shrink-0 opacity-0 group-hover:opacity-100 transition-opacity">
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => handleEdit(q)}
                        className="gap-1.5"
                      >
                        <Pencil className="w-3.5 h-3.5" />
                        Edit
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        className="text-[var(--color-danger)] hover:bg-[var(--color-danger-muted)] hover:text-[var(--color-danger)]"
                        onClick={() => handleDelete(q.id)}
                        loading={isDeleting && deletingId === q.id}
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </Button>
                    </div>
                  </Card>
                )
              })}

              {(!survey.questions || survey.questions.length === 0) && (
                <div className="text-center py-16 text-[var(--color-text-muted)] bg-[var(--color-bg-secondary)] rounded-xl border border-dashed border-[var(--color-border)]">
                  <div className="text-4xl mb-3">📋</div>
                  <p className="font-medium">No questions yet</p>
                  <p className="text-sm mt-1">Add one manually or generate with AI.</p>
                  <Button size="sm" className="mt-4" onClick={() => setIsAddingNew(true)}>
                    <Plus className="w-4 h-4 mr-2" /> Add Question
                  </Button>
                </div>
              )}
            </div>
          </div>
        )}

        {/* ── Branch Logic Tab ── */}
        {activeTab === 'flow' && (
          <div className="space-y-4">
            <h2 className="text-xl font-semibold">Branch Logic Editor</h2>
            <p className="text-sm text-[var(--color-text-secondary)]">
              Drag from an answer option handle to another question to create conditional branching.
            </p>
            <FlowEditor surveyId={survey.id} questions={survey.questions ?? []} branchRules={survey.branch_rules ?? []} />
          </div>
        )}

        {/* ── Responses Tab ── */}
        {activeTab === 'responses' && (
          <div className="space-y-4">
            <h2 className="text-xl font-semibold">Recent Responses</h2>
            {isResponsesLoading ? (
              <div className="flex justify-center py-10"><LoadingSpinner /></div>
            ) : (
              <Table
                keyExtractor={(item: any) => item.id}
                columns={[
                  { key: 'enumerator', header: 'Enumerator' },
                  { key: 'submitted', header: 'Submitted At' },
                  { key: 'duration', header: 'Duration' },
                  { key: 'actions', header: '' },
                ]}
                data={(responses || []).map((r: any) => ({
                  id: r.id,
                  enumerator: r.enumerator_name || `Enum #${r.enumerator_id}`,
                  submitted: new Date(r.submitted_at).toLocaleString(),
                  duration: r.duration_seconds != null
                    ? `${Math.round(r.duration_seconds / 60)} mins`
                    : '—',
                  actions: <Button variant="ghost" size="sm" onClick={() => setSelectedResponseId(r.id)}>View</Button>,
                }))}
              />
            )}
          </div>
        )}
      </PageContainer>

      {/* ── Edit Modal ── */}
      {editingQuestion && (
        <QuestionModal
          mode="edit"
          initial={questionToForm(editingQuestion)}
          isLoading={isUpdating}
          onSave={handleSaveEdit}
          onClose={() => setEditingQuestion(null)}
        />
      )}

      {/* ── Add Modal ── */}
      {isAddingNew && (
        <QuestionModal
          mode="add"
          initial={{ ...BLANK_FORM, order: (survey.questions?.length ?? 0) + 1 }}
          isLoading={isAdding}
          onSave={handleSaveAdd}
          onClose={() => setIsAddingNew(false)}
        />
      )}

      {/* ── Response Detail Modal ── */}
      {selectedResponseId !== null && (
        <ResponseDetailModal
          responseId={selectedResponseId}
          onClose={() => setSelectedResponseId(null)}
        />
      )}
    </>
  )
}
