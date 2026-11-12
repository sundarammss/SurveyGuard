import { createFileRoute, useNavigate } from '@tanstack/react-router'
import { useForm } from '@tanstack/react-form'
import { Header } from '@/components/layout/Header'
import { PageContainer } from '@/components/layout/PageContainer'
import { Card } from '@/components/ui/Card'
import { Input } from '@/components/ui/Input'
import { Button } from '@/components/ui/Button'
import { surveyCreateSchema } from '@/lib/schemas'
import { useCreateSurvey } from '@/lib/queries'

export const Route = createFileRoute('/admin/surveys/new')({
  component: CreateSurvey,
})

function CreateSurvey() {
  const navigate = useNavigate()
  const { mutate: createSurvey, isPending } = useCreateSurvey()

  const form = useForm({
    defaultValues: {
      title: '',
      description: '',
    },
    validators: {
      onChange: surveyCreateSchema
    },
    onSubmit: async ({ value }) => {
      createSurvey(value, {
        onSuccess: () => {
          navigate({ to: '/admin/surveys' })
        }
      })
    },
  })

  return (
    <>
      <Header kicker="Surveys / New instrument" title="Create Survey" />
      <PageContainer>
        <div className="max-w-2xl mx-auto">
          <Card className="p-6">
            <form
              onSubmit={(e) => {
                e.preventDefault()
                e.stopPropagation()
                form.handleSubmit()
              }}
              className="space-y-6"
            >
              <form.Field
                name="title"
                children={(field) => (
                  <Input
                    label="Survey Title"
                    value={field.state.value}
                    onBlur={field.handleBlur}
                    onChange={(e) => field.handleChange(e.target.value)}
                    error={field.state.meta.errors.map(e => typeof e === 'string' ? e : e?.message).filter(Boolean).join(', ')}
                  />
                )}
              />

              <form.Field
                name="description"
                children={(field) => (
                  <div className="space-y-1.5">
                    <label className="block text-sm font-medium text-[var(--color-text-primary)]">Description</label>
                    <textarea
                      className="w-full bg-[var(--color-bg-tertiary)] border border-[var(--color-border)] rounded-lg px-3 py-2 text-sm text-[var(--color-text-primary)] focus:outline-none focus:border-[var(--color-accent)] transition-colors min-h-[100px]"
                      value={field.state.value}
                      onBlur={field.handleBlur}
                      onChange={(e) => field.handleChange(e.target.value)}
                    />
                    {field.state.meta.errors.length > 0 && (
                      <p className="text-[var(--color-danger)] text-xs mt-1">
                        {field.state.meta.errors.map(e => typeof e === 'string' ? e : e?.message).filter(Boolean).join(', ')}
                      </p>
                    )}
                  </div>
                )}
              />

              <div className="flex justify-end space-x-3">
                <Button type="button" variant="ghost" onClick={() => navigate({ to: '/admin/surveys' })}>
                  Cancel
                </Button>
                <form.Subscribe
                  selector={(state) => [state.canSubmit, state.isSubmitting]}
                  children={([canSubmit, isSubmitting]) => (
                    <Button type="submit" loading={isSubmitting || isPending} disabled={!canSubmit}>
                      Create Survey
                    </Button>
                  )}
                />
              </div>
            </form>
          </Card>
        </div>
      </PageContainer>
    </>
  )
}
