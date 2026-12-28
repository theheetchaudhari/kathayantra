const VARIANT_CLASSES = {
  primary:
    'bg-brand text-brand-ink hover:bg-brand-hover border border-brand-strong/10 shadow-xs disabled:opacity-50',
  dark:
    'bg-mauve-bark text-canvas hover:bg-mauve-bark-deep border border-transparent shadow-xs disabled:opacity-50',
  secondary:
    'bg-surface text-ink hover:bg-surface-muted border border-border-strong shadow-xs disabled:opacity-50',
  soft:
    'bg-sand-soft text-ink hover:bg-apricot-cream/65 border border-sand-border disabled:opacity-50',
  ghost:
    'bg-transparent text-ink-secondary hover:bg-surface-muted hover:text-ink border border-transparent disabled:opacity-50',
  danger:
    'bg-danger text-white hover:bg-[#8e2222] border border-transparent shadow-xs disabled:opacity-50',
  dangerOutline:
    'bg-surface text-danger hover:bg-danger-soft border border-danger-border disabled:opacity-50',
};

const SIZE_CLASSES = {
  sm: 'h-8 px-3 text-xs rounded-full gap-1.5',
  md: 'h-9 px-4 text-sm rounded-full gap-2',
  lg: 'h-11 px-5 text-sm rounded-full gap-2',
  icon: 'h-8 w-8 rounded-full justify-center',
};

export function Button({
  variant = 'primary',
  size = 'md',
  type = 'button',
  className = '',
  disabled = false,
  children,
  ...props
}) {
  return (
    <button
      type={type}
      disabled={disabled}
      className={`inline-flex items-center justify-center font-semibold tracking-[-0.01em] transition-colors cursor-pointer disabled:cursor-not-allowed whitespace-nowrap ${VARIANT_CLASSES[variant] || VARIANT_CLASSES.primary} ${SIZE_CLASSES[size] || SIZE_CLASSES.md} ${className}`}
      {...props}
    >
      {children}
    </button>
  );
}
