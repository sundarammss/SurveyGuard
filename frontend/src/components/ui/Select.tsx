import { type SelectHTMLAttributes, forwardRef } from 'react';
import { twMerge } from 'tailwind-merge';
import { ChevronDown } from 'lucide-react';

interface SelectProps extends SelectHTMLAttributes<HTMLSelectElement> {
  label?: string;
  error?: string;
}

export const Select = forwardRef<HTMLSelectElement, SelectProps>(
  ({ className, label, error, id, children, ...props }, ref) => (
    <div className="space-y-1.5">
      {label && (
        <label htmlFor={id} className="kicker block">
          {label}
        </label>
      )}
      <div className="relative">
        <select
          ref={ref}
          id={id}
          className={twMerge(
            'w-full appearance-none rounded-[8px] border bg-bg-secondary px-3.5 py-2.5 pr-10 text-sm text-text-primary',
            'shadow-[inset_0_1px_2px_rgba(36,42,33,0.06)]',
            'focus:outline-none focus:ring-2 focus:ring-accent/25 focus:border-accent',
            'transition-shadow transition-colors duration-150',
            error ? 'border-danger' : 'border-border-light',
            className
          )}
          {...props}
        >
          {children}
        </select>
        <ChevronDown className="pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted" />
      </div>
      {error && <p className="text-xs text-danger mt-1">{error}</p>}
    </div>
  )
);
Select.displayName = 'Select';
