import { createFileRoute, useNavigate, Link } from '@tanstack/react-router'
import { useForm } from '@tanstack/react-form'
import { Building2, ChevronLeft } from 'lucide-react'
import { motion } from 'motion/react'
import { loginSchema } from '@/lib/schemas'
import { useLogin, useCurrentUser, useLogout } from '@/lib/queries'
import { Input } from '@/components/ui/Input'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { useEffect, useState } from 'react'

export const Route = createFileRoute('/login/organization')({
  component: OrganizationLogin,
})

function OrganizationLogin() {
  const { data: user } = useCurrentUser()
  const { mutate: login, isPending, error: apiError } = useLogin()
  const { mutate: logout } = useLogout()
  const navigate = useNavigate()
  const [roleError, setRoleError] = useState<string | null>(null)

  useEffect(() => {
    if (user) {
      if (user.role === 'organization') {
        navigate({ to: '/admin' }) // Organization also uses admin dashboard
      } else {
        // Log out user if already logged in with another role
        logout()
      }
    }
  }, [user, navigate, logout])

  const form = useForm({
    defaultValues: {
      email: '',
      password: '',
    },
    validators: {
      onChange: loginSchema
    },
    onSubmit: async ({ value }) => {
      setRoleError(null)
      login(value, {
        onSuccess: (data) => {
          if (data.role !== 'organization') {
            logout()
            setRoleError('Access Denied: Organization role required for this portal.')
          } else {
            navigate({ to: '/admin' })
          }
        }
      })
    },
  })

  return (
    <motion.div
      initial={{ opacity: 0, scale: 0.96 }}
      animate={{ opacity: 1, scale: 1 }}
      transition={{ duration: 0.3 }}
      className="w-full max-w-md px-4"
    >
      <div className="mb-4">
        <Link to="/login" className="inline-flex items-center text-xs text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)] transition-colors">
          <ChevronLeft className="w-3.5 h-3.5 mr-1" />
          Back to Portal Selector
        </Link>
      </div>

      <Card className="p-6 sm:p-8">
        <div className="flex items-center space-x-3 mb-6 pb-4 border-b border-[var(--color-border)]">
          <div className="w-11 h-11 bg-accent-muted rounded-[8px] flex items-center justify-center border border-accent/25 text-accent">
            <Building2 className="w-5 h-5" />
          </div>
          <div>
            <p className="kicker">SG·02 — Client portal</p>
            <h2 className="font-display text-2xl font-semibold text-[var(--color-text-primary)] tracking-tight">Organization sign-in</h2>
            <p className="text-xs text-[var(--color-text-secondary)]">Manage institutional surveys & datasets</p>
          </div>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault()
            e.stopPropagation()
            form.handleSubmit()
          }}
          className="space-y-4"
        >
          <form.Field
            name="email"
            children={(field) => (
              <Input
                label="Organization Email"
                type="email"
                placeholder="org@surveyguard.org"
                value={field.state.value}
                onBlur={field.handleBlur}
                onChange={(e) => field.handleChange(e.target.value)}
                error={field.state.meta.errors.map(e => typeof e === 'string' ? e : e?.message).filter(Boolean).join(', ')}
              />
            )}
          />

          <form.Field
            name="password"
            children={(field) => (
              <Input
                label="Password"
                type="password"
                placeholder="••••••••"
                value={field.state.value}
                onBlur={field.handleBlur}
                onChange={(e) => field.handleChange(e.target.value)}
                error={field.state.meta.errors.map(e => typeof e === 'string' ? e : e?.message).filter(Boolean).join(', ')}
              />
            )}
          />

          {(apiError || roleError) && (
            <div className="p-3 bg-[var(--color-danger-muted)] text-[var(--color-danger)] text-xs rounded-lg border border-[var(--color-danger)] leading-relaxed">
              {roleError || apiError?.message || 'Invalid organization credentials'}
            </div>
          )}

          <form.Subscribe
            selector={(state) => [state.canSubmit, state.isSubmitting]}
            children={([canSubmit, isSubmitting]) => (
              <Button type="submit" className="w-full mt-4" loading={isSubmitting || isPending} disabled={!canSubmit}>
                Log in as Organization
              </Button>
            )}
          />
          
          <div className="mt-6 text-center text-[11px] text-[var(--color-text-muted)] bg-[var(--color-bg-tertiary)]/60 p-2.5 rounded-[8px] border border-[var(--color-border)]">
            Use <span className="font-mono text-accent font-semibold">org@surveyguard.org</span> / <span className="font-mono text-accent font-semibold">org123</span>
          </div>
        </form>
      </Card>
    </motion.div>
  )
}
