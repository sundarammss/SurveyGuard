import { createRootRoute, Outlet } from '@tanstack/react-router'
import { useCurrentUser } from '@/lib/queries'
import { ToastProvider } from '@/components/ui/Toast'

export const Route = createRootRoute({
  component: RootComponent,
})

function RootComponent() {
  // We use useCurrentUser to ensure the app knows about auth state globally
  useCurrentUser()

  return (
    <ToastProvider>
      <div className="min-h-screen bg-[var(--color-bg-primary)] text-[var(--color-text-primary)] font-sans antialiased">
        <Outlet />
      </div>
    </ToastProvider>
  )
}
