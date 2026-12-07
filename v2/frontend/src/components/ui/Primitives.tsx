import React, { useEffect, useId, useRef, useState } from 'react';
import { AlertTriangle, RotateCcw } from 'lucide-react';

type ButtonVariant = 'primary' | 'tonal' | 'outlined' | 'ghost' | 'danger';
type ButtonSize = 'sm' | 'md' | 'lg';

interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
}

const VARIANT_CLS: Record<ButtonVariant, string> = {
  primary:
    'bg-[var(--sec-accent)] text-[var(--sec-on-accent)] hover:bg-[var(--sec-accent-hover)] font-semibold shadow-sm',
  tonal:
    'bg-[var(--sec-soft)] text-[var(--sec-text-accent)] border border-[var(--sec-border)] hover:brightness-110 font-medium',
  outlined:
    'bg-[var(--surface-2)]/70 border border-[var(--line-hi)] text-[var(--text)] hover:bg-[var(--surface-3)]',
  ghost:
    'bg-transparent text-[var(--text-dim)] hover:bg-[var(--surface-2)] hover:text-[var(--text)]',
  danger:
    'bg-[var(--danger-soft)] text-[var(--danger)] border border-[var(--danger)]/35 hover:brightness-110 font-medium',
};

const SIZE_CLS: Record<ButtonSize, string> = {
  sm: 'h-8 px-3 text-xs rounded-md gap-1.5',
  md: 'h-9 px-3.5 text-sm rounded-md gap-2',
  lg: 'h-10 px-5 text-sm rounded-lg gap-2',
};

export const Button: React.FC<ButtonProps> = ({
  variant = 'outlined',
  size = 'md',
  className = '',
  children,
  ...rest
}) => (
  <button
    type="button"
    className={`inline-flex items-center justify-center whitespace-nowrap transition-all cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed ${VARIANT_CLS[variant]} ${SIZE_CLS[size]} ${className}`}
    {...rest}
  >
    {children}
  </button>
);

export const Card: React.FC<{
  children: React.ReactNode;
  className?: string;
}> = ({ children, className = '' }) => (
  <section
    className={`rounded-xl bg-[var(--surface-1)] border border-[var(--line)] shadow-[var(--shadow-card)] p-4 sm:p-5 ${className}`}
  >
    {children}
  </section>
);

type BadgeTone = 'neutral' | 'primary' | 'success' | 'warning' | 'danger';

const BADGE_CLS: Record<BadgeTone, string> = {
  neutral: 'bg-[var(--surface-2)] text-[var(--text-dim)] border border-[var(--line)]',
  primary: 'bg-[var(--sec-soft)] text-[var(--sec-text-accent)] border border-[var(--sec-border)]',
  success: 'bg-[var(--ok-soft)] text-[var(--ok)] border border-[var(--ok)]/30',
  warning: 'bg-[var(--warn-soft)] text-[var(--warn)] border border-[var(--warn)]/30',
  danger: 'bg-[var(--danger-soft)] text-[var(--danger)] border border-[var(--danger)]/30',
};

export const Badge: React.FC<{
  tone?: BadgeTone;
  children: React.ReactNode;
  className?: string;
}> = ({ tone = 'neutral', children, className = '' }) => (
  <span
    className={`inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-xs font-medium ${BADGE_CLS[tone]} ${className}`}
  >
    {children}
  </span>
);

export interface PillTabOption<T extends string> {
  id: T;
  label: string;
  icon?: React.ReactNode;
  count?: number;
}

export function PillTabs<T extends string>({
  options,
  value,
  onChange,
  className = '',
}: {
  options: PillTabOption<T>[];
  value: T;
  onChange: (next: T) => void;
  className?: string;
}) {
  return (
    <div
      role="tablist"
      className={`inline-flex items-center gap-1 rounded-xl bg-[var(--surface-1)] border border-[var(--line)] shadow-[var(--shadow-tile)] p-1 overflow-x-auto ${className}`}
    >
      {options.map((opt) => {
        const active = opt.id === value;
        return (
          <button
            key={opt.id}
            type="button"
            role="tab"
            aria-selected={active}
            onClick={() => onChange(opt.id)}
            className={`relative inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-all cursor-pointer shrink-0 border-b-2 ${
              active
                ? 'bg-[var(--surface-2)] text-[var(--sec-text-accent)] border-[var(--sec-accent)] shadow-sm'
                : 'border-transparent text-[var(--text-dim)] hover:text-[var(--text)] hover:bg-[var(--surface-2)]/70'
            }`}
          >
            {opt.icon}
            <span>{opt.label}</span>
            {typeof opt.count === 'number' && (
              <span
                className={`ml-0.5 rounded px-1.5 py-0.2 text-[11px] font-time tabular ${
                  active
                    ? 'bg-[var(--sec-accent)]/20 text-[var(--sec-text-accent)]'
                    : 'bg-[var(--surface-2)] text-[var(--text-dim)]'
                }`}
              >
                {opt.count}
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
}

export const Input: React.FC<React.InputHTMLAttributes<HTMLInputElement>> = ({
  className = '',
  ...props
}) => (
  <input
    className={`w-full rounded-lg bg-[var(--surface-2)] border border-[var(--line-hi)] px-3.5 py-2 text-sm text-[var(--text)] placeholder-[var(--text-faint)] focus:border-[var(--sec-text-accent)] focus:ring-1 focus:ring-[var(--sec-border)] focus:outline-none transition-colors ${className}`}
    {...props}
  />
);

export const Select: React.FC<React.SelectHTMLAttributes<HTMLSelectElement>> = ({
  className = '',
  children,
  ...props
}) => (
  <select
    className={`w-full rounded-lg bg-[var(--surface-2)] border border-[var(--line-hi)] px-3.5 py-2 text-sm text-[var(--text)] focus:border-[var(--sec-text-accent)] focus:ring-1 focus:ring-[var(--sec-border)] focus:outline-none transition-colors ${className}`}
    {...props}
  >
    {children}
  </select>
);

export const Textarea: React.FC<React.TextareaHTMLAttributes<HTMLTextAreaElement>> = ({
  className = '',
  ...props
}) => (
  <textarea
    className={`w-full rounded-lg bg-[var(--surface-2)] border border-[var(--line-hi)] px-3.5 py-2 text-sm text-[var(--text)] placeholder-[var(--text-faint)] focus:border-[var(--sec-text-accent)] focus:ring-1 focus:ring-[var(--sec-border)] focus:outline-none transition-colors ${className}`}
    {...props}
  />
);

export const EmptyState: React.FC<{
  icon?: React.ReactNode;
  title: string;
  description?: string;
  action?: React.ReactNode;
}> = ({ icon, title, description, action }) => (
  <div className="flex flex-col items-center justify-center text-center py-10 px-4">
    {icon && (
      <div className="mb-3 rounded-xl bg-[var(--surface-2)] border border-[var(--line)] p-3 text-[var(--sec-text-accent)]">
        {icon}
      </div>
    )}
    <div className="text-sm font-medium text-[var(--text)]">{title}</div>
    {description && (
      <p className="mt-1 max-w-sm text-xs text-[var(--text-dim)]">{description}</p>
    )}
    {action && <div className="mt-4">{action}</div>}
  </div>
);

/* --------------------------------------------------------------------------
   Skeleton Loaders
   -------------------------------------------------------------------------- */

export const Skeleton: React.FC<{
  className?: string;
}> = ({ className = 'h-4 w-full' }) => (
  <div
    aria-hidden="true"
    className={`rounded-lg bg-[var(--surface-2)] border border-[var(--line)] animate-pulse ${className}`}
  />
);

export const SkeletonText: React.FC<{
  lines?: number;
  className?: string;
}> = ({ lines = 3, className = '' }) => (
  <div aria-hidden="true" className={`space-y-2 ${className}`}>
    {Array.from({ length: Math.max(1, lines) }).map((_, i) => (
      <Skeleton
        key={i}
        className={`h-3.5 ${
          i === lines - 1 && lines > 1 ? 'w-3/5' : i % 2 === 1 ? 'w-5/6' : 'w-full'
        }`}
      />
    ))}
  </div>
);

export const WorkspaceSkeleton: React.FC<{
  label?: string;
  rows?: number;
  compact?: boolean;
  className?: string;
}> = ({
  label = 'Loading content…',
  rows = 4,
  compact = false,
  className = '',
}) => (
  <div
    role="status"
    aria-busy="true"
    aria-live="polite"
    className={`space-y-3 ${compact ? 'py-2' : 'py-3'} ${className}`}
  >
    <span className="sr-only">{label}</span>
    {!compact && (
      <div className="flex items-center justify-between gap-3">
        <Skeleton className="h-5 w-40" />
        <Skeleton className="h-5 w-20 rounded-full" />
      </div>
    )}
    <div className="space-y-2">
      {Array.from({ length: Math.max(1, rows) }).map((_, idx) => (
        <div
          key={idx}
          className="flex items-center justify-between gap-3 rounded-xl bg-[var(--surface-2)]/75 border border-[var(--line)] px-3.5 py-2.5"
        >
          <div className="flex items-center gap-2.5 flex-1 min-w-0">
            <Skeleton className="h-4 w-4 rounded-md shrink-0" />
            <Skeleton className={`h-3.5 ${idx % 2 === 0 ? 'w-2/3' : 'w-1/2'}`} />
          </div>
          <Skeleton className="h-3.5 w-14 shrink-0" />
        </div>
      ))}
    </div>
  </div>
);

/* --------------------------------------------------------------------------
   Kbd Shortcut Pill
   -------------------------------------------------------------------------- */

export const Kbd: React.FC<{
  children: React.ReactNode;
  className?: string;
}> = ({ children, className = '' }) => (
  <kbd
    className={`inline-flex items-center justify-center rounded-md bg-[var(--surface-2)] border border-[var(--line-hi)] border-b-2 px-1.5 py-0.5 font-mono text-[10px] font-medium leading-none text-[var(--text-muted)] shadow-[var(--shadow-tile)] whitespace-nowrap ${className}`}
  >
    {children}
  </kbd>
);

/* --------------------------------------------------------------------------
   Accessible Tooltip (WCAG 1.4.13: hoverable, focusable, Escape-dismissible)
   -------------------------------------------------------------------------- */

type TooltipSide = 'top' | 'bottom' | 'left' | 'right';

const TOOLTIP_POS_CLS: Record<TooltipSide, string> = {
  top: 'bottom-full left-1/2 -translate-x-1/2 mb-2',
  bottom: 'top-full left-1/2 -translate-x-1/2 mt-2',
  left: 'right-full top-1/2 -translate-y-1/2 mr-2',
  right: 'left-full top-1/2 -translate-y-1/2 ml-2',
};

export const Tooltip: React.FC<{
  content: React.ReactNode;
  shortcut?: string;
  side?: TooltipSide;
  delayMs?: number;
  children: React.ReactNode;
  className?: string;
}> = ({
  content,
  shortcut,
  side = 'bottom',
  delayMs = 180,
  children,
  className = '',
}) => {
  const tipId = useId();
  const [open, setOpen] = useState(false);
  const timerRef = useRef<number | null>(null);

  const clearTimer = () => {
    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current);
      timerRef.current = null;
    }
  };

  const showWithDelay = () => {
    clearTimer();
    timerRef.current = window.setTimeout(() => setOpen(true), delayMs);
  };

  const hideNow = () => {
    clearTimer();
    setOpen(false);
  };

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        hideNow();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open]);

  useEffect(() => () => clearTimer(), []);

  if (!content) return <>{children}</>;

  return (
    <span
      className={`relative inline-flex items-center ${className}`}
      onMouseEnter={showWithDelay}
      onMouseLeave={hideNow}
      onFocus={() => {
        clearTimer();
        setOpen(true);
      }}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node | null)) {
          hideNow();
        }
      }}
      aria-describedby={open ? tipId : undefined}
    >
      {children}
      {open && (
        <span
          id={tipId}
          role="tooltip"
          className={`pointer-events-auto absolute z-[1100] w-max max-w-xs inline-flex items-center gap-2 rounded-lg bg-[var(--surface-3)] border border-[var(--line-hi)] px-2.5 py-1.5 text-xs font-medium text-[var(--text)] shadow-[var(--shadow-md)] whitespace-nowrap ${TOOLTIP_POS_CLS[side]}`}
        >
          <span>{content}</span>
          {shortcut && <Kbd>{shortcut}</Kbd>}
        </span>
      )}
    </span>
  );
};

/* --------------------------------------------------------------------------
   StatusDot Signal Indicator
   -------------------------------------------------------------------------- */

export type StatusDotState =
  | 'online'
  | 'ok'
  | 'active'
  | 'warn'
  | 'warning'
  | 'error'
  | 'danger'
  | 'idle'
  | 'offline';

const DOT_CLS: Record<StatusDotState, string> = {
  online: 'bg-[var(--ok)] shadow-[0_0_8px_rgba(63,185,80,0.6)]',
  ok: 'bg-[var(--ok)] shadow-[0_0_8px_rgba(63,185,80,0.6)]',
  active: 'bg-[var(--sec-accent)] shadow-[0_0_8px_var(--sec-border)]',
  warn: 'bg-[var(--warn)] shadow-[0_0_8px_rgba(210,153,34,0.55)]',
  warning: 'bg-[var(--warn)] shadow-[0_0_8px_rgba(210,153,34,0.55)]',
  error: 'bg-[var(--danger)] shadow-[0_0_8px_rgba(248,81,73,0.6)]',
  danger: 'bg-[var(--danger)] shadow-[0_0_8px_rgba(248,81,73,0.6)]',
  idle: 'bg-[var(--text-dim)]',
  offline: 'bg-[var(--text-faint)]',
};

export const StatusDot: React.FC<{
  status?: StatusDotState;
  pulse?: boolean;
  size?: 'sm' | 'md';
  label?: string;
  className?: string;
}> = ({ status = 'idle', pulse = false, size = 'sm', label, className = '' }) => {
  const dimCls = size === 'md' ? 'h-2.5 w-2.5' : 'h-2 w-2';
  return (
    <span
      className={`inline-flex items-center gap-1.5 ${className}`}
      role={label ? 'status' : undefined}
    >
      <span
        aria-hidden="true"
        className={`inline-block shrink-0 rounded-full ${dimCls} ${DOT_CLS[status]} ${
          pulse ? 'animate-pulse' : ''
        }`}
      />
      {label && <span className="text-xs text-[var(--text-muted)]">{label}</span>}
    </span>
  );
};

/* --------------------------------------------------------------------------
   ErrorBoundary Fault Containment
   -------------------------------------------------------------------------- */

interface ErrorBoundaryProps {
  children: React.ReactNode;
  title?: string;
  onReset?: () => void;
}

interface ErrorBoundaryState {
  hasError: boolean;
  message: string;
}

export class ErrorBoundary extends React.Component<ErrorBoundaryProps, ErrorBoundaryState> {
  constructor(props: ErrorBoundaryProps) {
    super(props);
    this.state = { hasError: false, message: '' };
  }

  static getDerivedStateFromError(error: unknown): ErrorBoundaryState {
    const message =
      error instanceof Error
        ? error.message
        : typeof error === 'string'
          ? error
          : 'An unexpected rendering error occurred.';
    return { hasError: true, message };
  }

  handleRetry = () => {
    this.setState({ hasError: false, message: '' });
    this.props.onReset?.();
  };

  render() {
    if (!this.state.hasError) {
      return this.props.children;
    }

    return (
      <div className="mx-auto max-w-2xl px-4 py-10">
        <Card className="space-y-4 border-[var(--danger)]/35">
          <div className="flex items-start gap-3">
            <div className="rounded-xl bg-[var(--danger-soft)] border border-[var(--danger)]/35 p-2.5 text-[var(--danger)] shrink-0">
              <AlertTriangle className="h-5 w-5" />
            </div>
            <div className="min-w-0 space-y-1">
              <h2 className="text-base font-semibold text-[var(--text)]">
                {this.props.title ? `${this.props.title} encountered an error` : 'Something went wrong'}
              </h2>
              <p className="text-xs font-mono text-[var(--text-dim)] break-words">
                {this.state.message}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 pt-1">
            <Button variant="primary" size="sm" onClick={this.handleRetry}>
              <RotateCcw className="h-3.5 w-3.5" />
              Try Again
            </Button>
            <Button
              variant="outlined"
              size="sm"
              onClick={() => window.location.reload()}
            >
              Reload App
            </Button>
          </div>
        </Card>
      </div>
    );
  }
}
