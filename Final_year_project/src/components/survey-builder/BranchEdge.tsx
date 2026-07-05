import { BaseEdge, EdgeLabelRenderer, getBezierPath } from '@xyflow/react'
import type { EdgeProps } from '@xyflow/react'

export function BranchEdge({
  sourceX,
  sourceY,
  targetX,
  targetY,
  sourcePosition,
  targetPosition,
  style = {},
  markerEnd,
  data,
}: EdgeProps) {
  const [edgePath, labelX, labelY] = getBezierPath({
    sourceX,
    sourceY,
    sourcePosition,
    targetX,
    targetY,
    targetPosition,
  })

  return (
    <>
      <BaseEdge path={edgePath} markerEnd={markerEnd} style={{ ...style, strokeWidth: 2, stroke: 'var(--color-accent)' }} />
      <EdgeLabelRenderer>
        <div
          style={{
            position: 'absolute',
            transform: `translate(-50%, -50%) translate(${labelX}px,${labelY}px)`,
            background: 'var(--color-bg-primary)',
            padding: '2px 8px',
            borderRadius: '12px',
            fontSize: 10,
            fontWeight: 500,
            color: 'var(--color-accent)',
            border: '1px solid var(--color-accent-muted)',
            pointerEvents: 'all',
          }}
          className="nodrag nopan shadow-sm"
        >
          {data?.label as string}
        </div>
      </EdgeLabelRenderer>
    </>
  )
}
