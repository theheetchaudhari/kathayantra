import { Link } from 'react-router-dom';
import { ArrowLeft, Play } from 'lucide-react';
import { PublicHeader } from '../components/layout/PublicHeader.jsx';
import { PublicFooter } from '../components/layout/PublicFooter.jsx';

export function NotFoundPage() {
  return (
    <div className="min-h-screen flex flex-col bg-canvas text-ink">
      <PublicHeader />
      <main className="flex-1 flex flex-col items-center justify-center px-5 py-24 text-center">
        <p className="text-xs font-semibold uppercase tracking-[0.16em] text-brand-text tabular-nums">
          404
        </p>
        <h1 className="mt-3 font-display text-4xl sm:text-5xl text-ink">
          Page not found
        </h1>
        <p className="mt-2.5 text-sm text-ink-secondary max-w-sm">
          The page you requested does not exist or may have moved.
        </p>
        <div className="mt-7 flex flex-wrap items-center justify-center gap-3">
          <Link
            to="/"
            className="inline-flex h-10 items-center gap-2 rounded-full bg-burnt-peach px-5 text-sm font-semibold text-brand-ink hover:bg-brand-hover transition-colors"
          >
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            Back to home
          </Link>
          <Link
            to="/demo"
            className="inline-flex h-10 items-center gap-2 rounded-full border border-border-strong bg-surface px-5 text-sm font-semibold text-ink hover:bg-surface-muted transition-colors"
          >
            <Play className="h-3.5 w-3.5 fill-current" aria-hidden="true" />
            Explore demo
          </Link>
        </div>
      </main>
      <PublicFooter />
    </div>
  );
}
