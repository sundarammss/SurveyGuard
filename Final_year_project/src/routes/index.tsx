import { createFileRoute } from '@tanstack/react-router'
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
    window.location.href = '/login'
    return null
  }
  
  if (user.role === 'admin') {
    window.location.href = '/admin'
  } else {
    window.location.href = '/enumerator'
  }

  return null
}
