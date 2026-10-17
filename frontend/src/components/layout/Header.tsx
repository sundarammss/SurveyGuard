import { JobNotificationPanel } from './JobNotificationPanel'
import { useSidebar } from './SidebarContext'
import { PanelLeft } from 'lucide-react'

interface HeaderProps {
  title: string
  children?: React.ReactNode
}

export function Header({ title, children }: HeaderProps) {
  const { isCollapsed, toggleSidebar } = useSidebar()

  return (
    <div className="h-16 flex items-center justify-between px-6 border-b border-[var(--color-border)] bg-[var(--color-bg-primary)]">
      <div className="flex items-center space-x-3 min-w-0">
        <button
          onClick={toggleSidebar}
          className="p-2 rounded-lg text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)] hover:bg-[var(--color-bg-hover)] transition-colors shrink-0"
          title={isCollapsed ? 'Expand Sidebar' : 'Collapse Sidebar'}
        >
          <PanelLeft className="w-5 h-5" />
        </button>
        <h1 className="text-xl font-semibold text-[var(--color-text-primary)] truncate">
          {title}
        </h1>
      </div>
      <div className="flex items-center space-x-4 shrink-0">
        {children}
        <JobNotificationPanel />
      </div>
    </div>
  )
}
