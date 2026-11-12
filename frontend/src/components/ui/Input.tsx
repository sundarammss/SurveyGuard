import { type InputHTMLAttributes, forwardRef } from 'react';
import { twMerge } from 'tailwind-merge';

interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  error?: string;
}

export const Input = forwardRef<HTMLInputElement, InputProps>(
  ({ className, label, error, id, ...props }, ref) => (
    <div className="space-y-1.5">
      {label && (
        <label htmlFor={id} className="kicker block">
          {label}
        </label>
      )}
      <input
        ref={ref}
        id={id}
        className={twMerge(
          'w-full rounded-[8px] border bg-bg-secondary px-3.5 py-2.5 text-sm text-text-primary',
          'placeholder:text-text-muted shadow-[inset_0_1px_2px_rgba(36,42,33,0.06)]',
          'focus:outline-none focus:ring-2 focus:ring-accent/25 focus:border-accent',
          'transition-shadow transition-colors duration-150',
          error ? 'border-danger' : 'border-border-light',
          className
        )}
        {...props}
      />
      {error && <p className="text-xs text-danger mt-1">{error}</p>}
    </div>
  )
);
Input.displayName = 'Input';
