/**
 * Toast — lightweight, self-contained notification system.
 * 
 * Uses `motion` (Framer Motion v12) for enter/exit animation and lucide-react
 * for status icons. No external toast library needed.
 * 
 * Usage:
 *   1. Wrap your app (or root route) with <ToastProvider />
 *   2. Call useToast().showToast({ type: 'success', message: '...' }) anywhere below
 */
import {
  createContext,
  useCallback,
  useContext,
  useRef,
  useState,
  type ReactNode,
} from 'react';
import { AnimatePresence, motion } from 'motion/react';
import { CheckCircle2, XCircle, X } from 'lucide-react';

// ─── Types ───────────────────────────────────────────────────────────────────

export type ToastType = 'success' | 'error';

export interface Toast {
  id: string;
  type: ToastType;
  message: string;
}

interface ToastContextValue {
  showToast: (toast: Omit<Toast, 'id'>) => void;
}

// ─── Context ─────────────────────────────────────────────────────────────────

const ToastContext = createContext<ToastContextValue | null>(null);

export function useToast(): ToastContextValue {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error('useToast must be used inside <ToastProvider>');
  return ctx;
}

// ─── Provider ────────────────────────────────────────────────────────────────

const DISMISS_AFTER_MS = 5000;

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const counterRef = useRef(0);

  const dismiss = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const showToast = useCallback((toast: Omit<Toast, 'id'>) => {
    const id = `toast-${++counterRef.current}`;
    setToasts((prev) => [...prev, { ...toast, id }]);
    setTimeout(() => dismiss(id), DISMISS_AFTER_MS);
  }, [dismiss]);

  return (
    <ToastContext.Provider value={{ showToast }}>
      {children}
      <ToastStack toasts={toasts} onDismiss={dismiss} />
    </ToastContext.Provider>
  );
}

// ─── Renderer ────────────────────────────────────────────────────────────────

interface ToastStackProps {
  toasts: Toast[];
  onDismiss: (id: string) => void;
}

function ToastStack({ toasts, onDismiss }: ToastStackProps) {
  return (
    <div
      aria-live="polite"
      aria-label="Notifications"
      className="fixed bottom-6 right-6 z-50 flex flex-col gap-3 w-80 max-w-[calc(100vw-3rem)]"
    >
      <AnimatePresence initial={false}>
        {toasts.map((toast) => (
          <ToastItem key={toast.id} toast={toast} onDismiss={onDismiss} />
        ))}
      </AnimatePresence>
    </div>
  );
}

// ─── Individual Toast ─────────────────────────────────────────────────────────

interface ToastItemProps {
  toast: Toast;
  onDismiss: (id: string) => void;
}

const toastConfig: Record<
  ToastType,
  { icon: typeof CheckCircle2; iconClass: string; barClass: string; borderClass: string }
> = {
  success: {
    icon: CheckCircle2,
    iconClass: 'text-accent',
    barClass: 'bg-accent',
    borderClass: 'border-accent/30',
  },
  error: {
    icon: XCircle,
    iconClass: 'text-danger',
    barClass: 'bg-danger',
    borderClass: 'border-danger/30',
  },
};

function ToastItem({ toast, onDismiss }: ToastItemProps) {
  const config = toastConfig[toast.type];
  const Icon = config.icon;

  return (
    <motion.div
      layout
      initial={{ opacity: 0, y: 24, scale: 0.95 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      exit={{ opacity: 0, y: 8, scale: 0.95 }}
      transition={{ type: 'spring', stiffness: 380, damping: 30 }}
      role="alert"
      className={`relative overflow-hidden flex items-start gap-3 rounded-[10px] border bg-bg-secondary p-4 shadow-[0_18px_40px_-12px_rgba(36,42,33,0.4)] ${config.borderClass}`}
    >
      {/* Accent bar */}
      <div className={`absolute left-0 inset-y-0 w-[3px] ${config.barClass}`} />

      <Icon className={`w-5 h-5 flex-shrink-0 mt-0.5 ${config.iconClass}`} />

      <p className="flex-1 text-sm text-text-primary leading-snug pr-1">{toast.message}</p>

      <button
        onClick={() => onDismiss(toast.id)}
        aria-label="Dismiss notification"
        className="text-text-muted hover:text-text-primary transition-colors mt-0.5 flex-shrink-0"
      >
        <X className="w-4 h-4" />
      </button>

      {/* Progress bar — shrinks over DISMISS_AFTER_MS */}
      <motion.div
        className={`absolute bottom-0 left-0 h-0.5 ${config.barClass} opacity-40`}
        initial={{ width: '100%' }}
        animate={{ width: '0%' }}
        transition={{ duration: DISMISS_AFTER_MS / 1000, ease: 'linear' }}
      />
    </motion.div>
  );
}
