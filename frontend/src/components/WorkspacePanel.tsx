import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'
import { useCurrentUser } from '@/lib/queries'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { Input } from '@/components/ui/Input'
import { Select } from '@/components/ui/Select'

type Invite = { token: string; expires_at: string }

export function WorkspacePanel() {
  const { data: user } = useCurrentUser()
  const workspace = useQuery({
    queryKey: ['workspace', user?.id],
    queryFn: () => api.get<{ id: number | null; name: string }>('/api/workspaces/current'),
    enabled: !!user,
  })

  if (workspace.isError) return <p role="alert">Could not load workspace details.</p>
  if (!workspace.data) return null
  if (workspace.data.id === null && user?.role === 'admin') return <Organizations userId={user.id} />
  return <WorkspaceMembers name={workspace.data.name} canInvite={workspace.data.id !== null} />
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
    <Card title="Organizations" className="mt-6">
      <p className="mb-4 text-sm text-text-secondary">
        Create an organization with its own workspace. Its first administrator sets their password using a one-time invitation.
      </p>
      <form className="space-y-3" onSubmit={(event) => {
        event.preventDefault()
        const form = event.currentTarget
        create.mutate(new FormData(form), { onSuccess: () => form.reset() })
      }}>
        <Input id="organization-name" name="name" label="Organization name" maxLength={120} required />
        <Input id="organization-admin-email" name="email" label="First administrator’s email" type="email" required />
        <Button type="submit" disabled={create.isPending}>
          {create.isPending ? 'Creating organization…' : 'Create organization'}
        </Button>
      </form>
      {create.isError && <p role="alert" className="mt-3 text-danger">{create.error.message}</p>}
      {create.data && <InvitationDetails invitation={create.data} organization={create.data.name} />}
      <div className="mt-6 border-t border-border pt-4">
        <h3 className="font-semibold">Existing organizations</h3>
        {organizations.isPending && <p role="status">Loading organizations…</p>}
        {organizations.isError && <p role="alert">Could not load organizations.</p>}
        {organizations.data?.length === 0 && <p className="text-sm text-text-secondary">No organizations have been created.</p>}
        {organizations.data && organizations.data.length > 0 && (
          <ul className="mt-2 divide-y divide-border">
            {organizations.data.map(({ id, name, administrator_count }) => (
              <li key={id} className="flex flex-wrap justify-between gap-2 py-2">
                <span>{name}</span>
                <span className="text-sm text-text-secondary">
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
    <Card title={name} className="mt-6">
      {canInvite && (
        <form className="space-y-3" onSubmit={(event) => {
          event.preventDefault()
          invite.mutate(new FormData(event.currentTarget))
        }}>
          <Input id="workspace-email" name="email" label="Invitee email" type="email" required />
          <Select id="workspace-role" name="role" label="Role">
            <option value="enumerator">Enumerator</option>
            <option value="organization">Workspace administrator</option>
          </Select>
          <Button type="submit" disabled={invite.isPending}>Create invitation</Button>
        </form>
      )}
      {invite.isError && <p role="alert" className="mt-3 text-danger">{invite.error.message}</p>}
      {invite.data && <InvitationDetails invitation={invite.data} />}
    </Card>
  )
}

function InvitationDetails({ invitation, organization }: { invitation: Invite; organization?: string }) {
  return (
    <div className="mt-3">
      {organization && <p role="status" className="mb-2 font-medium">{organization} was created.</p>}
      <Input id="workspace-token" label="One-time invitation code" value={invitation.token} readOnly onFocus={(event) => event.currentTarget.select()} />
      <p className="mt-1 text-sm text-text-secondary">
        Share the code privately. The invitee can select “Accept a workspace invitation” on the sign-in page
        before {new Date(invitation.expires_at).toLocaleString()}.{organization && ' They then sign in through the Organization portal.'}
      </p>
    </div>
  )
}
