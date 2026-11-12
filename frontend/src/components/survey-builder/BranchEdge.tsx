import { BaseEdge, EdgeLabelRenderer, getBezierPath } from '@xyflow/react'
import type { EdgeProps } from '@xyflow/react'
import { X } from 'lucide-react'

export interface BranchEdgeData {
  label: string
  onDelete?: (id: string) => void
  isSelected?: boolean
}

export function BranchEdge({
  id,
  sourceX,
  sourceY,
  targetX,
  targetY,
  sourcePosition,
  targetPosition,
  style = {},
  markerEnd,
  data,
  selected,
}: EdgeProps) {
  const [edgePath, labelX, labelY] = getBezierPath({
    sourceX,
    sourceY,
    sourcePosition,
    targetX,
    targetY,
    targetPosition,
  })

  const edgeData = data as BranchEdgeData | undefined
  const isSelected = selected

  const strokeColor = isSelected ? 'var(--color-accent-hover)' : 'var(--color-accent)'
  const strokeWidth = isSelected ? 3 : 2

  return (
    <>
      {/* Wider invisible hit-area for easier selection */}
      <path
        d={edgePath}
        stroke="transparent"
        strokeWidth={20}
        fill="none"
        style={{ cursor: 'pointer' }}
      />
      <BaseEdge
        path={edgePath}
        markerEnd={markerEnd}
        style={{
          ...style,
          strokeWidth,
          stroke: strokeColor,
          strokeDasharray: isSelected ? '6 3' : undefined,
          transition: 'stroke 0.15s, stroke-width 0.15s',
        }}
      />
      <EdgeLabelRenderer>
        <div
          style={{
            position: 'absolute',
            transform: `translate(-50%, -50%) translate(${labelX}px,${labelY}px)`,
            pointerEvents: 'all',
          }}
          className="nodrag nopan group"
        >
          <div
            className={`
              flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[10px] font-semibold transition-all duration-150
              shadow-md
              ${isSelected
                ? 'bg-accent text-[#f4f1e6] border border-accent-hover'
                : 'bg-bg-secondary text-accent border border-accent/40 group-hover:border-accent'
              }
            `}
          >
            <span>{edgeData?.label ?? 'condition'}</span>
            {/* Delete button — visible on hover or when selected */}
            <button
              className={`
                rounded-full p-0.5 transition-all duration-100
                ${isSelected
                  ? 'opacity-100 hover:bg-white/20'
                  : 'opacity-0 group-hover:opacity-100 hover:bg-danger-muted hover:text-danger'
                }
              `}
              onClick={(e) => {
                e.stopPropagation()
                edgeData?.onDelete?.(id)
              }}
              title="Delete connection"
            >
              <X className="w-3 h-3" />
            </button>
          </div>
        </div>
      </EdgeLabelRenderer>
    </>
  )
}
