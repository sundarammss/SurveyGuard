import { createFileRoute, Link } from '@tanstack/react-router'
import { motion } from 'motion/react'
import { ArrowRight } from 'lucide-react'

export const Route = createFileRoute('/login/')({
  component: LoginPortalSelector,
})

const PORTALS = [
  {
    to: '/login/admin' as const,
    index: '01',
    title: 'Administrator',
    kicker: 'Console access',
    description:
      'Global configuration, fraud model training, privacy pipelines and user management across the platform.',
  },
  {
    to: '/login/organization' as const,
    index: '02',
    title: 'Organization',
    kicker: 'Client portal',
    description:
      'Run campaigns, manage templates, review anonymized datasets and explore operational analytics.',
  },
  {
    to: '/login/enumerator' as const,
    index: '03',
    title: 'Enumerator',
    kicker: 'Field app',
    description:
      'Pick up assigned surveys, collect responses with GPS and paradata, and sync when the network allows.',
  },
] as const

function LoginPortalSelector() {
  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.35, ease: 'easeOut' }}
      className="w-full max-w-xl mx-auto"
    >
      <div className="mb-6">
        <p className="kicker">Authentication</p>
        <h2 className="font-display text-3xl font-semibold tracking-tight text-text-primary mt-2">
          Choose your portal
        </h2>
        <p className="text-sm text-text-secondary mt-2 leading-relaxed">
          Three doors into the same ledger. Pick the one matching your role on the field team.
        </p>
      </div>

      <div className="border border-border rounded-[10px] bg-bg-secondary shadow-[0_1px_2px_rgba(36,42,33,0.06)] overflow-hidden divide-y divide-border">
        {PORTALS.map((portal) => (
          <Link
            key={portal.to}
            to={portal.to}
            className="group flex items-start gap-5 p-5 hover:bg-bg-hover transition-colors"
          >
            <span className="font-mono text-[10px] text-text-muted pt-1.5 w-6 shrink-0 group-hover:text-accent transition-colors">
              {portal.index}
            </span>
            <span className="flex-1 min-w-0">
              <span className="flex items-baseline justify-between gap-3">
                <span className="font-display text-lg font-semibold text-text-primary tracking-tight">
                  {portal.title}
                </span>
                <span className="font-mono text-[9px] uppercase tracking-[0.18em] text-text-muted group-hover:text-text-secondary transition-colors whitespace-nowrap">
                  {portal.kicker}
                </span>
              </span>
              <span className="block text-xs text-text-secondary leading-relaxed mt-1.5">
                {portal.description}
              </span>
            </span>
            <ArrowRight
              className="w-4 h-4 self-center text-text-muted group-hover:text-accent group-hover:translate-x-1 transition-all shrink-0"
              strokeWidth={1.75}
            />
          </Link>
        ))}
      </div>

      <p className="mt-5 text-center font-mono text-[9px] uppercase tracking-[0.2em] text-text-muted">
        Access is role-scoped · all sign-ins are audit-logged
      </p>
    </motion.div>
  )
}
