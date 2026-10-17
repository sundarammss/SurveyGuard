import { Clock, Eye, AlertTriangle, XCircle } from 'lucide-react';
import { Badge } from './Badge';

const statusConfig = {
  pending: { icon: Clock, label: 'Pending', variant: 'warning' as const },
  reviewed: { icon: Eye, label: 'Reviewed', variant: 'info' as const },
  confirmed_fraud: { icon: AlertTriangle, label: 'Confirmed Fraud', variant: 'danger' as const },
  dismissed: { icon: XCircle, label: 'Dismissed', variant: 'neutral' as const },
};

interface StatusBadgeProps {
  status: keyof typeof statusConfig;
  className?: string;
}

export function StatusBadge({ status, className }: StatusBadgeProps) {
  const config = statusConfig[status];
  if (!config) return null;
  const Icon = config.icon;
  return (
    <Badge variant={config.variant} className={className}>
      <Icon className="h-3 w-3" />
      {config.label}
    </Badge>
  );
}
