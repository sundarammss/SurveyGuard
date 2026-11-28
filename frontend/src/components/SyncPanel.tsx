import { useEffect, useState } from 'react'
import { useCurrentUser } from '@/lib/queries'
import { pendingInterviews, syncInterviews, type PendingInterview } from '@/lib/offline'
import { Button } from '@/components/ui/Button'

export function SyncPanel() {
  const { data: user } = useCurrentUser()
  const [items, setItems] = useState<PendingInterview[]>([])
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const [shellReady, setShellReady] = useState(false)
  useEffect(() => {
    if ('serviceWorker' in navigator) void navigator.serviceWorker.ready.then(() => setShellReady(true))
  }, [])
  const [online, setOnline] = useState(navigator.onLine)
  useEffect(() => {
    if (!user) return
    let active = true
    const refresh = () => { void pendingInterviews(user.id).then(rows => { if (active) setItems(rows) }).catch(error => { if (active) setMessage(error.message) }) }
    const sync = () => {
      setOnline(navigator.onLine)
      if (navigator.onLine) void syncInterviews(user.id).catch(error => { if (active) setMessage(error.message) })
      refresh()
    }
    sync()
    const timer = window.setInterval(sync, 30000)
    window.addEventListener('online', sync)
    window.addEventListener('offline', sync)
    window.addEventListener('offline-data', refresh)
    return () => { active = false; clearInterval(timer); window.removeEventListener('online', sync); window.removeEventListener('offline', sync); window.removeEventListener('offline-data', refresh) }
  }, [user?.id])
  return <section className="mb-6 rounded-lg border border-border p-4 space-y-3" aria-label="Interview sync">
    <p className="font-medium">{online ? 'Connected' : 'Offline'} · {items.length} interviews awaiting sync</p>
    <p className="text-sm">{shellReady ? 'Application ready for offline reopening.' : 'Offline reopening is not ready yet. Keep this page open; production installation requires HTTPS or localhost.'}</p>
    <p className="text-sm">Open each survey while connected before fieldwork. Completed interviews are saved on this device and retried while this app is open. Keep this device secure and do not clear browser storage before syncing.</p>
    <Button disabled={busy || !user} onClick={async () => {
      setBusy(true); setMessage('')
      try { await syncInterviews(user!.id, true); setMessage('Sync attempt complete. Unsent interviews remain on this device.') }
      catch (error) { setMessage(error instanceof Error ? error.message : 'Sync unavailable.') }
      finally { setBusy(false) }
    }}>{busy ? 'Syncing…' : 'Sync now'}</Button>
    {message && <p role="status">{message}</p>}
    {items.map(item => <div key={item.id} className="text-sm border-t border-border pt-2">
      <strong>{item.title}</strong> · {new Date(item.createdAt).toLocaleString()} · {item.blocked ? 'Needs attention' : 'Waiting to sync'}
      {item.error && <p>{item.error}</p>}
      <span className="text-xs">Interview reference: {item.id}</span>
    </div>)}
  </section>
}
