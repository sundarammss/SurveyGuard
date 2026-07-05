import { createRootRoute, Outlet } from '@tanstack/react-router'

import { useCurrentUser } from '@/lib/queries'

export const Route = createRootRoute({
  component: RootComponent,
})

function RootComponent() {
  // We use useCurrentUser to ensure the app knows about auth state globally
  useCurrentUser()

  return (
    <div className="min-h-screen bg-[var(--color-bg-primary)] text-[var(--color-text-primary)] font-sans antialiased">
      <Outlet />
    </div>
  )
}
