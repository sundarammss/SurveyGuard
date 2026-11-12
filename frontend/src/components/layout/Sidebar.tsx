import { Link, useRouterState } from '@tanstack/react-router'
import {
  Shield,
  LayoutDashboard,
  ClipboardList,
  ShieldAlert,
  Database,
  LogOut,
  ShieldCheck,
  ChevronLeft,
  ChevronRight,
} from 'lucide-react'
import { useLogout, useCurrentUser } from '@/lib/queries'
import { useSidebar } from './SidebarContext'

export function Sidebar() {
  const { data: user } = useCurrentUser()
  const { mutate: logout } = useLogout()
  const routerState = useRouterState()
  const { isCollapsed, toggleSidebar } = useSidebar()

  const adminLinks = [
    { to: '/admin', icon: LayoutDashboard, label: 'Dashboard', index: '01' },
    { to: '/admin/surveys', icon: ClipboardList, label: 'Surveys', index: '02' },
    { to: '/admin/anonymization', icon: ShieldCheck, label: 'Anonymization', index: '03' },
    { to: '/admin/fraud', icon: ShieldAlert, label: 'Fraud Detection', index: '04' },
    { to: '/admin/analytics/parquet', icon: Database, label: 'Survey Analytics', index: '05' },
  ]

  const enumeratorLinks = [
    { to: '/enumerator', icon: ClipboardList, label: 'My Surveys', index: '01' },
  ]

  const links = (user?.role === 'admin' || user?.role === 'organization') ? adminLinks : enumeratorLinks

  // Longest-prefix active matching so nested routes win over shorter
  // parent routes (e.g. the /admin/analytics/* family).
  const activeTo = links
    .filter((link) =>
      routerState.location.pathname === link.to ||
      (link.to !== '/admin' && link.to !== '/enumerator' &&
        routerState.location.pathname.startsWith(link.to + '/')))
    .sort((a, b) => b.to.length - a.to.length)[0]?.to

  return (
    <aside
      className={`fixed left-0 top-0 h-screen bg-[var(--color-sidebar)] border-r border-[var(--color-sidebar-border)] flex flex-col z-40 transition-all duration-300 ${
        isCollapsed ? 'w-20' : 'w-64'
      }`}
    >
      {/* Brand header */}
      <div className="h-16 flex items-center justify-between px-4 border-b border-[var(--color-sidebar-border)] shrink-0">
        {!isCollapsed ? (
          <div className="flex items-center gap-2.5 overflow-hidden">
            <div className="w-8 h-8 rounded-[6px] border border-[var(--color-brass)]/50 bg-[var(--color-brass-muted)] flex items-center justify-center shrink-0">
              <Shield className="w-4.5 h-4.5 text-[var(--color-brass)]" strokeWidth={1.75} />
            </div>
            <div className="min-w-0">
              <span className="block font-display font-semibold text-[17px] leading-none text-[var(--color-sidebar-text-strong)] tracking-tight">
                SurveyGuard
              </span>
              <span className="block font-mono text-[9px] uppercase tracking-[0.18em] text-[var(--color-sidebar-icon)] mt-1">
                Field Ledger · v1
              </span>
            </div>
          </div>
        ) : (
          <div className="mx-auto w-8 h-8 rounded-[6px] border border-[var(--color-brass)]/50 bg-[var(--color-brass-muted)] flex items-center justify-center">
            <Shield className="w-4 h-4 text-[var(--color-brass)]" strokeWidth={1.75} />
          </div>
        )}

        <button
          onClick={toggleSidebar}
          className="p-1.5 rounded-[6px] text-[var(--color-sidebar-icon)] hover:text-[var(--color-sidebar-text-strong)] hover:bg-[var(--color-sidebar-raised)] transition-colors shrink-0"
          title={isCollapsed ? 'Expand Sidebar' : 'Collapse Sidebar'}
        >
          {isCollapsed ? (
            <ChevronRight className="w-4 h-4" />
          ) : (
            <ChevronLeft className="w-4 h-4" />
          )}
        </button>
      </div>

      {/* Nav links */}
      <nav className="flex-1 py-5 px-3 space-y-0.5 overflow-y-auto overflow-x-hidden">
        {!isCollapsed && (
          <p className="px-3 pb-2 font-mono text-[9px] uppercase tracking-[0.2em] text-[var(--color-sidebar-icon)]">
            {user?.role === 'enumerator' ? 'Field operations' : 'Console'}
          </p>
        )}
        {links.map((link) => {
          const isActive = routerState.location.pathname === activeTo

          return (
            <Link
              key={link.to}
              to={link.to}
              title={isCollapsed ? link.label : undefined}
              className={`group relative flex items-center py-2.5 rounded-[6px] text-[13px] transition-colors duration-150 ${
                isCollapsed ? 'justify-center px-0' : 'px-3'
              } ${
                isActive
                  ? 'bg-[var(--color-brass-muted)] text-[var(--color-sidebar-text-strong)]'
                  : 'text-[var(--color-sidebar-text)] hover:bg-[var(--color-sidebar-raised)] hover:text-[var(--color-sidebar-text-strong)]'
              }`}
            >
              {isActive && (
                <span className="absolute left-0 top-1/2 -translate-y-1/2 h-5 w-[2.5px] rounded-r-full bg-[var(--color-brass)]" />
              )}
              <link.icon
                className={`w-[18px] h-[18px] shrink-0 ${
                  isActive ? 'text-[var(--color-brass)]' : 'text-[var(--color-sidebar-icon)] group-hover:text-[var(--color-sidebar-text)]'
                } ${!isCollapsed ? 'mr-3' : ''} transition-colors`}
                strokeWidth={1.75}
              />
              {!isCollapsed && <span className="truncate">{link.label}</span>}
              {!isCollapsed && (
                <span className="ml-auto font-mono text-[9px] text-[var(--color-sidebar-icon)] group-hover:text-[var(--color-sidebar-text)] transition-colors">
                  {link.index}
                </span>
              )}
            </Link>
          )
        })}
      </nav>

      {/* User profile & Logout footer */}
      <div className="p-3 border-t border-[var(--color-sidebar-border)] shrink-0">
        {!isCollapsed ? (
          <>
            <div className="flex items-center gap-3 px-2 mb-2 pt-1">
              <div className="w-8 h-8 rounded-full border border-[var(--color-sidebar-border)] bg-[var(--color-sidebar-raised)] flex items-center justify-center shrink-0">
                <span className="font-mono text-[10px] font-semibold text-[var(--color-brass)] uppercase">
                  {user?.name?.slice(0, 2) ?? '—'}
                </span>
              </div>
              <div className="flex flex-col min-w-0">
                <span className="text-[13px] font-medium text-[var(--color-sidebar-text-strong)] truncate leading-tight">
                  {user?.name}
                </span>
                <span className="font-mono text-[9px] uppercase tracking-[0.16em] text-[var(--color-sidebar-icon)] mt-0.5">
                  {user?.role}
                </span>
              </div>
            </div>
            <button
              onClick={() => logout()}
              className="flex items-center w-full px-3 py-2 rounded-[6px] text-[13px] font-medium text-[var(--color-sidebar-text)] hover:bg-[var(--color-sidebar-raised)] hover:text-[#e0a39a] transition-colors"
            >
              <LogOut className="w-4 h-4 mr-2.5 shrink-0" strokeWidth={1.75} />
              <span>Sign out</span>
            </button>
          </>
        ) : (
          <button
            onClick={() => logout()}
            title={`Sign out (${user?.name})`}
            className="flex items-center justify-center w-full py-2 rounded-[6px] text-[var(--color-sidebar-text)] hover:bg-[var(--color-sidebar-raised)] hover:text-[#e0a39a] transition-colors"
          >
            <LogOut className="w-5 h-5" strokeWidth={1.75} />
          </button>
        )}
      </div>
    </aside>
  )
}
