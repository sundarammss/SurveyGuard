import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'
import { useCurrentUser } from '@/lib/queries'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { Input } from '@/components/ui/Input'
import { Select } from '@/components/ui/Select'

type Invite = { token: string; expires_at: string }

const formLayout = 'grid items-end gap-3 @min-[30rem]:grid-cols-2 @min-[44rem]:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_auto]'
const submitLayout = 'min-h-11 @min-[30rem]:justify-self-start'

export function WorkspacePanel() {
  const { data: user } = useCurrentUser()
  const workspace = useQuery({
    queryKey: ['workspace', user?.id],
    queryFn: () => api.get<{ id: number | null; name: string }>('/api/workspaces/current'),
    enabled: !!user,
  })

  return (
    <section aria-labelledby="workspace-administration-heading" className="space-y-3">
      <h2 id="workspace-administration-heading" className="font-display text-xl font-semibold text-text-primary">
        Workspace administration
      </h2>
      {workspace.isError ? (
        <Card className="p-4 sm:p-5">
          <p role="alert" className="text-sm text-danger">Could not load workspace details.</p>
        </Card>
      ) : !workspace.data ? (
        <Card className="p-4 sm:p-5">
          <p role="status" className="text-sm text-text-secondary">Loading workspace details…</p>
        </Card>
      ) : workspace.data.id === null && user?.role === 'admin' ? (
        <Organizations userId={user.id} />
      ) : (
        <WorkspaceMembers name={workspace.data.name} canInvite={workspace.data.id !== null} />
      )}
    </section>
  )
}

function Organizations({ userId }: { userId: number }) {
  const queryClient = useQueryClient()
  const queryKey = ['organizations', userId]
  const organizations = useQuery({
    queryKey,
    queryFn: () => api.get<{ id: number; name: string; administrator_count: number }[]>('/api/workspaces'),
  })
  const create = useMutation({
    mutationFn: (form: FormData) => api.post<Invite & { name: string }>('/api/workspaces', {
      name: form.get('name'),
      owner_email: form.get('email'),
    }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey }),
  })

  return (
    <Card className="@container space-y-5 p-4 sm:p-5">
      <div className="space-y-1">
        <h3 className="font-display text-base font-semibold text-text-primary">Organizations</h3>
        <p className="text-sm text-text-secondary">
          Create an organization with its own workspace. Its first administrator sets their password using a one-time invitation.
        </p>
      </div>
      <form className={formLayout} onSubmit={(event) => {
        event.preventDefault()
        const form = event.currentTarget
        create.mutate(new FormData(form), { onSuccess: () => form.reset() })
      }}>
        <Input id="organization-name" name="name" label="Organization name" maxLength={120} className="min-h-11" required />
        <Input id="organization-admin-email" name="email" label="First administrator’s email" type="email" className="min-h-11" required />
        <Button type="submit" className={submitLayout} disabled={create.isPending}>
          {create.isPending ? 'Creating organization…' : 'Create organization'}
        </Button>
      </form>
      {create.isError && <p role="alert" className="text-sm text-danger">{create.error.message}</p>}
      {create.data && <InvitationDetails invitation={create.data} organization={create.data.name} />}
      <div className="space-y-2 border-t border-border pt-4">
        <h4 className="text-sm font-semibold text-text-primary">Existing organizations</h4>
        {organizations.isPending && <p role="status" className="text-sm text-text-secondary">Loading organizations…</p>}
        {organizations.isError && <p role="alert" className="text-sm text-danger">Could not load organizations.</p>}
        {organizations.data?.length === 0 && <p className="text-sm text-text-secondary">No organizations have been created.</p>}
        {organizations.data && organizations.data.length > 0 && (
          <ul className="divide-y divide-border">
            {organizations.data.map(({ id, name, administrator_count }) => (
              <li key={id} className="grid items-baseline gap-x-4 gap-y-1 py-2.5 @min-[30rem]:grid-cols-[minmax(0,1fr)_12rem]">
                <span className="min-w-0 text-sm font-medium wrap-anywhere">{name}</span>
                <span className="text-sm text-text-secondary @min-[30rem]:text-right">
                  {administrator_count === 0 ? 'Awaiting first administrator' : 'Administrator joined'}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </Card>
  )
}

function WorkspaceMembers({ name, canInvite }: { name: string; canInvite: boolean }) {
  const invite = useMutation({
    mutationFn: (form: FormData) => api.post<Invite>('/api/workspaces/invitations', {
      email: form.get('email'),
      role: form.get('role'),
    }),
  })

  return (
    <Card className="@container space-y-5 p-4 sm:p-5">
      <h3 className="font-display text-base font-semibold text-text-primary wrap-anywhere">{name}</h3>
      {canInvite && (
        <form className={formLayout} onSubmit={(event) => {
          event.preventDefault()
          invite.mutate(new FormData(event.currentTarget))
        }}>
          <Input id="workspace-email" name="email" label="Invitee email" type="email" className="min-h-11" required />
          <Select id="workspace-role" name="role" label="Role" className="min-h-11">
            <option value="enumerator">Enumerator</option>
            <option value="organization">Workspace administrator</option>
          </Select>
          <Button type="submit" className={submitLayout} disabled={invite.isPending}>Create invitation</Button>
        </form>
      )}
      {invite.isError && <p role="alert" className="text-sm text-danger">{invite.error.message}</p>}
      {invite.data && <InvitationDetails invitation={invite.data} />}
    </Card>
  )
}

function InvitationDetails({ invitation, organization }: { invitation: Invite; organization?: string }) {
  return (
    <div className="space-y-2 rounded-lg border border-border bg-bg-primary p-3 sm:p-4">
      {organization && <p role="status" className="text-sm font-medium wrap-anywhere">{organization} was created.</p>}
      <Input id="workspace-token" label="One-time invitation code" value={invitation.token} readOnly onFocus={(event) => event.currentTarget.select()} />
      <p className="text-sm text-text-secondary">
        Share the code privately. The invitee can select “Accept a workspace invitation” on the sign-in page
        before {new Date(invitation.expires_at).toLocaleString()}.{organization && ' They then sign in through the Organization portal.'}
      </p>
    </div>
  )
}
