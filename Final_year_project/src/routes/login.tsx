import { createFileRoute, useNavigate } from '@tanstack/react-router'
import { useForm } from '@tanstack/react-form'
import { Shield } from 'lucide-react'
import { motion } from 'motion/react'
import { loginSchema } from '@/lib/schemas'
import { useLogin, useCurrentUser } from '@/lib/queries'
import { Input } from '@/components/ui/Input'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { useEffect } from 'react'

export const Route = createFileRoute('/login')({
  component: Login,
})

function Login() {
  const { data: user, isLoading: isUserLoading } = useCurrentUser()
  const { mutate: login, isPending, error } = useLogin()
  const navigate = useNavigate()

  useEffect(() => {
    if (user) {
      navigate({ to: user.role === 'admin' ? '/admin' : '/enumerator' })
    }
  }, [user, navigate])

  const form = useForm({
    defaultValues: {
      email: '',
      password: '',
    },
    validators: {
      onChange: loginSchema
    },
    onSubmit: async ({ value }) => {
      login(value)
    },
  })

  if (isUserLoading) {
    return <div className="min-h-screen flex items-center justify-center bg-[var(--color-bg-primary)]" />
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-[var(--color-bg-primary)] p-4">
      <motion.div
        initial={{ opacity: 0, scale: 0.95 }}
        animate={{ opacity: 1, scale: 1 }}
        transition={{ duration: 0.3 }}
        className="w-full max-w-md"
      >
        <div className="flex flex-col items-center mb-8">
          <div className="w-16 h-16 bg-[var(--color-accent-muted)] rounded-2xl flex items-center justify-center mb-4 border border-[var(--color-accent)]">
            <Shield className="w-8 h-8 text-[var(--color-accent)]" />
          </div>
          <h1 className="text-3xl font-bold text-[var(--color-text-primary)] tracking-tight">SurveyGuard</h1>
          <p className="text-[var(--color-text-secondary)] mt-2 text-center max-w-sm">
            AI-powered survey protection and fraud detection platform
          </p>
        </div>

        <Card className="p-6 sm:p-8">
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
                  label="Email"
                  type="email"
                  placeholder="admin@surveyguard.org"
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

            {error && (
              <div className="p-3 bg-[var(--color-danger-muted)] text-[var(--color-danger)] text-sm rounded-lg border border-[var(--color-danger)]">
                {error.message || 'Invalid email or password'}
              </div>
            )}

            <form.Subscribe
              selector={(state) => [state.canSubmit, state.isSubmitting]}
              children={([canSubmit, isSubmitting]) => (
                <Button type="submit" className="w-full mt-6" loading={isSubmitting || isPending} disabled={!canSubmit}>
                  Log in
                </Button>
              )}
            />
            
            <div className="mt-4 text-center text-xs text-[var(--color-text-muted)]">
              Use <span className="font-mono bg-[var(--color-bg-tertiary)] px-1 rounded">admin@surveyguard.org</span> / <span className="font-mono bg-[var(--color-bg-tertiary)] px-1 rounded">admin123</span>
            </div>
          </form>
        </Card>
      </motion.div>
    </div>
  )
}
