import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { registerUnauthorizedHandler } from '../lib/apiClient.js';
import { supabase } from '../lib/supabase.js';
import { useWorkspaceStore } from '../stores/workspaceStore.js';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const queryClient = useQueryClient();
  const [session, setSession] = useState(null);
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [authError, setAuthError] = useState(null);

  const clearClientData = useCallback(() => {
    queryClient.clear();
    useWorkspaceStore.getState().resetWorkspace();
  }, [queryClient]);

  useEffect(() => {
    let mounted = true;

    async function initSession() {
      try {
        const { data, error } = await supabase.auth.getSession();
        if (!mounted) return;
        if (error) {
          setSession(null);
          setUser(null);
          setAuthError('Your previous session could not be restored. Please sign in again.');
        } else {
          setSession(data.session ?? null);
          setUser(data.session?.user ?? null);
        }
      } catch {
        if (!mounted) return;
        setSession(null);
        setUser(null);
        setAuthError('Could not verify authentication session.');
      } finally {
        if (mounted) {
          setLoading(false);
        }
      }
    }

    initSession();

    const { data: listener } = supabase.auth.onAuthStateChange((event, nextSession) => {
      if (!mounted) return;
      if (event === 'SIGNED_OUT') {
        setSession(null);
        setUser(null);
        clearClientData();
      } else if (event === 'SIGNED_IN' || event === 'TOKEN_REFRESHED' || event === 'USER_UPDATED') {
        setSession(nextSession ?? null);
        setUser(nextSession?.user ?? null);
        setAuthError(null);
      } else {
        setSession(nextSession ?? null);
        setUser(nextSession?.user ?? null);
      }
      setLoading(false);
    });

    return () => {
      mounted = false;
      listener?.subscription?.unsubscribe();
    };
  }, [clearClientData]);

  useEffect(() => {
    registerUnauthorizedHandler(async () => {
      setAuthError('Your session has expired. Please sign in again.');
      try {
        await supabase.auth.signOut({ scope: 'local' });
      } catch {
        // Ignore local sign-out errors and still clear sensitive cached data.
      }
      setSession(null);
      setUser(null);
      clearClientData();
    });
    return () => registerUnauthorizedHandler(null);
  }, [clearClientData]);

  const signIn = useCallback(async ({ email, password }) => {
    setAuthError(null);
    const { data, error } = await supabase.auth.signInWithPassword({
      email: email.trim(),
      password,
    });
    if (error) {
      throw new Error(error.message || 'Unable to sign in with those credentials.');
    }
    setSession(data.session ?? null);
    setUser(data.user ?? data.session?.user ?? null);
    return data;
  }, []);

  const signOut = useCallback(async () => {
    setAuthError(null);
    const { error } = await supabase.auth.signOut();
    setSession(null);
    setUser(null);
    clearClientData();
    if (error) {
      throw new Error(error.message || 'Failed to sign out cleanly.');
    }
  }, [clearClientData]);

  const clearAuthError = useCallback(() => setAuthError(null), []);

  const value = useMemo(
    () => ({
      session,
      user,
      loading,
      authError,
      isAuthenticated: Boolean(session && user),
      signIn,
      signOut,
      clearAuthError,
    }),
    [session, user, loading, authError, signIn, signOut, clearAuthError]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used within an AuthProvider.');
  }
  return ctx;
}
