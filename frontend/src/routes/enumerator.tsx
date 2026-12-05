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
    <div className="flex min-h-screen overflow-x-clip bg-bg-primary">
      <Sidebar />
      <main
        className={`min-h-screen min-w-0 flex-1 motion-safe:transition-[margin] motion-safe:duration-300 ${isCollapsed ? 'lg:ml-20' : 'lg:ml-64'}`}
      >
        <div className="border-b border-warning/30 bg-warning-muted px-4 py-2 text-center text-xs text-warning sm:text-sm">
          Field collection: prepare surveys online, then collect offline and sync from your dashboard.
        </div>
        <Outlet />
      </main>
    </div>
  )
}
