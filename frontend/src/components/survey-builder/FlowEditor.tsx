import { useCallback, useEffect, useRef, useState } from 'react'
import {
  ReactFlow,
  Controls,
  Background,
  MiniMap,
  applyNodeChanges,
  applyEdgeChanges,
  addEdge,
  MarkerType,
  Panel,
  useReactFlow,
  ReactFlowProvider,
} from '@xyflow/react'
import type {
  Connection,
  Edge,
  Node,
  OnNodesChange,
  OnEdgesChange,
  OnConnect,
  IsValidConnection,
  EdgeMouseHandler,
  NodeTypes,
  EdgeTypes,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'

import { QuestionNode } from './QuestionNode'
import { BranchEdge } from './BranchEdge'
import { ConditionPanel } from './ConditionPanel'
import type { Question, BranchRule, BranchCondition, BranchRuleInput, BranchSuggestion } from '@/lib/schemas'
import { Button } from '@/components/ui/Button'
import { useSaveBranchRules, useSuggestBranchLogic } from '@/lib/queries'
import { Save, RotateCcw, AlertTriangle, CheckCircle2, Sparkles, X, CheckSquare, Square, GitBranch, ChevronDown, AlertCircle } from 'lucide-react'

// -------------------------------------------------------------------
// helpers
// -------------------------------------------------------------------

/** Auto-layout: arrange questions in a grid, left-to-right per column */
function autoLayout(questions: Question[]): Record<number, { x: number; y: number }> {
  const COLS = Math.max(1, Math.ceil(Math.sqrt(questions.length)))
  const COL_W = 340
  const ROW_H = 240
  const positions: Record<number, { x: number; y: number }> = {}
  questions.forEach((q, i) => {
    const col = i % COLS
    const row = Math.floor(i / COLS)
    positions[q.id] = { x: col * COL_W, y: row * ROW_H }
  })
  return positions
}

/** Build a label string for a condition */
function conditionLabel(cond: BranchCondition): string {
  const opSymbols: Record<string, string> = { equals: '=', not_equals: '≠', contains: '~' }
  return `${opSymbols[cond.operator] ?? cond.operator} "${cond.value}"`
}

/** Parse condition_json string → BranchCondition (fallback to a default) */
function parseCondition(raw: string): BranchCondition | null {
  try {
    const parsed = JSON.parse(raw)
    if (parsed && typeof parsed.operator === 'string' && typeof parsed.value === 'string') {
      return parsed as BranchCondition
    }
  } catch {/* */}
  return null
}

/** Detect if adding an edge from `source` to `target` would create a cycle */
function wouldCreateCycle(
  existingEdges: Edge[],
  sourceId: string,
  targetId: string,
): boolean {
  // BFS/DFS from targetId: if we can reach sourceId → cycle
  const adj: Record<string, string[]> = {}
  for (const e of existingEdges) {
    if (!adj[e.source]) adj[e.source] = []
    adj[e.source].push(e.target)
  }
  const visited = new Set<string>()
  const stack = [targetId]
  while (stack.length > 0) {
    const curr = stack.pop()!
    if (curr === sourceId) return true
    if (visited.has(curr)) continue
    visited.add(curr)
    for (const next of adj[curr] ?? []) {
      stack.push(next)
    }
  }
  return false
}

// -------------------------------------------------------------------
// node / edge type maps (stable references, defined outside component)
// -------------------------------------------------------------------
const nodeTypes: NodeTypes = { question: QuestionNode as any }
const edgeTypes: EdgeTypes = { branch: BranchEdge as any }

// -------------------------------------------------------------------
// toast state (simple inline)
// -------------------------------------------------------------------
interface ToastState {
  type: 'success' | 'error' | 'warn'
  message: string
}

// -------------------------------------------------------------------
// main editor (inner, requires ReactFlowProvider)
// -------------------------------------------------------------------
interface FlowEditorInnerProps {
  surveyId: number
  questions: Question[]
  branchRules: BranchRule[]
}

function FlowEditorInner({ surveyId, questions, branchRules }: FlowEditorInnerProps) {
  const [nodes, setNodes] = useState<Node[]>([])
  const [edges, setEdges] = useState<Edge[]>([])
  const [toast, setToast] = useState<ToastState | null>(null)
  const [isDirty, setIsDirty] = useState(false)

  // Pending connection awaiting condition configuration
  const [pendingPanel, setPendingPanel] = useState<{
    edgeId: string
    fromQuestion: Question
    toQuestion: Question
    sourceHandle: string
    existingCondition?: BranchCondition
  } | null>(null)

  // AI suggestion panel
  const [showAIPanel, setShowAIPanel] = useState(false)
  const [aiSuggestions, setAiSuggestions] = useState<BranchSuggestion[]>([])
  const [selectedSuggestions, setSelectedSuggestions] = useState<Set<number>>(new Set())
  const [appliedSuggestions, setAppliedSuggestions] = useState<Set<number>>(new Set())
  const [aiError, setAiError] = useState<string | null>(null)

  const { mutate: saveRules, isPending: isSaving } = useSaveBranchRules(surveyId)
  const { mutate: suggestLogic, isPending: isSuggesting } = useSuggestBranchLogic()
  const { fitView } = useReactFlow()
  const toastTimer = useRef<ReturnType<typeof setTimeout> | null>(null)

  const showToast = useCallback((type: ToastState['type'], message: string) => {
    setToast({ type, message })
    if (toastTimer.current) clearTimeout(toastTimer.current)
    toastTimer.current = setTimeout(() => setToast(null), 3500)
  }, [])

  // ------------------------------------------------------------------
  // initialize nodes + edges when props change
  // ------------------------------------------------------------------
  useEffect(() => {
    const positions = autoLayout(questions)

    const newNodes: Node[] = questions.map((q) => ({
      id: `q_${q.id}`,
      type: 'question',
      position: positions[q.id] ?? { x: 0, y: 0 },
      data: { ...q },
      draggable: true,
    }))

    const newEdges: Edge[] = branchRules
      .map((rule) => {
        const condition = parseCondition(rule.condition_json)
        if (!condition) return null

        const handle = `opt_${encodeURIComponent(condition.value)}`
        return {
          id: `e_${rule.id ?? Math.random()}`,
          source: `q_${rule.from_question_id}`,
          sourceHandle: handle,
          target: `q_${rule.to_question_id}`,
          targetHandle: 'target',
          type: 'branch',
          animated: false,
          markerEnd: { type: MarkerType.ArrowClosed, color: 'var(--color-accent)' },
          data: {
            label: conditionLabel(condition),
            condition,
          },
        } as Edge
      })
      .filter(Boolean) as Edge[]

    setNodes(newNodes)
    setEdges(newEdges)
    setIsDirty(false)

    // Fit view after layout
    const timer = setTimeout(() => fitView({ padding: 0.15, duration: 300 }), 50)
    return () => clearTimeout(timer)
  }, [questions, branchRules, fitView])

  useEffect(() => {
    return () => {
      if (toastTimer.current) clearTimeout(toastTimer.current)
    }
  }, [])

  // ------------------------------------------------------------------
  // node/edge change handlers
  // ------------------------------------------------------------------
  const onNodesChange: OnNodesChange = useCallback((changes) => {
    setNodes((nds) => applyNodeChanges(changes, nds))
    setIsDirty(true)
  }, [])

  const onEdgesChange: OnEdgesChange = useCallback((changes) => {
    // Intercept 'remove' type — we handle deletion ourselves
    setEdges((eds) => applyEdgeChanges(changes, eds))
    setIsDirty(true)
  }, [])

  // ------------------------------------------------------------------
  // validation on connect
  // ------------------------------------------------------------------
  const isValidConnection: IsValidConnection = useCallback(
    (connection) => {
      const { source, target } = connection
      if (!source || !target) return false

      // No self-loops
      if (source === target) {
        showToast('error', 'A question cannot connect to itself.')
        return false
      }

      // Check for cycles
      if (wouldCreateCycle(edges, source, target)) {
        showToast('error', 'This connection would create a circular loop.')
        return false
      }

      // Check duplicate (same source+handle → same target)
      const dupl = edges.find(
        (e) =>
          e.source === source &&
          e.sourceHandle === connection.sourceHandle &&
          e.target === target,
      )
      if (dupl) {
        showToast('warn', 'This connection already exists.')
        return false
      }

      return true
    },
    [edges, showToast],
  )

  // ------------------------------------------------------------------
  // connection created → open condition panel
  // ------------------------------------------------------------------
  const onConnect: OnConnect = useCallback(
    (params: Connection) => {
      if (!params.source || !params.target) return

      const fromQ = questions.find((q) => `q_${q.id}` === params.source)
      const toQ = questions.find((q) => `q_${q.id}` === params.target)
      if (!fromQ || !toQ) return

      const edgeId = `e_${Date.now()}_${params.source}_${params.target}`
      const sourceHandle = params.sourceHandle ?? 'default'

      // Add a temporary "pending" edge (dashed) immediately for visual feedback
      const tempEdge: Edge = {
        id: edgeId,
        source: params.source,
        sourceHandle,
        target: params.target,
        targetHandle: params.targetHandle ?? 'target',
        type: 'branch',
        animated: true,
        style: { strokeDasharray: '5,5', opacity: 0.5 },
        markerEnd: { type: MarkerType.ArrowClosed, color: 'var(--color-accent)' },
        data: { label: '…setting condition' },
      }
      setEdges((eds) => addEdge(tempEdge, eds as any) as any)

      // Open the condition panel
      setPendingPanel({
        edgeId,
        fromQuestion: fromQ,
        toQuestion: toQ,
        sourceHandle,
      })
    },
    [questions],
  )

  // ------------------------------------------------------------------
  // condition panel callbacks
  // ------------------------------------------------------------------
  const onConditionConfirm = useCallback(
    (edgeId: string, condition: BranchCondition) => {
      setEdges((eds) =>
        eds.map((e) =>
          e.id === edgeId
            ? {
                ...e,
                animated: false,
                style: {},
                sourceHandle: `opt_${encodeURIComponent(condition.value)}`,
                markerEnd: { type: MarkerType.ArrowClosed, color: 'var(--color-accent)' },
                data: {
                  label: conditionLabel(condition),
                  condition,
                  onDelete: (id: string) => handleEdgeDelete(id),
                },
              }
            : e,
        ),
      )
      setPendingPanel(null)
      setIsDirty(true)
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [],
  )

  const onConditionCancel = useCallback((edgeId: string) => {
    // Remove the pending edge
    setEdges((eds) => eds.filter((e) => e.id !== edgeId))
    setPendingPanel(null)
  }, [])

  // ------------------------------------------------------------------
  // delete an edge by id
  // ------------------------------------------------------------------
  const handleEdgeDelete = useCallback((edgeId: string) => {
    setEdges((eds) => eds.filter((e) => e.id !== edgeId))
    setIsDirty(true)
  }, [])

  // Click on edge label → open edit panel
  const onEdgeClick: EdgeMouseHandler = useCallback(
    (_, edge) => {
      const fromQ = questions.find((q) => `q_${q.id}` === edge.source)
      const toQ = questions.find((q) => `q_${q.id}` === edge.target)
      if (!fromQ || !toQ) return

      const existing = (edge.data as any)?.condition as BranchCondition | undefined
      setPendingPanel({
        edgeId: edge.id,
        fromQuestion: fromQ,
        toQuestion: toQ,
        sourceHandle: edge.sourceHandle ?? 'default',
        existingCondition: existing,
      })
    },
    [questions],
  )

  // ------------------------------------------------------------------
  // inject onDelete into all edge data (stable reference via ref trick)
  // ------------------------------------------------------------------
  // We use a ref-wrapped delete so edges always have a fresh callback
  const handleEdgeDeleteRef = useRef(handleEdgeDelete)
  useEffect(() => { handleEdgeDeleteRef.current = handleEdgeDelete }, [handleEdgeDelete])

  const edgesWithDeleteFn = edges.map((e) => ({
    ...e,
    data: {
      ...(e.data as object),
      onDelete: (id: string) => handleEdgeDeleteRef.current(id),
    },
  }))

  // ------------------------------------------------------------------
  // keyboard Delete on selected edges
  // ------------------------------------------------------------------
  // ReactFlow handles this automatically via onEdgesDelete when
  // `deleteKeyCode="Delete"` is set (the default)

  // ------------------------------------------------------------------
  // save
  // ------------------------------------------------------------------
  const handleSave = useCallback(() => {
    const rulesToSave: BranchRuleInput[] = []

    for (const edge of edges) {
      // Skip pending (un-configured) edges
      if (edge.animated && edge.style?.opacity === 0.5) continue

      const fromId = parseInt(edge.source.replace('q_', ''))
      const toId = parseInt(edge.target.replace('q_', ''))
      const condition: BranchCondition = (edge.data as any)?.condition ?? {
        question_id: fromId,
        operator: 'equals' as const,
        value: '',
      }

      if (!condition.value) continue // skip if no value set

      rulesToSave.push({
        from_question_id: fromId,
        condition_json: condition,
        to_question_id: toId,
      })
    }

    saveRules(rulesToSave, {
      onSuccess: () => {
        showToast('success', `Saved ${rulesToSave.length} branch rule(s).`)
        setIsDirty(false)
      },
      onError: () => showToast('error', 'Failed to save branch rules. Please try again.'),
    })
  }, [edges, saveRules, showToast])

  // ------------------------------------------------------------------
  // AI suggest
  // ------------------------------------------------------------------
  const handleAISuggest = useCallback(() => {
    setAiError(null)
    setAppliedSuggestions(new Set())
    const questionPayload = questions.map(q => ({
      id: q.id,
      text: q.text,
      type: q.type,
      options: (() => {
        try { return q.options_json ? JSON.parse(q.options_json) : null }
        catch { return null }
      })(),
    }))
    suggestLogic(questionPayload, {
      onSuccess: (data) => {
        setAiSuggestions(data)
        // Pre-select all by default
        setSelectedSuggestions(new Set(data.map((_, i) => i)))
        setShowAIPanel(true)
      },
      onError: (err: any) => {
        setAiError(err?.detail || err?.message || 'AI suggestion failed.')
        setShowAIPanel(true)
        setAiSuggestions([])
      },
    })
  }, [questions, suggestLogic])

  const toggleSuggestion = useCallback((idx: number) => {
    setSelectedSuggestions(prev => {
      const next = new Set(prev)
      if (next.has(idx)) next.delete(idx)
      else next.add(idx)
      return next
    })
  }, [])

  const handleApplySuggestions = useCallback(() => {
    const toApply = [...selectedSuggestions].filter(i => !appliedSuggestions.has(i))
    let applied = 0
    setEdges(prevEdges => {
      let newEdges = [...prevEdges]
      for (const idx of toApply) {
        const s = aiSuggestions[idx]
        if (!s) continue
        const sourceId = `q_${s.from_question_id}`
        const targetId = `q_${s.to_question_id}`
        const handleVal = encodeURIComponent(s.condition.value)
        const edgeId = `e_ai_${Date.now()}_${idx}`

        // Skip if this edge already exists
        const duplicate = newEdges.find(
          e => e.source === sourceId && e.target === targetId &&
               (e.data as any)?.condition?.value === s.condition.value
        )
        if (duplicate) continue

        const condition: BranchCondition = {
          question_id: s.from_question_id,
          operator: s.condition.operator as 'equals' | 'not_equals' | 'contains',
          value: s.condition.value,
        }

        newEdges.push({
          id: edgeId,
          source: sourceId,
          sourceHandle: `opt_${handleVal}`,
          target: targetId,
          targetHandle: 'target',
          type: 'branch',
          animated: false,
          markerEnd: { type: MarkerType.ArrowClosed, color: 'var(--color-accent)' },
          data: {
            label: `= "${s.condition.value}"`,
            condition,
          },
        } as Edge)
        applied++
      }
      return newEdges
    })
    setAppliedSuggestions(prev => new Set([...prev, ...toApply]))
    if (applied > 0) {
      setIsDirty(true)
      showToast('success', `Applied ${applied} AI suggestion${applied !== 1 ? 's' : ''} — click Save Rules to persist.`)
    }
  }, [selectedSuggestions, appliedSuggestions, aiSuggestions, showToast])

  const handleReset = useCallback(() => {
    // Re-init from props
    const positions = autoLayout(questions)
    const newNodes: Node[] = questions.map((q) => ({
      id: `q_${q.id}`,
      type: 'question',
      position: positions[q.id] ?? { x: 0, y: 0 },
      data: { ...q },
      draggable: true,
    }))
    setNodes(newNodes)

    const newEdges: Edge[] = branchRules
      .map((rule) => {
        const condition = parseCondition(rule.condition_json)
        if (!condition) return null
        return {
          id: `e_${rule.id}`,
          source: `q_${rule.from_question_id}`,
          sourceHandle: `opt_${encodeURIComponent(condition.value)}`,
          target: `q_${rule.to_question_id}`,
          targetHandle: 'target',
          type: 'branch',
          animated: false,
          markerEnd: { type: MarkerType.ArrowClosed, color: 'var(--color-accent)' },
          data: { label: conditionLabel(condition), condition },
        } as Edge
      })
      .filter(Boolean) as Edge[]
    setEdges(newEdges)
    setIsDirty(false)
    setPendingPanel(null)
  }, [questions, branchRules])

  // ------------------------------------------------------------------
  // render
  // ------------------------------------------------------------------
  if (questions.length === 0) {
    return (
      <div className="h-[600px] w-full border border-[var(--color-border)] rounded-xl flex items-center justify-center bg-[var(--color-bg-primary)]">
        <div className="text-center text-[var(--color-text-muted)]">
          <div className="text-4xl mb-3">🔗</div>
          <p className="font-medium">No questions yet</p>
          <p className="text-sm mt-1">Add questions in the Questions tab to start building branch logic.</p>
        </div>
      </div>
    )
  }

  return (
    <div className="h-[680px] w-full border border-[var(--color-border)] rounded-xl relative overflow-hidden bg-[var(--color-bg-primary)]">
      <ReactFlow
        nodes={nodes}
        edges={edgesWithDeleteFn}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        onConnect={onConnect}
        onEdgeClick={onEdgeClick}
        isValidConnection={isValidConnection}
        nodeTypes={nodeTypes}
        edgeTypes={edgeTypes}
        deleteKeyCode="Delete"
        fitView
        fitViewOptions={{ padding: 0.15 }}
        defaultEdgeOptions={{
          type: 'branch',
          animated: false,
          markerEnd: { type: MarkerType.ArrowClosed, color: 'var(--color-accent)' },
        }}
        connectionLineStyle={{
          stroke: 'var(--color-accent)',
          strokeWidth: 2,
          strokeDasharray: '5,3',
        }}
        proOptions={{ hideAttribution: true }}
      >
        <Background
          color="var(--color-border)"
          gap={20}
          style={{ background: 'var(--color-bg-primary)' }}
        />
        <Controls
          style={{
            background: 'var(--color-bg-secondary)',
            border: '1px solid var(--color-border)',
            borderRadius: 8,
            gap: 2,
          }}
        />
        <MiniMap
          style={{
            background: 'var(--color-bg-secondary)',
            border: '1px solid var(--color-border)',
            borderRadius: 8,
          }}
          nodeColor="var(--color-accent)"
          maskColor="rgba(0,0,0,0.4)"
        />

        {/* Toolbar panel */}
        <Panel position="top-right" className="flex items-center gap-2">
          {isDirty && (
            <span className="text-xs text-[var(--color-warning)] bg-[var(--color-warning-muted)] px-2 py-1 rounded-full border border-[var(--color-warning)]/30 font-medium">
              Unsaved changes
            </span>
          )}
          <button
            onClick={handleReset}
            className="flex items-center gap-1.5 text-xs text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] bg-[var(--color-bg-secondary)] border border-[var(--color-border)] px-3 py-2 rounded-lg transition-colors hover:border-[var(--color-border-light)]"
            title="Reset to last saved state"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            Reset
          </button>
          <button
            onClick={handleAISuggest}
            disabled={isSuggesting || questions.length < 2}
            className="flex items-center gap-1.5 text-xs text-[var(--color-accent)] hover:text-[var(--color-accent-hover)] bg-[var(--color-accent-muted)] border border-[var(--color-accent)]/40 px-3 py-2 rounded-lg transition-colors hover:border-[var(--color-accent)]/70 disabled:opacity-50 disabled:cursor-not-allowed"
            title={questions.length < 2 ? 'Need at least 2 questions' : 'Get AI branch logic suggestions'}
          >
            {isSuggesting ? (
              <div className="w-3.5 h-3.5 border-2 border-[var(--color-accent)] border-t-transparent rounded-full animate-spin" />
            ) : (
              <Sparkles className="w-3.5 h-3.5" />
            )}
            {isSuggesting ? 'Thinking…' : 'AI Suggest'}
          </button>
          <Button
            size="sm"
            onClick={handleSave}
            loading={isSaving}
            disabled={!isDirty && edges.length === 0}
          >
            <Save className="w-3.5 h-3.5 mr-1.5" />
            Save Rules
          </Button>
        </Panel>

        {/* Legend panel */}
        <Panel position="bottom-left">
          <div className="bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-xl p-3 text-[10px] text-[var(--color-text-muted)] space-y-1.5 max-w-[200px]">
            <p className="font-semibold text-[var(--color-text-secondary)] text-xs mb-2">How to use</p>
            <div className="flex items-center gap-2">
              <div className="w-2.5 h-2.5 rounded-full border-2 border-accent bg-[var(--color-bg-tertiary)]" />
              <span>Drag handle to connect</span>
            </div>
            <div className="flex items-center gap-2">
              <div className="w-2.5 h-2.5 rounded-full border-2 border-[var(--color-border)] bg-[var(--color-bg-tertiary)]" />
              <span>Click edge label to edit</span>
            </div>
            <div className="flex items-center gap-2">
              <kbd className="px-1 py-0.5 bg-[var(--color-bg-primary)] border border-[var(--color-border)] rounded text-[9px]">Del</kbd>
              <span>Delete selected edge</span>
            </div>
          </div>
        </Panel>
      </ReactFlow>

      {/* Condition panel (floating) */}
      <ConditionPanel
        pending={pendingPanel}
        onConfirm={onConditionConfirm}
        onCancel={onConditionCancel}
      />

      {/* ── AI Suggestion Panel (slide-up) ── */}
      {showAIPanel && (
        <div className="absolute bottom-0 left-0 right-0 z-40 animate-in slide-in-from-bottom-4 duration-300">
          <div
            className="mx-4 mb-4 bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-[10px] overflow-hidden shadow-[0_18px_44px_-12px_rgba(36,42,33,0.4)]"
            style={{ maxHeight: '52%', display: 'flex', flexDirection: 'column' }}
          >
            {/* Header */}
            <div className="flex items-center justify-between px-4 py-3 border-b border-[var(--color-border)] bg-[var(--color-bg-tertiary)] flex-shrink-0">
              <div className="flex items-center gap-2">
                <div className="p-1 rounded-lg bg-[var(--color-accent-muted)]">
                  <Sparkles className="w-3.5 h-3.5 text-[var(--color-accent)]" />
                </div>
                <div>
                  <p className="text-sm font-semibold text-[var(--color-text-primary)]">
                    AI Branch Logic Suggestions
                  </p>
                  <p className="text-xs text-[var(--color-text-muted)]">
                    {aiSuggestions.length > 0
                      ? `${aiSuggestions.length} suggestion${aiSuggestions.length !== 1 ? 's' : ''} — select which to apply`
                      : 'No suggestions generated'}
                  </p>
                </div>
              </div>
              <button
                onClick={() => setShowAIPanel(false)}
                className="p-1.5 rounded-lg text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)] hover:bg-[var(--color-bg-hover)] transition-colors"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {/* Body */}
            <div className="flex-1 overflow-y-auto px-4 py-3 space-y-2">
              {/* Error */}
              {aiError && (
                <div className="flex items-start gap-2 p-3 rounded-xl bg-[var(--color-danger-muted)] border border-[var(--color-danger)]/30">
                  <AlertCircle className="w-4 h-4 text-[var(--color-danger)] flex-shrink-0 mt-0.5" />
                  <p className="text-sm text-[var(--color-danger)]">{aiError}</p>
                </div>
              )}

              {/* Suggestions list */}
              {aiSuggestions.map((s, idx) => {
                const fromQ = questions.find(q => q.id === s.from_question_id)
                const toQ = questions.find(q => q.id === s.to_question_id)
                const isSel = selectedSuggestions.has(idx)
                const isApplied = appliedSuggestions.has(idx)

                return (
                  <div
                    key={idx}
                    onClick={() => !isApplied && toggleSuggestion(idx)}
                    className={`
                      p-3 rounded-xl border transition-all cursor-pointer select-none
                      ${isApplied
                        ? 'border-accent/40 bg-accent-muted opacity-70 cursor-default'
                        : isSel
                          ? 'border-[var(--color-accent)] bg-[var(--color-accent-muted)]/30'
                          : 'border-[var(--color-border)] bg-[var(--color-bg-tertiary)] hover:border-[var(--color-border-light)]'
                      }
                    `}
                  >
                    <div className="flex items-start gap-2.5">
                      {/* Checkbox */}
                      <div className="flex-shrink-0 mt-0.5">
                        {isApplied
                          ? <CheckCircle2 className="w-4 h-4 text-accent" />
                          : isSel
                            ? <CheckSquare className="w-4 h-4 text-[var(--color-accent)]" />
                            : <Square className="w-4 h-4 text-[var(--color-text-muted)]" />
                        }
                      </div>

                      <div className="flex-1 min-w-0">
                        {/* Rule: from → condition → to */}
                        <div className="flex items-center gap-1.5 flex-wrap mb-1.5">
                          <span className="text-xs font-semibold text-[var(--color-text-primary)] bg-[var(--color-bg-primary)] border border-[var(--color-border)] px-2 py-0.5 rounded-md truncate max-w-[150px]">
                            Q{fromQ?.order ?? s.from_question_id}: {fromQ?.text?.slice(0, 28)}{(fromQ?.text?.length ?? 0) > 28 ? '…' : ''}
                          </span>
                          <div className="flex items-center gap-1">
                            <GitBranch className="w-3 h-3 text-[var(--color-accent)]" />
                            <span className="text-[10px] text-[var(--color-accent)] font-mono bg-[var(--color-accent-muted)] px-1.5 py-0.5 rounded">
                              {s.condition.operator === 'equals' ? '=' : s.condition.operator === 'not_equals' ? '≠' : '~'} "{s.condition.value}"
                            </span>
                            <span className="text-[var(--color-text-muted)] text-xs">→</span>
                          </div>
                          <span className="text-xs font-semibold text-[var(--color-text-primary)] bg-[var(--color-bg-primary)] border border-[var(--color-border)] px-2 py-0.5 rounded-md truncate max-w-[150px]">
                            Q{toQ?.order ?? s.to_question_id}: {toQ?.text?.slice(0, 28)}{(toQ?.text?.length ?? 0) > 28 ? '…' : ''}
                          </span>
                          {isApplied && (
                            <span className="text-[10px] text-accent bg-accent-muted px-1.5 py-0.5 rounded-full font-medium">
                              Applied
                            </span>
                          )}
                        </div>
                        {/* Rationale */}
                        <p className="text-[11px] text-[var(--color-text-muted)] italic leading-relaxed">
                          💡 {s.rationale}
                        </p>
                      </div>
                    </div>
                  </div>
                )
              })}

              {aiSuggestions.length === 0 && !aiError && (
                <div className="text-center py-6 text-[var(--color-text-muted)] text-sm">
                  No suggestions could be generated for this survey's questions.
                </div>
              )}
            </div>

            {/* Footer */}
            {aiSuggestions.length > 0 && (
              <div className="px-4 py-3 border-t border-[var(--color-border)] flex items-center justify-between flex-shrink-0 bg-[var(--color-bg-tertiary)]">
                <button
                  onClick={() => {
                    const allIdxs = aiSuggestions.map((_, i) => i).filter(i => !appliedSuggestions.has(i))
                    if (selectedSuggestions.size === allIdxs.length) {
                      setSelectedSuggestions(new Set())
                    } else {
                      setSelectedSuggestions(new Set(allIdxs))
                    }
                  }}
                  className="flex items-center gap-1.5 text-xs text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] transition-colors"
                >
                  {selectedSuggestions.size === aiSuggestions.filter((_, i) => !appliedSuggestions.has(i)).length && selectedSuggestions.size > 0
                    ? <CheckSquare className="w-3.5 h-3.5 text-[var(--color-accent)]" />
                    : <Square className="w-3.5 h-3.5" />
                  }
                  {selectedSuggestions.size > 0 ? `${selectedSuggestions.size} selected` : 'Select all'}
                </button>
                <div className="flex gap-2">
                  <button
                    onClick={() => setShowAIPanel(false)}
                    className="text-xs text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)] px-3 py-1.5 rounded-lg border border-[var(--color-border)] transition-colors"
                  >
                    {appliedSuggestions.size > 0 ? 'Done' : 'Dismiss'}
                  </button>
                  <Button
                    size="sm"
                    onClick={handleApplySuggestions}
                    disabled={selectedSuggestions.size === 0 || [...selectedSuggestions].every(i => appliedSuggestions.has(i))}
                  >
                    <ChevronDown className="w-3.5 h-3.5 mr-1 rotate-180" />
                    Apply {[...selectedSuggestions].filter(i => !appliedSuggestions.has(i)).length} to Canvas
                  </Button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Toast */}
      {toast && (
        <div
          className={`
            absolute top-4 left-1/2 -translate-x-1/2 z-50 flex items-center gap-2 px-4 py-2.5 rounded-xl shadow-lg text-sm font-medium border
            animate-in fade-in slide-in-from-top-2 duration-200
            ${toast.type === 'success'
              ? 'bg-accent-muted border-accent/30 text-accent'
              : toast.type === 'error'
              ? 'bg-danger-muted border-danger/30 text-danger'
              : 'bg-warning-muted border-warning/30 text-warning'
            }
          `}
        >
          {toast.type === 'success' && <CheckCircle2 className="w-4 h-4" />}
          {toast.type === 'error' && <AlertTriangle className="w-4 h-4" />}
          {toast.type === 'warn' && <AlertTriangle className="w-4 h-4" />}
          {toast.message}
        </div>
      )}
    </div>
  )
}

// -------------------------------------------------------------------
// exported wrapper — must be wrapped in ReactFlowProvider
// -------------------------------------------------------------------
interface FlowEditorProps {
  surveyId: number
  questions: Question[]
  branchRules: BranchRule[]
}

export function FlowEditor(props: FlowEditorProps) {
  return (
    <ReactFlowProvider>
      <FlowEditorInner {...props} />
    </ReactFlowProvider>
  )
}
