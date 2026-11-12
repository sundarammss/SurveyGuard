import { JobNotificationPanel } from './JobNotificationPanel'
import { useSidebar } from './SidebarContext'
import { PanelLeft } from 'lucide-react'

interface HeaderProps {
  title: string
  kicker?: string
  children?: React.ReactNode
}

export function Header({ title, kicker, children }: HeaderProps) {
  const { isCollapsed, toggleSidebar } = useSidebar()

  return (
    <div className="h-16 flex items-center justify-between px-6 border-b border-border-light bg-bg-secondary/80 backdrop-blur-sm sticky top-0 z-30">
      <div className="flex items-center gap-3 min-w-0">
        <button
          onClick={toggleSidebar}
          className="p-2 rounded-[6px] text-text-muted hover:text-text-primary hover:bg-bg-hover transition-colors shrink-0"
          title={isCollapsed ? 'Expand Sidebar' : 'Collapse Sidebar'}
        >
          <PanelLeft className="w-5 h-5" strokeWidth={1.75} />
        </button>
        <div className="min-w-0">
          {kicker && <p className="kicker hidden sm:block leading-none mb-0.5">{kicker}</p>}
          <h1 className="font-display text-lg font-semibold text-text-primary truncate leading-tight">
            {title}
          </h1>
        </div>
      </div>
      <div className="flex items-center space-x-4 shrink-0">
        {children}
        <JobNotificationPanel />
      </div>
    </div>
  )
}
