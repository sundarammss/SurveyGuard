import { Link, useRouterState } from '@tanstack/react-router'
import {
  Shield,
  LayoutDashboard,
  ClipboardList,
  ShieldAlert,
  BarChart3,
  LogOut,
  Lock,
  UploadCloud,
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
    { to: '/admin', icon: LayoutDashboard, label: 'Dashboard' },
    { to: '/admin/surveys', icon: ClipboardList, label: 'Surveys' },
    { to: '/admin/datasets', icon: UploadCloud, label: 'External Datasets' },
    { to: '/admin/fraud', icon: ShieldAlert, label: 'Fraud Detection' },
    { to: '/admin/anonymization/1', icon: Lock, label: 'Data Protection' },
    { to: '/admin/analytics', icon: BarChart3, label: 'Analytics' },
  ]

  const enumeratorLinks = [
    { to: '/enumerator', icon: ClipboardList, label: 'My Surveys' },
  ]

  const links = (user?.role === 'admin' || user?.role === 'organization') ? adminLinks : enumeratorLinks

  return (
    <aside
      className={`fixed left-0 top-0 h-screen bg-[var(--color-bg-secondary)] border-r border-[var(--color-border)] flex flex-col z-40 transition-all duration-300 ${
        isCollapsed ? 'w-20' : 'w-64'
      }`}
    >
      {/* Header / Brand + Collapse Toggle */}
      <div className="h-16 flex items-center justify-between px-4 border-b border-[var(--color-border)]">
        {!isCollapsed ? (
          <div className="flex items-center space-x-2.5 overflow-hidden">
            <Shield className="w-6 h-6 text-[var(--color-accent)] shrink-0" />
            <span className="font-bold text-lg text-[var(--color-text-primary)] truncate">
              SurveyGuard
            </span>
          </div>
        ) : (
          <div className="mx-auto">
            <Shield className="w-6 h-6 text-[var(--color-accent)]" />
          </div>
        )}

        <button
          onClick={toggleSidebar}
          className="p-1.5 rounded-lg text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)] hover:bg-[var(--color-bg-hover)] transition-colors shrink-0"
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
      <nav className="flex-1 py-6 px-3 space-y-1 overflow-y-auto overflow-x-hidden">
        {links.map((link) => {
          const isActive =
            routerState.location.pathname === link.to ||
            (link.to !== '/admin' &&
              link.to !== '/enumerator' &&
              routerState.location.pathname.startsWith(link.to))

          return (
            <Link
              key={link.to}
              to={link.to}
              title={isCollapsed ? link.label : undefined}
              className={`flex items-center py-2.5 rounded-lg text-sm font-medium transition-colors ${
                isCollapsed ? 'justify-center px-0' : 'px-3'
              } ${
                isActive
                  ? 'bg-[var(--color-accent-muted)] text-[var(--color-accent)]'
                  : 'text-[var(--color-text-secondary)] hover:bg-[var(--color-bg-hover)] hover:text-[var(--color-text-primary)]'
              }`}
            >
              <link.icon
                className={`w-5 h-5 shrink-0 ${
                  isActive ? 'text-[var(--color-accent)]' : ''
                } ${!isCollapsed ? 'mr-3' : ''}`}
              />
              {!isCollapsed && <span className="truncate">{link.label}</span>}
            </Link>
          )
        })}
      </nav>

      {/* User profile & Logout footer */}
      <div className="p-3 border-t border-[var(--color-border)] bg-[var(--color-bg-primary)]/40">
        {!isCollapsed ? (
          <>
            <div className="flex flex-col mb-3 px-1">
              <span className="text-sm font-medium text-[var(--color-text-primary)] truncate">
                {user?.name}
              </span>
              <span className="text-xs text-[var(--color-text-muted)] capitalize">
                {user?.role}
              </span>
            </div>
            <button
              onClick={() => logout()}
              className="flex items-center w-full px-3 py-2 rounded-lg text-sm font-medium text-[var(--color-text-secondary)] hover:bg-[var(--color-bg-hover)] hover:text-[var(--color-danger)] transition-colors"
            >
              <LogOut className="w-4 h-4 mr-2.5 shrink-0" />
              <span>Log out</span>
            </button>
          </>
        ) : (
          <button
            onClick={() => logout()}
            title={`Log out (${user?.name})`}
            className="flex items-center justify-center w-full py-2 rounded-lg text-[var(--color-text-secondary)] hover:bg-[var(--color-bg-hover)] hover:text-[var(--color-danger)] transition-colors"
          >
            <LogOut className="w-5 h-5" />
          </button>
        )}
      </div>
    </aside>
  )
}
