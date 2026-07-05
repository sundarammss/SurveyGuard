import { Handle, Position } from '@xyflow/react'

export function QuestionNode({ data }: { data: any }) {
  const typeColors = {
    single_select: 'border-green-500',
    multi_select: 'border-blue-500',
    free_text: 'border-purple-500',
  }

  const borderColor = typeColors[data.type as keyof typeof typeColors] || 'border-gray-500'

  return (
    <div className={`bg-[var(--color-bg-secondary)] rounded-lg p-4 border-2 ${borderColor} w-[250px] shadow-[var(--shadow)]`}>
      <Handle type="target" position={Position.Top} className="w-3 h-3 !bg-[var(--color-bg-tertiary)] !border-2 !border-[var(--color-border)]" />
      
      <div className="flex items-center justify-between mb-2">
        <span className="text-xs font-medium text-[var(--color-text-muted)]">Q{data.order}</span>
        <span className="text-[10px] px-2 py-0.5 rounded-full bg-[var(--color-bg-tertiary)] text-[var(--color-text-secondary)] capitalize">
          {data.type.replace('_', ' ')}
        </span>
      </div>
      
      <p className="text-sm text-[var(--color-text-primary)] font-medium line-clamp-2" title={data.text}>
        {data.text}
      </p>
      
      {data.ai_generated && (
        <div className="mt-2 text-[10px] text-[var(--color-accent)] font-medium flex items-center">
          ✨ AI Generated
        </div>
      )}

      <Handle type="source" position={Position.Bottom} className="w-3 h-3 !bg-[var(--color-bg-tertiary)] !border-2 !border-[var(--color-border)]" />
    </div>
  )
}
