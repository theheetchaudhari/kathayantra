import { Loader2 } from 'lucide-react';

export function Spinner({ size = 'md', className = '', label = 'Loading...' }) {
  const sizeClass =
    size === 'sm' ? 'h-4 w-4' : size === 'lg' ? 'h-7 w-7' : 'h-5 w-5';
  return (
    <span role="status" className="inline-flex items-center gap-2">
      <Loader2 className={`${sizeClass} animate-spin text-mauve-bark ${className}`} aria-hidden="true" />
      <span className="sr-only">{label}</span>
    </span>
  );
}

export function FullPageLoader({ message = 'Loading workspace...' }) {
  return (
    <div className="min-h-screen flex flex-col items-center justify-center bg-canvas px-4">
      <Spinner size="lg" label={message} />
      <p className="mt-3 text-sm text-ink-secondary">{message}</p>
    </div>
  );
}
