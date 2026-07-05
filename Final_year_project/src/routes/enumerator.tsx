import { createFileRoute, Outlet } from '@tanstack/react-router'
import { Sidebar } from '@/components/layout/Sidebar'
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
    <div className="min-h-screen bg-[var(--color-bg-primary)] flex">
      <Sidebar />
      <main className="flex-1 ml-64 min-h-screen">
        <div className="bg-[var(--color-warning-muted)] text-[var(--color-warning)] p-2 text-center text-sm border-b border-[var(--color-warning)]">
          Note: This desktop interface is a stand-in for a field mobile app in production.
        </div>
        <Outlet />
      </main>
    </div>
  )
}
