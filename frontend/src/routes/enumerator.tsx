import { createFileRoute, Outlet } from '@tanstack/react-router'
import { Sidebar } from '@/components/layout/Sidebar'
import { SidebarProvider, useSidebar } from '@/components/layout/SidebarContext'
import { useCurrentUser } from '@/lib/queries'

export const Route = createFileRoute('/enumerator')({
  component: EnumeratorLayout,
})

function EnumeratorLayout() {
  const { data: user, isLoading } = useCurrentUser()

  if (isLoading) {
    return <div className="min-h-screen bg-[var(--color-bg-primary)]" />
  }

  if (!user) {
    window.location.href = '/login'
    return null
  }
  
  if (user.role !== 'enumerator') {
    window.location.href = '/admin'
    return null
  }

  return (
    <SidebarProvider>
      <EnumeratorLayoutContent />
    </SidebarProvider>
  )
}

function EnumeratorLayoutContent() {
  const { isCollapsed } = useSidebar()

  return (
    <div className="min-h-screen bg-[var(--color-bg-primary)] flex overflow-x-hidden">
      <Sidebar />
      <main
        className={`flex-1 ${
          isCollapsed ? 'ml-20' : 'ml-64'
        } min-h-screen transition-all duration-300 min-w-0 overflow-x-hidden`}
      >
        <div className="bg-[var(--color-warning-muted)] text-[var(--color-warning)] p-2 text-center text-sm border-b border-[var(--color-warning)]">
          Field collection: prepare surveys online, then collect offline and sync from your dashboard.
        </div>
        <Outlet />
      </main>
    </div>
  )
}
