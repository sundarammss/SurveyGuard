import { twMerge } from 'tailwind-merge';

const variants = {
  success: 'bg-accent-muted text-accent border-accent/25',
  warning: 'bg-warning-muted text-warning border-warning/25',
  danger: 'bg-danger-muted text-danger border-danger/25',
  info: 'bg-info-muted text-info border-info/25',
  neutral: 'bg-bg-tertiary text-text-secondary border-border',
} as const;

interface BadgeProps {
  variant?: keyof typeof variants;
  className?: string;
  children: React.ReactNode;
}

export function Badge({ variant = 'neutral', className, children }: BadgeProps) {
  return (
    <span
      className={twMerge(
        'inline-flex items-center gap-1 rounded-[4px] border px-2 py-0.5 font-mono text-[10px] font-medium uppercase tracking-[0.12em]',
        variants[variant],
        className
      )}
    >
      {children}
    </span>
  );
}
