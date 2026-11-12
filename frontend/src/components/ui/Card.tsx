import type { HTMLAttributes, ReactNode } from 'react';
import { twMerge } from 'tailwind-merge';

interface CardProps extends HTMLAttributes<HTMLDivElement> {
  title?: string;
  actions?: ReactNode;
}

export function Card({ className, title, actions, children, ...props }: CardProps) {
  return (
    <div
      className={twMerge(
        'rounded-[10px] border border-border bg-bg-secondary',
        'shadow-[0_1px_2px_rgba(36,42,33,0.06),inset_0_1px_0_rgba(255,255,255,0.55)]',
        'transition-colors duration-200',
        className
      )}
      {...props}
    >
      {(title || actions) && (
        <div className="flex items-center justify-between gap-3 px-5 pt-4 pb-3 border-b border-border">
          {title && <h3 className="font-display text-[15px] font-semibold text-text-primary">{title}</h3>}
          {actions && <div className="flex items-center gap-2">{actions}</div>}
        </div>
      )}
      {children}
    </div>
  );
}
