import { Link } from '@tanstack/react-router';
import { Compass } from 'lucide-react';

/** Friendly catch-all for unmatched routes (router default). */
export function NotFound() {
  return (
    <div className="min-h-screen flex flex-col items-center justify-center gap-4 bg-[var(--color-bg-primary)] text-[var(--color-text-primary)] px-6 text-center">
      <Compass className="w-10 h-10 text-[var(--color-text-muted)]" />
      <h1 className="text-xl font-semibold">Page not found</h1>
      <p className="text-sm text-[var(--color-text-muted)] max-w-sm">
        This page doesn&apos;t exist or may have been moved. Check the navigation on the left, or head back to the dashboard.
      </p>
      <Link
        to="/admin"
        className="mt-1 text-sm font-medium text-white bg-[var(--color-accent)] hover:opacity-90 px-4 py-2 rounded-lg transition-opacity"
      >
        Go to Dashboard
      </Link>
    </div>
  );
}
