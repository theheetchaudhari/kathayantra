import { useState } from 'react';
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom';
import { AlertCircle, ArrowLeft, ArrowRight, ShieldCheck } from 'lucide-react';
import { useAuth } from '../contexts/AuthContext.jsx';
import { BrandMark } from '../components/ui/BrandMark.jsx';
import { Button } from '../components/ui/Button.jsx';
import { FullPageLoader } from '../components/ui/Spinner.jsx';

function resolveRedirectTarget(pathname) {
  if (!pathname || pathname === '/login' || pathname === '/signup') {
    return '/recordings';
  }
  return pathname;
}

export function LoginPage() {
  const { signIn, isAuthenticated, loading, authError, clearAuthError } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const redirectTo = resolveRedirectTarget(location.state?.from?.pathname);

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);

  if (loading) {
    return <FullPageLoader message="Checking session..." />;
  }
  if (isAuthenticated) {
    return <Navigate to={redirectTo} replace />;
  }

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (submitting) return;
    if (!email.trim() || !password) {
      setError('Please enter both your assigned demo email and password.');
      return;
    }

    setSubmitting(true);
    setError(null);
    clearAuthError();
    try {
      await signIn({ email, password });
      navigate(redirectTo, { replace: true });
    } catch (err) {
      setError(err?.message || 'Unable to sign in.');
    } finally {
      setSubmitting(false);
    }
  };

  const visibleError = error || authError;

  return (
    <div className="relative min-h-screen flex flex-col justify-center bg-canvas px-4 py-12 overflow-hidden">
      <div
        className="pointer-events-none absolute inset-0 paper-grid opacity-55"
        aria-hidden="true"
      />
      <div
        className="pointer-events-none absolute -top-24 left-1/2 -translate-x-1/2 h-[340px] w-[620px] rounded-full bg-cream/55 blur-3xl"
        aria-hidden="true"
      />

      <div className="relative mx-auto w-full max-w-md">
        <div className="mb-6 flex items-center justify-between text-xs font-semibold">
          <Link
            to="/"
            className="inline-flex items-center gap-1.5 text-ink-secondary hover:text-ink transition-colors"
          >
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
            Back to home
          </Link>
          <Link
            to="/demo"
            className="text-brand-text hover:text-ink transition-colors"
          >
            Try public demo →
          </Link>
        </div>

        <div className="flex flex-col items-center text-center mb-7">
          <Link to="/" aria-label="Kathayantra home">
            <BrandMark size={44} />
          </Link>
          <div className="mt-4 inline-flex items-center gap-1.5 rounded-full border border-sand-border bg-sand-soft px-3 py-0.5 text-[11px] font-semibold text-mauve-bark">
            <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
            Prototype · Controlled Demo
          </div>
          <h1 className="mt-3 font-display text-4xl leading-none tracking-[-0.02em] text-ink">
            Demo access
          </h1>
          <p className="mt-2 text-sm text-ink-secondary">
            Every recording has more to say. Find it.
          </p>
        </div>

        <div className="rounded-[22px] border border-mauve-bark/15 bg-surface p-6 sm:p-7 shadow-elevated">
          <form onSubmit={handleSubmit} className="space-y-4" noValidate>
            {visibleError && (
              <div
                role="alert"
                className="flex items-start gap-2 rounded-xl border border-danger-border bg-danger-soft px-3.5 py-2.5 text-xs text-danger"
              >
                <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
                <span>{visibleError}</span>
              </div>
            )}

            <div>
              <label
                htmlFor="login-email"
                className="block text-xs font-semibold text-ink-secondary mb-1.5"
              >
                Demo account email
              </label>
              <input
                id="login-email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="demo@example.com"
                className="w-full h-11 rounded-xl border border-border-strong bg-canvas px-3.5 text-sm text-ink placeholder:text-ink-muted focus:border-mauve-bark focus:bg-surface focus:outline-none focus:ring-2 focus:ring-mauve-bark/15"
              />
            </div>

            <div>
              <label
                htmlFor="login-password"
                className="block text-xs font-semibold text-ink-secondary mb-1.5"
              >
                Password
              </label>
              <input
                id="login-password"
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter your access password"
                className="w-full h-11 rounded-xl border border-border-strong bg-canvas px-3.5 text-sm text-ink placeholder:text-ink-muted focus:border-mauve-bark focus:bg-surface focus:outline-none focus:ring-2 focus:ring-mauve-bark/15"
              />
            </div>

            <Button type="submit" size="lg" className="w-full" disabled={submitting}>
              {submitting ? 'Signing in...' : 'Enter workspace'}
              {!submitting && <ArrowRight className="h-4 w-4" aria-hidden="true" />}
            </Button>
          </form>

          <div className="mt-5 rounded-xl border border-border bg-surface-muted/75 px-3.5 py-3 text-xs text-ink-secondary space-y-1.5 leading-relaxed">
            <p>
              Access uses operator-provisioned Supabase Auth accounts for controlled
              demonstrations. Self-service signup and password reset are deferred.
            </p>
            <p className="text-ink-muted">
              Do not upload private or sensitive recordings to a shared demonstration
              account.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
