import { createFileRoute, Outlet, Navigate } from '@tanstack/react-router'
import { Sidebar } from '@/components/layout/Sidebar'
import { SidebarProvider, useSidebar } from '@/components/layout/SidebarContext'
import { useCurrentUser } from '@/lib/queries'

export const Route = createFileRoute('/admin')({
  component: AdminLayout,
})

function AdminLayout() {
  const { data: user, isLoading } = useCurrentUser()

  if (isLoading) {
    return <div className="min-h-screen bg-[var(--color-bg-primary)]" />
  }

  // Redirect to login if not authenticated or not admin/organization
  if (!user) {
    return <Navigate to="/login" />
  }
  
  if (user.role !== 'admin' && user.role !== 'organization') {
    return <Navigate to="/enumerator" />
  }

  return (
    <SidebarProvider>
      <AdminLayoutContent />
    </SidebarProvider>
  )
}

function AdminLayoutContent() {
  const { isCollapsed } = useSidebar()

  return (
    <div className="flex min-h-screen overflow-x-clip bg-bg-primary">
      <Sidebar />
      <main
        className={`min-h-screen min-w-0 flex-1 motion-safe:transition-[margin] motion-safe:duration-300 ${isCollapsed ? 'lg:ml-20' : 'lg:ml-64'}`}
      >
        <Outlet />
      </main>
    </div>
  )
}
