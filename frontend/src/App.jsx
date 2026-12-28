import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AuthProvider } from './contexts/AuthContext.jsx';
import { ProtectedRoute } from './components/auth/ProtectedRoute.jsx';
import { AppShell } from './components/layout/AppShell.jsx';
import { ErrorBoundary } from './components/ui/ErrorBoundary.jsx';
import { HomePage } from './pages/HomePage.jsx';
import { DemoLibraryPage } from './pages/DemoLibraryPage.jsx';
import { DemoWorkspacePage } from './pages/DemoWorkspacePage.jsx';
import { LoginPage } from './pages/LoginPage.jsx';
import { RecordingsPage } from './pages/RecordingsPage.jsx';
import { RecordingWorkspacePage } from './pages/RecordingWorkspacePage.jsx';
import { NotFoundPage } from './pages/NotFoundPage.jsx';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      retry: (failureCount, error) => {
        if (error?.status === 401 || error?.status === 403 || error?.status === 404) {
          return false;
        }
        return failureCount < 1;
      },
      refetchOnWindowFocus: false,
    },
  },
});

export function App() {
  return (
    <ErrorBoundary title="Kathayantra encountered an unexpected error">
      <QueryClientProvider client={queryClient}>
        <AuthProvider>
          <BrowserRouter>
            <Routes>
              {/* Public product & read-only demo experience */}
              <Route path="/" element={<HomePage />} />
              <Route path="/demo" element={<DemoLibraryPage />} />
              <Route path="/demo/recordings/:demoId" element={<DemoWorkspacePage />} />
              <Route path="/login" element={<LoginPage />} />
              <Route path="/signup" element={<Navigate to="/login" replace />} />

              {/* Authenticated application */}
              <Route
                element={
                  <ProtectedRoute>
                    <AppShell />
                  </ProtectedRoute>
                }
              >
                <Route path="/recordings" element={<RecordingsPage />} />
                <Route
                  path="/recordings/:recordingId"
                  element={<RecordingWorkspacePage />}
                />
              </Route>

              <Route path="*" element={<NotFoundPage />} />
            </Routes>
          </BrowserRouter>
        </AuthProvider>
      </QueryClientProvider>
    </ErrorBoundary>
  );
}

export default App;
