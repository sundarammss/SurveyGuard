import { createFileRoute, Navigate } from '@tanstack/react-router'
import { useCurrentUser } from '@/lib/queries'

export const Route = createFileRoute('/')({
  component: Index,
})

function Index() {
  const { data: user, isLoading } = useCurrentUser()

  if (isLoading) {
    return <div className="min-h-screen bg-[var(--color-bg-primary)]" />
  }

  // Handle manual redirect since we can't easily use router redirect in a simple component 
  // without suspense/loaders setup perfectly.
  if (!user) {
    return <Navigate to="/login" />
  }
  
  if (user.role === 'admin' || user.role === 'organization') {
    return <Navigate to="/admin" />
  } else {
    return <Navigate to="/enumerator" />
  }

  return null
}
