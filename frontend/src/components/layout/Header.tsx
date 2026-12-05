import { JobNotificationPanel } from './JobNotificationPanel'
import { useSidebar } from './SidebarContext'
import { Menu, PanelLeft } from 'lucide-react'

interface HeaderProps {
  title: string
  kicker?: string
  children?: React.ReactNode
}

export function Header({ title, kicker, children }: HeaderProps) {
  const { isCollapsed, toggleSidebar } = useSidebar()

  return (
    <header className="sticky top-0 z-30 grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 border-b border-border-light bg-bg-secondary/95 px-3 backdrop-blur-sm sm:flex sm:gap-4 sm:px-6">
      <div className="flex min-h-14 min-w-0 flex-1 items-center gap-2 sm:min-h-16 sm:gap-3">
        <button
          type="button"
          popoverTarget="mobile-navigation"
          aria-label="Open navigation"
          className="shrink-0 rounded-md p-2.5 text-text-secondary hover:bg-bg-hover hover:text-text-primary lg:hidden"
        >
          <Menu aria-hidden="true" className="size-5" strokeWidth={1.75} />
        </button>
        <button
          type="button"
          onClick={toggleSidebar}
          aria-controls="desktop-navigation"
          aria-expanded={!isCollapsed}
          aria-label={isCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          className="hidden shrink-0 rounded-md p-2.5 text-text-secondary transition-colors hover:bg-bg-hover hover:text-text-primary lg:block"
        >
          <PanelLeft aria-hidden="true" className="size-5" strokeWidth={1.75} />
        </button>
        <div className="min-w-0">
          {kicker && <p className="kicker hidden sm:block leading-none mb-0.5">{kicker}</p>}
          <h1 className="font-display text-lg font-semibold text-text-primary truncate leading-tight">
            {title}
          </h1>
        </div>
      </div>
      {children && (
        <div className="col-span-2 row-start-2 min-w-0 overflow-x-auto pb-3 sm:shrink-0 sm:overflow-visible sm:pb-0">
          {children}
        </div>
      )}
      <div className="col-start-2 row-start-1 shrink-0">
        <JobNotificationPanel />
      </div>
    </header>
  )
}
