import { twMerge } from 'tailwind-merge';
import { Loader2 } from 'lucide-react';

interface LoadingSpinnerProps {
  className?: string;
  size?: 'sm' | 'md' | 'lg';
}

const sizeMap = {
  sm: 'h-4 w-4',
  md: 'h-6 w-6',
  lg: 'h-10 w-10',
};

export function LoadingSpinner({ className, size = 'md' }: LoadingSpinnerProps) {
  return (
    <div className={twMerge('flex items-center justify-center py-8', className)}>
      <Loader2 className={twMerge('animate-spin text-accent', sizeMap[size])} />
    </div>
  );
}
