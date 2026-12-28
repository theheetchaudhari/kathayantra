import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const mockUseAuth = vi.fn();

vi.mock('../contexts/AuthContext.jsx', () => ({
  useAuth: () => mockUseAuth(),
}));

import { ProtectedRoute } from '../components/auth/ProtectedRoute.jsx';
import { LoginPage } from '../pages/LoginPage.jsx';

describe('Controlled demo access flow', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockUseAuth.mockReturnValue({
      signIn: vi.fn(() => Promise.resolve({ session: { access_token: 'tok' } })),
      isAuthenticated: false,
      loading: false,
      authError: null,
      clearAuthError: vi.fn(),
    });
  });

  it('renders demo access notice without self-service signup or password reset UI', () => {
    render(
      <MemoryRouter initialEntries={['/login']}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
        </Routes>
      </MemoryRouter>
    );

    expect(screen.getByRole('heading', { name: 'Demo access' })).toBeInTheDocument();
    expect(screen.getByText(/Prototype · Controlled Demo/i)).toBeInTheDocument();
    expect(
      screen.getByText(/operator-provisioned Supabase Auth accounts/i)
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Do not upload private or sensitive recordings/i)
    ).toBeInTheDocument();
    expect(screen.queryByText(/Create an account/i)).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /sign up/i })).not.toBeInTheDocument();
    expect(screen.queryByText(/forgot password/i)).not.toBeInTheDocument();
  });

  it('validates required credentials and calls signIn with Supabase Auth handler', async () => {
    const user = userEvent.setup();
    const signIn = vi.fn(() => Promise.resolve({ session: { access_token: 'tok' } }));
    const clearAuthError = vi.fn();
    mockUseAuth.mockReturnValue({
      signIn,
      isAuthenticated: false,
      loading: false,
      authError: null,
      clearAuthError,
    });

    render(
      <MemoryRouter initialEntries={['/login']}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/recordings" element={<div>Recordings Library</div>} />
        </Routes>
      </MemoryRouter>
    );

    await user.click(screen.getByRole('button', { name: /Enter workspace/i }));
    expect(screen.getByRole('alert')).toHaveTextContent(
      /assigned demo email and password/i
    );
    expect(signIn).not.toHaveBeenCalled();

    await user.type(screen.getByLabelText(/Demo account email/i), 'demo@example.com');
    await user.type(screen.getByLabelText(/Password/i), 'secret-pass');
    await user.click(screen.getByRole('button', { name: /Enter workspace/i }));

    expect(clearAuthError).toHaveBeenCalledTimes(1);
    expect(signIn).toHaveBeenCalledWith({
      email: 'demo@example.com',
      password: 'secret-pass',
    });
    expect(await screen.findByText('Recordings Library')).toBeInTheDocument();
  });

  it('redirects unauthenticated /signup attempts to demo access and lands on /recordings after sign-in', async () => {
    const user = userEvent.setup();
    const signIn = vi.fn(() => Promise.resolve({ session: { access_token: 'tok' } }));
    mockUseAuth.mockReturnValue({
      signIn,
      isAuthenticated: false,
      loading: false,
      authError: null,
      clearAuthError: vi.fn(),
    });

    render(
      <MemoryRouter initialEntries={['/signup']}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route
            path="*"
            element={
              <ProtectedRoute>
                <div>Protected Content</div>
              </ProtectedRoute>
            }
          />
          <Route path="/recordings" element={<div>Recordings Library</div>} />
        </Routes>
      </MemoryRouter>
    );

    expect(screen.getByRole('heading', { name: 'Demo access' })).toBeInTheDocument();
    await user.type(screen.getByLabelText(/Demo account email/i), 'demo@example.com');
    await user.type(screen.getByLabelText(/Password/i), 'secret-pass');
    await user.click(screen.getByRole('button', { name: /Enter workspace/i }));

    expect(await screen.findByText('Recordings Library')).toBeInTheDocument();
  });
});
