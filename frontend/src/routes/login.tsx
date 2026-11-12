import { createFileRoute, Outlet } from '@tanstack/react-router'
import { Shield } from 'lucide-react'

export const Route = createFileRoute('/login')({
  component: LoginLayout,
})

const PIPELINE_STEPS = [
  {
    index: '01',
    title: 'Collect',
    body: 'Paradata, GPS and per-question timing captured at the point of interview — no shortcuts, no proxies.',
  },
  {
    index: '02',
    title: 'Protect',
    body: 'IsolationForest scoring against each enumerator’s own submission history before data is trusted.',
  },
  {
    index: '03',
    title: 'Release',
    body: 'k-anonymity, l-diversity and Presidio redaction — the dataset is safe to share before it leaves.',
  },
]

function LoginLayout() {
  return (
    <div className="min-h-screen flex bg-[var(--color-bg-primary)] text-[var(--color-text-primary)]">
      {/* Left — ink cover panel */}
      <aside className="hidden lg:flex lg:w-[46%] xl:w-1/2 flex-col justify-between bg-[var(--color-sidebar)] text-[var(--color-sidebar-text-strong)] p-10 xl:p-14 relative overflow-hidden">
        {/* faint oversized ledger index numeral, purely typographic */}
        <span
          aria-hidden
          className="absolute -right-6 top-8 font-display font-semibold text-[220px] leading-none text-[var(--color-sidebar-text-strong)] opacity-[0.04] select-none pointer-events-none"
        >
          SG
        </span>

        {/* Brand row */}
        <div className="flex items-center gap-3 relative">
          <div className="w-9 h-9 rounded-[6px] border border-[var(--color-brass)]/50 bg-[var(--color-brass-muted)] flex items-center justify-center">
            <Shield className="w-5 h-5 text-[var(--color-brass)]" strokeWidth={1.75} />
          </div>
          <span className="font-display font-semibold text-lg tracking-tight">SurveyGuard</span>
        </div>

        {/* Manifesto */}
        <div className="relative max-w-lg">
          <p className="font-mono text-[10px] uppercase tracking-[0.24em] text-[var(--color-brass)]">
            Field Ledger · Privacy-Preserving Surveys
          </p>
          <h1 className="font-display font-semibold text-5xl xl:text-6xl leading-[1.02] tracking-tight mt-5">
            Clean data,<br />
            collected <span className="italic text-[var(--color-brass)]">with dignity.</span>
          </h1>
          <p className="mt-6 text-[13px] text-[var(--color-sidebar-text)] leading-relaxed max-w-md">
            One ledger for the whole survey lifecycle — author the instrument, collect in the
            field, weigh every response for fraud, and release only what anonymization allows.
          </p>

          {/* Pipeline ledger */}
          <ol className="mt-9 border-y border-[var(--color-sidebar-border)] divide-y divide-[var(--color-sidebar-border)]">
            {PIPELINE_STEPS.map((step) => (
              <li key={step.index} className="py-3 flex items-start gap-4">
                <span className="font-mono text-[10px] text-[var(--color-brass)] pt-0.5 w-5 shrink-0">
                  {step.index}
                </span>
                <span>
                  <span className="block font-mono text-[10px] uppercase tracking-[0.18em] text-[var(--color-sidebar-text-strong)]">
                    {step.title}
                  </span>
                  <span className="block text-[11px] text-[var(--color-sidebar-text)] leading-relaxed mt-1">
                    {step.body}
                  </span>
                </span>
              </li>
            ))}
          </ol>
        </div>

        {/* Footer small print */}
        <p className="relative font-mono text-[9px] uppercase tracking-[0.22em] text-[var(--color-sidebar-icon)]">
          SurveyGuard · Fraud-aware field research
        </p>
      </aside>

      {/* Right — form panel */}
      <main className="flex-1 flex flex-col min-h-screen">
        {/* Panel chrome */}
        <div className="h-12 flex items-center justify-between px-6 border-b border-[var(--color-border)] shrink-0">
          <span className="font-mono text-[9px] uppercase tracking-[0.22em] text-text-muted">
            Secure sign-in
          </span>
          <span className="font-mono text-[9px] uppercase tracking-[0.22em] text-text-muted">
            © {new Date().getFullYear()} SurveyGuard
          </span>
        </div>

        <div className="flex-1 flex flex-col items-center justify-center p-6 sm:p-10">
          {/* Compact brand for <lg screens */}
          <div className="lg:hidden flex items-center gap-2.5 mb-8 self-start">
            <div className="w-8 h-8 rounded-[6px] border border-[var(--color-brass)]/60 bg-[var(--color-brass-muted)] flex items-center justify-center">
              <Shield className="w-4 h-4 text-[var(--color-brass)]" strokeWidth={1.75} />
            </div>
            <span className="font-display font-semibold text-lg tracking-tight">SurveyGuard</span>
          </div>
          <Outlet />
        </div>
      </main>
    </div>
  )
}
