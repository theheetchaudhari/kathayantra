import { useState } from 'react';
import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom';
import { Library, LogOut, Play } from 'lucide-react';
import { useAuth } from '../../contexts/AuthContext.jsx';
import { BrandMark } from '../ui/BrandMark.jsx';
import { Button } from '../ui/Button.jsx';

export function AppShell() {
  const { user, signOut } = useAuth();
  const navigate = useNavigate();
  const [signingOut, setSigningOut] = useState(false);
  const [signOutError, setSignOutError] = useState(null);

  const handleSignOut = async () => {
    setSigningOut(true);
    setSignOutError(null);
    try {
      await signOut();
      navigate('/login', { replace: true });
    } catch (err) {
      setSignOutError(err?.message || 'Could not sign out cleanly. Please try again.');
    } finally {
      setSigningOut(false);
    }
  };

  return (
    <div className="min-h-screen flex flex-col bg-canvas text-ink">
      <header className="sticky top-0 z-30 h-16 border-b border-border bg-canvas/92 backdrop-blur-md">
        <div className="mx-auto flex h-full max-w-[1440px] items-center justify-between gap-4 px-4 sm:px-6">
          <div className="flex items-center gap-4 sm:gap-6 min-w-0">
            <div className="flex items-center gap-2.5 shrink-0">
              <Link to="/recordings" className="shrink-0" aria-label="Kathayantra recordings">
                <BrandMark size={34} />
              </Link>
              <span className="hidden sm:inline-flex items-center rounded-full border border-sand-border bg-sand-soft px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-[0.08em] text-mauve-bark">
                Prototype Demo
              </span>
            </div>
            <nav aria-label="Primary navigation" className="hidden sm:flex items-center gap-1">
              <NavLink
                to="/recordings"
                className={({ isActive }) =>
                  `inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-sm font-semibold transition-colors ${
                    isActive
                      ? 'bg-mauve-bark text-canvas'
                      : 'text-ink-secondary hover:bg-surface-muted hover:text-ink'
                  }`
                }
              >
                <Library className="h-3.5 w-3.5" aria-hidden="true" />
                Recordings
              </NavLink>
              <Link
                to="/demo"
                className="inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-sm font-medium text-ink-secondary hover:bg-surface-muted hover:text-ink transition-colors"
              >
                <Play className="h-3 w-3" aria-hidden="true" />
                Public demo
              </Link>
            </nav>
          </div>

          <div className="flex items-center gap-3 min-w-0">
            {user?.email && (
              <span
                className="hidden md:inline-block max-w-[220px] truncate text-xs font-medium text-ink-secondary"
                title={user.email}
              >
                {user.email}
              </span>
            )}
            <Button
              variant="secondary"
              size="sm"
              onClick={handleSignOut}
              disabled={signingOut}
            >
              <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{signingOut ? 'Signing out...' : 'Sign out'}</span>
            </Button>
          </div>
        </div>
      </header>

      {signOutError && (
        <div
          role="alert"
          className="border-b border-danger-border bg-danger-soft px-4 py-2 text-center text-xs font-medium text-danger"
        >
          {signOutError}
        </div>
      )}

      <main className="flex-1 flex flex-col">
        <Outlet />
      </main>
    </div>
  );
}
