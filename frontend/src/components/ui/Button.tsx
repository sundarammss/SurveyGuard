import { type ButtonHTMLAttributes, forwardRef } from 'react';
import { twMerge } from 'tailwind-merge';
import { Loader2 } from 'lucide-react';

const variants = {
  primary:
    'bg-accent text-[#f4f1e6] hover:bg-accent-hover border border-accent shadow-[0_1px_1px_rgba(20,83,45,0.35),inset_0_1px_0_rgba(255,255,255,0.18)]',
  secondary:
    'bg-bg-secondary hover:bg-bg-hover text-text-primary border border-border-light shadow-[0_1px_1px_rgba(36,42,33,0.08)]',
  danger:
    'bg-danger text-[#f4f1e6] hover:bg-[#b9453c] border border-danger shadow-[0_1px_1px_rgba(168,54,46,0.35)]',
  ghost:
    'hover:bg-bg-hover text-text-secondary hover:text-text-primary border border-transparent',
} as const;

const sizes = {
  sm: 'px-3 py-1.5 text-xs rounded-md',
  md: 'px-4 py-2 text-sm rounded-[8px]',
  lg: 'px-6 py-3 text-base rounded-[10px]',
} as const;

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: keyof typeof variants;
  size?: keyof typeof sizes;
  loading?: boolean;
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant = 'primary', size = 'md', loading, disabled, children, ...props }, ref) => (
    <button
      ref={ref}
      disabled={disabled || loading}
      className={twMerge(
        'inline-flex items-center justify-center gap-2 font-medium tracking-[0.01em] transition-colors duration-150 cursor-pointer',
        'disabled:opacity-50 disabled:cursor-not-allowed',
        variants[variant],
        sizes[size],
        className
      )}
      {...props}
    >
      {loading && <Loader2 className="h-4 w-4 animate-spin" />}
      {children}
    </button>
  )
);
Button.displayName = 'Button';
