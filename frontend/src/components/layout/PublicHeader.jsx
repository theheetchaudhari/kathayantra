import { useEffect, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { ArrowRight, Menu, X } from 'lucide-react';
import { BrandMark } from '../ui/BrandMark.jsx';

const NAV_LINKS = [
  { label: 'Product', href: '/#product-preview' },
  { label: 'How it works', href: '/#how-it-works' },
  { label: 'Use cases', href: '/#use-cases' },
  { label: 'Demo', to: '/demo' },
];

export function PublicHeader() {
  const [menuOpen, setMenuOpen] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const location = useLocation();

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 18);
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  useEffect(() => {
    if (!menuOpen) return undefined;
    const onKeyDown = (event) => {
      if (event.key === 'Escape') setMenuOpen(false);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [menuOpen]);

  const handleAnchorClick = (event, href) => {
    setMenuOpen(false);
    if (!href?.startsWith('/#')) return;
    if (location.pathname === '/') {
      const targetId = href.slice(2);
      const el = document.getElementById(targetId);
      if (el) {
        event.preventDefault();
        el.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }
    }
  };

  return (
    <header
      className={`sticky top-0 z-40 transition-colors duration-200 ${
        scrolled
          ? 'bg-canvas/92 backdrop-blur-md border-b border-border shadow-[0_1px_0_rgba(117,79,68,0.06)]'
          : 'bg-canvas/75 backdrop-blur-sm border-b border-transparent'
      }`}
    >
      <div className="mx-auto flex h-[68px] max-w-[1320px] items-center justify-between gap-4 px-5 sm:px-8">
        <Link
          to="/"
          onClick={() => setMenuOpen(false)}
          className="shrink-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-mauve-bark rounded-lg"
          aria-label="Kathayantra home"
        >
          <BrandMark size={38} />
        </Link>

        <nav aria-label="Public navigation" className="hidden lg:flex items-center gap-7">
          {NAV_LINKS.map((item) =>
            item.to ? (
              <Link
                key={item.label}
                to={item.to}
                className="whitespace-nowrap text-sm font-medium text-ink-secondary hover:text-ink transition-colors"
              >
                {item.label}
              </Link>
            ) : (
              <a
                key={item.label}
                href={item.href}
                onClick={(e) => handleAnchorClick(e, item.href)}
                className="whitespace-nowrap text-sm font-medium text-ink-secondary hover:text-ink transition-colors"
              >
                {item.label}
              </a>
            )
          )}
        </nav>

        <div className="hidden lg:flex items-center gap-3 shrink-0">
          <Link
            to="/login"
            className="whitespace-nowrap text-sm font-semibold text-mauve-bark hover:text-ink px-3 py-2 rounded-full transition-colors"
          >
            Sign in
          </Link>
          <Link
            to="/demo"
            className="whitespace-nowrap inline-flex h-10 items-center gap-2 rounded-full bg-burnt-peach px-5 text-sm font-semibold text-brand-ink border border-mauve-bark/10 hover:bg-brand-hover transition-colors shadow-xs"
          >
            Explore demo
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>

        <button
          type="button"
          onClick={() => setMenuOpen((v) => !v)}
          aria-expanded={menuOpen}
          aria-controls="mobile-public-nav"
          aria-label={menuOpen ? 'Close navigation menu' : 'Open navigation menu'}
          className="inline-flex lg:hidden h-10 w-10 items-center justify-center rounded-full border border-border-strong bg-surface text-ink hover:bg-surface-muted transition-colors cursor-pointer"
        >
          {menuOpen ? (
            <X className="h-4.5 w-4.5" aria-hidden="true" />
          ) : (
            <Menu className="h-4.5 w-4.5" aria-hidden="true" />
          )}
        </button>
      </div>

      {menuOpen && (
        <nav
          id="mobile-public-nav"
          aria-label="Mobile navigation"
          className="lg:hidden border-t border-border bg-canvas px-5 py-4 space-y-2 shadow-card"
        >
          {NAV_LINKS.map((item) =>
            item.to ? (
              <Link
                key={item.label}
                to={item.to}
                onClick={() => setMenuOpen(false)}
                className="block rounded-xl px-3.5 py-2.5 text-sm font-medium text-ink hover:bg-surface-muted"
              >
                {item.label}
              </Link>
            ) : (
              <a
                key={item.label}
                href={item.href}
                onClick={(e) => handleAnchorClick(e, item.href)}
                className="block rounded-xl px-3.5 py-2.5 text-sm font-medium text-ink hover:bg-surface-muted"
              >
                {item.label}
              </a>
            )
          )}
          <div className="pt-3 mt-2 border-t border-border flex flex-col gap-2">
            <Link
              to="/demo"
              onClick={() => setMenuOpen(false)}
              className="inline-flex h-11 items-center justify-center gap-2 rounded-full bg-burnt-peach px-5 text-sm font-semibold text-brand-ink hover:bg-brand-hover"
            >
              Explore demo
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
            <Link
              to="/login"
              onClick={() => setMenuOpen(false)}
              className="inline-flex h-10 items-center justify-center rounded-full border border-border-strong bg-surface px-5 text-sm font-semibold text-ink hover:bg-surface-muted"
            >
              Sign in
            </Link>
          </div>
        </nav>
      )}
    </header>
  );
}
