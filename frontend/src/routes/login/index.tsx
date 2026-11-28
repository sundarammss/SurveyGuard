import { createFileRoute, Link } from '@tanstack/react-router'
import { motion } from 'motion/react'
import { ArrowRight } from 'lucide-react'
import { useMutation } from '@tanstack/react-query'
import { api } from '@/lib/api'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'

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
      'Collect field survey responses with GPS and interview timing.',
  },
] as const

function LoginPortalSelector() {
  const accept = useMutation({
    mutationFn: (form: FormData) => api.post<{ email: string; role: 'organization' | 'enumerator' }>(
      '/api/workspaces/invitations/accept',
      { name: form.get('name'), token: form.get('token'), password: form.get('password') },
    ),
  })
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

      <details className="mt-5 rounded-lg border border-border p-4">
        <summary className="cursor-pointer text-sm font-medium">Accept a workspace invitation</summary>
        {accept.data ? (
          <p role="status" className="mt-3 text-sm">
            Account created for {accept.data.email}.{' '}
            <Link className="underline" to={accept.data.role === 'organization' ? '/login/organization' : '/login/enumerator'}>Sign in</Link>
          </p>
        ) : (
          <form className="mt-3 space-y-3" onSubmit={(event) => {
            event.preventDefault()
            accept.mutate(new FormData(event.currentTarget))
          }}>
            <Input id="invite-token" name="token" label="Invitation code" autoComplete="off" required />
            <Input id="invite-name" name="name" label="Name" autoComplete="name" required />
            <Input id="invite-password" name="password" label="Password" type="password" autoComplete="new-password" minLength={12} maxLength={72} required />
            <Button type="submit" disabled={accept.isPending}>Accept invitation</Button>
            {accept.isError && <p role="alert" className="text-danger">{accept.error.message}</p>}
          </form>
        )}
      </details>
    </motion.div>
  )
}
