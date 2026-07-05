import { useCallback, useEffect, useState } from 'react'
import {
  ReactFlow,
  Controls,
  Background,
  applyNodeChanges,
  applyEdgeChanges,
  addEdge,
} from '@xyflow/react'
import type {
  Connection,
  Edge,
  Node,
  OnNodesChange,
  OnEdgesChange,
  OnConnect,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { QuestionNode } from './QuestionNode'
import { BranchEdge } from './BranchEdge'
import type { Question, BranchRule } from '@/lib/schemas'
import { Button } from '@/components/ui/Button'
import { useSaveBranchRules } from '@/lib/queries'

const nodeTypes = { question: QuestionNode }
const edgeTypes = { branch: BranchEdge }

interface FlowEditorProps {
  surveyId: number
  questions: Question[]
  branchRules: BranchRule[]
}

export function FlowEditor({ surveyId, questions, branchRules }: FlowEditorProps) {
  const [nodes, setNodes] = useState<Node[]>([])
  const [edges, setEdges] = useState<Edge[]>([])
  const { mutate: saveRules, isPending } = useSaveBranchRules(surveyId)

  useEffect(() => {
    // Generate nodes
    const newNodes = questions.map((q, idx) => ({
      id: `q_${q.id}`,
      type: 'question',
      position: { x: 250, y: idx * 150 + 50 }, // Simple top-to-bottom layout
      data: { ...q },
    }))

    // Generate edges
    const newEdges = branchRules.map((rule) => {
      let label = 'Condition'
      try {
        const condition = rule.condition_json as any
        const opStr = condition.operator === 'equals' ? '=' : condition.operator === 'not_equals' ? '≠' : 'contains'
        label = `Ans ${opStr} "${condition.value}"`
      } catch (e) {
        // parse error
      }

      return {
        id: `e_${rule.from_question_id}_${rule.to_question_id}`,
        source: `q_${rule.from_question_id}`,
        target: `q_${rule.to_question_id}`,
        type: 'branch',
        animated: true,
        data: { label },
      }
    })

    setNodes(newNodes)
    setEdges(newEdges)
  }, [questions, branchRules])

  const onNodesChange: OnNodesChange = useCallback(
    (changes) => setNodes((nds) => applyNodeChanges(changes, nds)),
    [],
  )
  
  const onEdgesChange: OnEdgesChange = useCallback(
    (changes) => setEdges((eds) => applyEdgeChanges(changes, eds)),
    [],
  )

  const onConnect: OnConnect = useCallback(
    (params: Connection) => {
      // For prototype, just add a generic edge. In real app, open modal to define condition.
      const newEdge = {
        ...params,
        id: `e_${params.source}_${params.target}`,
        type: 'branch',
        animated: true,
        data: { label: 'Condition (Default)' }
      }
      setEdges((eds) => addEdge(newEdge, eds as any) as any)
    },
    [],
  )

  const handleSave = () => {
    // Convert edges back to BranchRule format
    const rulesToSave = edges.map(edge => {
      const fromId = parseInt(edge.source.replace('q_', ''))
      const toId = parseInt(edge.target.replace('q_', ''))
      // Mock condition since we didn't build the condition modal for time sake
      return {
        from_question_id: fromId,
        to_question_id: toId,
        condition: {
          question_id: fromId,
          operator: 'equals' as const,
          value: 'Yes' // Placeholder
        }
      }
    })

    saveRules(rulesToSave)
  }

  return (
    <div className="h-[600px] w-full border border-[var(--color-border)] rounded-xl relative overflow-hidden bg-[var(--color-bg-primary)]">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        onConnect={onConnect}
        nodeTypes={nodeTypes}
        edgeTypes={edgeTypes}
        fitView
      >
        <Background color="var(--color-border)" gap={16} />
        <Controls className="bg-[var(--color-bg-secondary)] border-[var(--color-border)] fill-[var(--color-text-primary)]" />
      </ReactFlow>

      <div className="absolute top-4 right-4 z-10">
        <Button onClick={handleSave} loading={isPending} size="sm">
          Save Branch Rules
        </Button>
      </div>
    </div>
  )
}
