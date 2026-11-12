import { Handle, Position, useConnection } from '@xyflow/react'

interface QuestionNodeData {
  id: number
  order: number
  text: string
  type: 'single_select' | 'multi_select' | 'free_text'
  options_json?: string | null
  ai_generated?: boolean
  validation_status?: string
  survey_id?: number
}

const TYPE_COLORS = {
  single_select: {
    border: '#14532d',
    badge: 'bg-accent-muted text-accent',
    label: 'Single select',
  },
  multi_select: {
    border: '#155e75',
    badge: 'bg-info-muted text-info',
    label: 'Multi select',
  },
  free_text: {
    border: '#8a5a18',
    badge: 'bg-warning-muted text-warning',
    label: 'Free text',
  },
}

export function QuestionNode({ data }: { data: QuestionNodeData }) {
  const connection = useConnection()
  const isTarget = connection.inProgress && connection.fromNode?.id !== `q_${data.id}`

  const colors = TYPE_COLORS[data.type] || TYPE_COLORS.single_select
  const parsedOptions: string[] = (() => {
    try {
      return data.options_json ? JSON.parse(data.options_json) : []
    } catch {
      return []
    }
  })()

  const hasOptions = (data.type === 'single_select' || data.type === 'multi_select') && parsedOptions.length > 0

  return (
    <div
      style={{
        borderColor: isTarget ? '#14532d' : colors.border,
        boxShadow: isTarget ? `0 0 0 2px ${colors.border}44` : undefined,
      }}
      className={`
        bg-[var(--color-bg-secondary)] rounded-xl border-2 w-[280px] transition-all duration-150
        ${isTarget ? 'scale-[1.02] ring-2 ring-accent/25' : ''}
      `}
    >
      {/* Target handle at top — receives connections */}
      <Handle
        type="target"
        position={Position.Top}
        id="target"
        style={{
          width: 14,
          height: 14,
          background: isTarget ? 'var(--color-accent)' : 'var(--color-bg-tertiary)',
          border: `2px solid ${isTarget ? 'var(--color-accent)' : 'var(--color-border-light)'}`,
          transition: 'all 0.15s',
        }}
      />

      {/* Header */}
      <div className="px-4 pt-3 pb-2 border-b border-[var(--color-border)]">
        <div className="flex items-center justify-between">
          <span className="text-xs font-bold text-[var(--color-text-muted)] tracking-wider uppercase">
            Q{data.order}
          </span>
          <span className={`text-[10px] px-2 py-0.5 rounded-full font-medium ${colors.badge}`}>
            {colors.label}
          </span>
        </div>
        <p className="text-sm text-[var(--color-text-primary)] font-medium mt-1.5 line-clamp-3" title={data.text}>
          {data.text}
        </p>
        {data.ai_generated && (
          <div className="mt-1.5 text-[10px] text-[var(--color-accent)] font-medium flex items-center gap-1">
            ✨ AI Generated
          </div>
        )}
      </div>

      {/* Answer option handles */}
      <div className="px-4 py-2 space-y-1">
        {hasOptions ? (
          <>
            <p className="text-[10px] text-[var(--color-text-muted)] uppercase tracking-wider font-semibold mb-1.5">
              Drag to branch →
            </p>
            {parsedOptions.map((opt) => (
              <div key={opt} className="relative flex items-center justify-between group">
                <span className="text-xs text-[var(--color-text-secondary)] truncate max-w-[200px]" title={opt}>
                  {opt}
                </span>
                {/* Source handle per option */}
                <Handle
                  type="source"
                  position={Position.Right}
                  id={`opt_${encodeURIComponent(opt)}`}
                  style={{
                    position: 'relative',
                    right: 'unset',
                    top: 'unset',
                    transform: 'none',
                    width: 10,
                    height: 10,
                    flexShrink: 0,
                    background: 'var(--color-bg-primary)',
                    border: `2px solid ${colors.border}`,
                    cursor: 'crosshair',
                    transition: 'all 0.15s',
                  }}
                  className="group-hover:!scale-125 group-hover:!bg-[var(--color-accent)]"
                />
              </div>
            ))}
          </>
        ) : (
          <p className="text-[10px] text-[var(--color-text-muted)] italic">
            {data.type === 'free_text' ? 'Free text — drag default handle →' : 'No options defined'}
          </p>
        )}

        {/* Default / fallback source handle */}
        <div className="relative flex items-center justify-between pt-1 mt-1 border-t border-[var(--color-border)]">
          <span className="text-[10px] text-[var(--color-text-muted)] italic">Default / Always</span>
          <Handle
            type="source"
            position={Position.Right}
            id="default"
            style={{
              position: 'relative',
              right: 'unset',
              top: 'unset',
              transform: 'none',
              width: 10,
              height: 10,
              flexShrink: 0,
              background: 'var(--color-bg-tertiary)',
              border: '2px solid var(--color-border-light)',
              cursor: 'crosshair',
            }}
            className="hover:!scale-125 hover:!border-[var(--color-accent)]"
          />
        </div>
      </div>
    </div>
  )
}
