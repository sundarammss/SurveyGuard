import { createFileRoute, Outlet } from '@tanstack/react-router'
import { Sidebar } from '@/components/layout/Sidebar'
import { useCurrentUser } from '@/lib/queries'

export const Route = createFileRoute('/admin')({
  component: AdminLayout,
  beforeLoad: async () => {
    // If we wanted to check auth strictly before load, we could pass a query client here.
    // For simplicity, we handle redirect in the component or via a router context.
  },
})

function AdminLayout() {
  const { data: user, isLoading } = useCurrentUser()

  if (isLoading) {
    return <div className="min-h-screen bg-[var(--color-bg-primary)]" />
  }

  // Redirect to login if not authenticated or not admin
  if (!user) {
    window.location.href = '/login'
    return null
  }
  
  if (user.role !== 'admin') {
    window.location.href = '/enumerator'
    return null
  }

  return (
    <div className="min-h-screen bg-[var(--color-bg-primary)] flex">
      <Sidebar />
      <main className="flex-1 ml-64 min-h-screen">
        <Outlet />
      </main>
    </div>
  )
}
