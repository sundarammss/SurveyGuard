import { useRef } from 'react'
import { Link, useRouterState } from '@tanstack/react-router'
import {
  Shield,
  LayoutDashboard,
  ClipboardList,
  ShieldAlert,
  Database,
  LogOut,
  ShieldCheck,
  X,
} from 'lucide-react'
import { useLogout, useCurrentUser } from '@/lib/queries'
import { useSidebar } from './SidebarContext'

const ADMIN_LINKS = [
  { to: '/admin', icon: LayoutDashboard, label: 'Dashboard' },
  { to: '/admin/surveys', icon: ClipboardList, label: 'Surveys' },
  { to: '/admin/anonymization', icon: ShieldCheck, label: 'Anonymization' },
  { to: '/admin/fraud', icon: ShieldAlert, label: 'Fraud Detection' },
  { to: '/admin/analytics/parquet', icon: Database, label: 'Survey Analytics' },
] as const

const ENUMERATOR_LINKS = [
  { to: '/enumerator', icon: ClipboardList, label: 'My Surveys' },
] as const

function SidebarContent({ compact = false, onNavigate }: { compact?: boolean; onNavigate?: () => void }) {
  const { data: user } = useCurrentUser()
  const { mutate: logout } = useLogout()
  const pathname = useRouterState({ select: (state) => state.location.pathname.replace(/\/$/, '') })
  const links = user?.role === 'admin' || user?.role === 'organization' ? ADMIN_LINKS : ENUMERATOR_LINKS

  return (
    <>
      <div className={`flex h-16 shrink-0 items-center gap-2.5 border-b border-sidebar-border px-4 ${compact ? 'justify-center' : ''}`}>
        <span className="flex size-8 shrink-0 items-center justify-center rounded-md border border-brass/50 bg-brass-muted">
          <Shield aria-hidden="true" className="size-4.5 text-brass" strokeWidth={1.75} />
        </span>
        {!compact && <span className="font-display text-lg font-semibold tracking-tight text-sidebar-text-strong">SurveyGuard</span>}
        {onNavigate && (
          <button
            type="button"
            aria-label="Close navigation"
            popoverTarget="mobile-navigation"
            popoverTargetAction="hide"
            className="ml-auto rounded-md p-2 text-sidebar-text hover:bg-sidebar-raised hover:text-sidebar-text-strong"
          >
            <X aria-hidden="true" className="size-5" />
          </button>
        )}
      </div>

      <nav aria-label="Main navigation" className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
        {links.map(({ to, icon: Icon, label }) => {
          const exact = to === '/admin'
          const isActive = pathname === to || (!exact && pathname.startsWith(to + '/'))

          return (
            <Link
              key={to}
              to={to}
              onClick={onNavigate}
              activeOptions={{ exact }}
              title={compact ? label : undefined}
              aria-label={compact ? label : undefined}
              className={`group relative flex min-h-11 items-center gap-3 rounded-md px-3 text-sm font-medium transition-colors focus-visible:outline-brass ${compact ? 'justify-center' : ''} ${
                isActive
                  ? 'bg-brass-muted text-sidebar-text-strong'
                  : 'text-sidebar-text hover:bg-sidebar-raised hover:text-sidebar-text-strong'
              }`}
            >
              {isActive && (
                <span aria-hidden="true" className="absolute left-0 top-1/2 h-5 w-0.5 -translate-y-1/2 rounded-r-full bg-brass" />
              )}
              <Icon
                aria-hidden="true"
                className={`size-[18px] shrink-0 ${isActive ? 'text-brass' : 'text-sidebar-icon group-hover:text-sidebar-text'}`}
                strokeWidth={1.75}
              />
              {!compact && <span className="truncate">{label}</span>}
            </Link>
          )
        })}
      </nav>

      <div className="shrink-0 border-t border-sidebar-border p-3">
        {!compact && (
          <div className="mb-2 flex items-center gap-3 px-2 pt-1">
            <span aria-hidden="true" className="flex size-8 shrink-0 items-center justify-center rounded-full border border-sidebar-border bg-sidebar-raised font-mono text-xs font-semibold uppercase text-brass">
              {user?.name?.slice(0, 2)}
            </span>
            <div className="flex min-w-0 flex-col">
              <span className="truncate text-sm font-medium leading-tight text-sidebar-text-strong">{user?.name}</span>
              <span className="mt-0.5 text-xs capitalize text-sidebar-text">{user?.role}</span>
            </div>
          </div>
        )}
        <button
          type="button"
          onClick={() => logout()}
          aria-label={compact ? 'Sign out' : undefined}
          title={compact ? 'Sign out' : undefined}
          className={`flex min-h-11 w-full items-center gap-2.5 rounded-md px-3 text-sm font-medium text-sidebar-text transition-colors hover:bg-sidebar-raised hover:text-[#e0a39a] focus-visible:outline-brass ${compact ? 'justify-center' : ''}`}
        >
          <LogOut aria-hidden="true" className="size-4 shrink-0" strokeWidth={1.75} />
          {!compact && 'Sign out'}
        </button>
      </div>
    </>
  )
}

export function Sidebar() {
  const { isCollapsed } = useSidebar()
  const mobileNavRef = useRef<HTMLDivElement>(null)

  return (
    <>
      <aside
        id="desktop-navigation"
        className={`fixed inset-y-0 left-0 z-40 hidden flex-col border-r border-sidebar-border bg-sidebar motion-safe:transition-[width] motion-safe:duration-300 lg:flex ${isCollapsed ? 'w-20' : 'w-64'}`}
      >
        <SidebarContent compact={isCollapsed} />
      </aside>
      <div
        id="mobile-navigation"
        ref={mobileNavRef}
        popover="auto"
        className="fixed inset-y-0 left-0 right-auto m-0 hidden h-dvh max-h-none w-72 max-w-[calc(100vw-2rem)] flex-col border-r border-sidebar-border bg-sidebar shadow-xl backdrop:bg-black/35 max-lg:open:flex"
      >
        <SidebarContent onNavigate={() => mobileNavRef.current?.hidePopover()} />
      </div>
    </>
  )
}
