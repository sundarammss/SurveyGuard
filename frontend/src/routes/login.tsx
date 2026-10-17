import { createFileRoute, Outlet } from '@tanstack/react-router'
import { Shield } from 'lucide-react'
import { motion } from 'motion/react'

export const Route = createFileRoute('/login')({
  component: LoginLayout,
})

function LoginLayout() {
  return (
    <div className="min-h-screen flex flex-col justify-between bg-[var(--color-bg-primary)] p-4 relative overflow-hidden">
      {/* Abstract Glowing Backgrounds */}
      <div className="absolute top-[-20%] left-[-10%] w-[50%] h-[50%] bg-[var(--color-accent-muted)] rounded-full blur-[120px] pointer-events-none opacity-40 animate-pulse" style={{ animationDuration: '6s' }} />
      <div className="absolute bottom-[-10%] right-[-10%] w-[45%] h-[45%] bg-[var(--color-info-muted)] rounded-full blur-[120px] pointer-events-none opacity-30 animate-pulse" style={{ animationDuration: '8s' }} />

      <div className="flex-1 flex flex-col items-center justify-center py-12 z-10">
        <div className="flex flex-col items-center mb-8">
          <motion.div 
            initial={{ rotate: -10, scale: 0.9 }}
            animate={{ rotate: 0, scale: 1 }}
            transition={{ type: 'spring', stiffness: 200, damping: 15 }}
            className="w-16 h-16 bg-[var(--color-accent-muted)] rounded-2xl flex items-center justify-center mb-4 border border-[var(--color-accent)] shadow-lg shadow-[var(--color-accent-muted)]"
          >
            <Shield className="w-8 h-8 text-[var(--color-accent)]" />
          </motion.div>
          <h1 className="text-3xl font-extrabold text-[var(--color-text-primary)] tracking-tight">SurveyGuard</h1>
          <p className="text-[var(--color-text-secondary)] mt-2 text-center max-w-sm text-sm">
            AI-powered survey protection and fraud detection platform
          </p>
        </div>

        <Outlet />
      </div>

      <div className="text-center text-xs text-[var(--color-text-muted)] py-4 z-10">
        &copy; {new Date().getFullYear()} SurveyGuard. All rights reserved.
      </div>
    </div>
  )
}
