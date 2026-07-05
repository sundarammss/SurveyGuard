import { Link, useRouterState } from '@tanstack/react-router'
import { Shield, LayoutDashboard, ClipboardList, ShieldAlert, BarChart3, LogOut } from 'lucide-react'
import { useLogout, useCurrentUser } from '@/lib/queries'

export function Sidebar() {
  const { data: user } = useCurrentUser()
  const { mutate: logout } = useLogout()
  const routerState = useRouterState()

  const adminLinks = [
    { to: '/admin', icon: LayoutDashboard, label: 'Dashboard' },
    { to: '/admin/surveys', icon: ClipboardList, label: 'Surveys' },
    { to: '/admin/fraud', icon: ShieldAlert, label: 'Fraud Detection' },
    { to: '/admin/analytics', icon: BarChart3, label: 'Analytics' },
  ]

  const enumeratorLinks = [
    { to: '/enumerator', icon: ClipboardList, label: 'My Surveys' },
  ]

  const links = user?.role === 'admin' ? adminLinks : enumeratorLinks

  return (
    <div className="w-64 bg-[var(--color-bg-secondary)] border-r border-[var(--color-border)] h-screen flex flex-col fixed left-0 top-0">
      <div className="h-16 flex items-center px-6 border-b border-[var(--color-border)]">
        <Shield className="w-6 h-6 text-[var(--color-accent)] mr-2" />
        <span className="font-bold text-lg text-[var(--color-text-primary)]">SurveyGuard</span>
      </div>

      <nav className="flex-1 py-6 px-4 space-y-1">
        {links.map((link) => {
          const isActive = routerState.location.pathname === link.to || 
            (link.to !== '/admin' && link.to !== '/enumerator' && routerState.location.pathname.startsWith(link.to))
            
          return (
            <Link
              key={link.to}
              to={link.to}
              className={`flex items-center px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
                isActive
                  ? 'bg-[var(--color-accent-muted)] text-[var(--color-accent)]'
                  : 'text-[var(--color-text-secondary)] hover:bg-[var(--color-bg-hover)] hover:text-[var(--color-text-primary)]'
              }`}
            >
              <link.icon className={`w-5 h-5 mr-3 ${isActive ? 'text-[var(--color-accent)]' : ''}`} />
              {link.label}
            </Link>
          )
        })}
      </nav>

      <div className="p-4 border-t border-[var(--color-border)]">
        <div className="flex flex-col mb-4 px-2">
          <span className="text-sm font-medium text-[var(--color-text-primary)]">{user?.full_name}</span>
          <span className="text-xs text-[var(--color-text-muted)] capitalize">{user?.role}</span>
        </div>
        <button
          onClick={() => logout()}
          className="flex items-center w-full px-3 py-2 rounded-lg text-sm font-medium text-[var(--color-text-secondary)] hover:bg-[var(--color-bg-hover)] hover:text-[var(--color-danger)] transition-colors"
        >
          <LogOut className="w-5 h-5 mr-3" />
          Log out
        </button>
      </div>
    </div>
  )
}
