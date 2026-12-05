import React from 'react';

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
    'bg-transparent border border-[var(--line-hi)] text-[var(--text)] hover:bg-[var(--surface-2)]',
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
    className={`rounded-lg bg-[var(--surface)] border border-[var(--line)] p-4 sm:p-5 ${className}`}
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
      className={`inline-flex items-center gap-1 rounded-lg bg-[var(--bg)] border border-[var(--line)] p-1 overflow-x-auto ${className}`}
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
            className={`relative inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer shrink-0 border-b-2 ${
              active
                ? 'bg-[var(--sec-soft)] text-[var(--sec-text-accent)] border-[var(--sec-accent)]'
                : 'border-transparent text-[var(--text-dim)] hover:text-[var(--text)] hover:bg-[var(--surface-2)]'
            }`}
          >
            {opt.icon}
            <span>{opt.label}</span>
            {typeof opt.count === 'number' && (
              <span
                className={`ml-0.5 rounded px-1.5 py-0.2 text-[11px] font-mono tabular ${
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
    className={`w-full rounded-lg bg-[var(--bg)] border border-[var(--line-hi)] px-3.5 py-2 text-sm text-[var(--text)] placeholder-[var(--text-faint)] focus:border-[var(--sec-text-accent)] focus:outline-none transition-colors ${className}`}
    {...props}
  />
);

export const Select: React.FC<React.SelectHTMLAttributes<HTMLSelectElement>> = ({
  className = '',
  children,
  ...props
}) => (
  <select
    className={`w-full rounded-lg bg-[var(--bg)] border border-[var(--line-hi)] px-3.5 py-2 text-sm text-[var(--text)] focus:border-[var(--sec-text-accent)] focus:outline-none transition-colors ${className}`}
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
    className={`w-full rounded-lg bg-[var(--bg)] border border-[var(--line-hi)] px-3.5 py-2 text-sm text-[var(--text)] placeholder-[var(--text-faint)] focus:border-[var(--sec-text-accent)] focus:outline-none transition-colors ${className}`}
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
