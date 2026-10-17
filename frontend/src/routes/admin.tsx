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
    <div className="min-h-screen bg-[var(--color-bg-primary)] flex overflow-x-hidden">
      <Sidebar />
      <main
        className={`flex-1 ${
          isCollapsed ? 'ml-20' : 'ml-64'
        } min-h-screen transition-all duration-300 min-w-0 overflow-x-hidden`}
      >
        <Outlet />
      </main>
    </div>
  )
}
