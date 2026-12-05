import { Suspense, lazy, useEffect, useState } from 'react';
import { api } from './api/client';
import {
  BrowserRouter,
  Navigate,
  Route,
  Routes,
  useMatch,
} from 'react-router-dom';
import { Header } from './components/layout/Header';
import { ChatWidget } from './components/chat/ChatWidget';
import RunToasts from './components/RunToasts';
import { ThemeProvider } from './lib/theme';
import { ShareTopBar } from './pages/Share';

const Home = lazy(() => import('./pages/Home'));
const Client = lazy(() => import('./pages/Client'));
const Settings = lazy(() => import('./pages/Settings'));
const Share = lazy(() => import('./pages/Share'));
const Admin = lazy(() => import('./pages/Admin'));

function AdminFallback() {
  return (
    <main className="flex-1 bg-zinc-950">
      <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6">
        <div className="mb-6 h-8 w-48 animate-pulse rounded-lg bg-zinc-800" />
        <div className="grid gap-4 lg:grid-cols-3">
          <div className="h-64 animate-pulse rounded-2xl bg-zinc-900" />
          <div className="h-64 animate-pulse rounded-2xl bg-zinc-900" />
          <div className="h-64 animate-pulse rounded-2xl bg-zinc-900" />
        </div>
      </div>
    </main>
  );
}

/**
 * Share routes (/share/:token) render a minimal stakeholder shell: brand-only
 * top bar, no admin nav, no settings, no theme toggle, no chat widget.
 */
function Shell() {
  const isShare = !!useMatch('/share/:token');
  return (
    <div className="flex min-h-full flex-col">
      {isShare ? <ShareTopBar /> : <Header />}
      <Suspense fallback={<AdminFallback />}>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="/run/:id/admin" element={<Admin />} />
          <Route path="/run/:id/client" element={<Client />} />
          <Route path="/share/:token" element={<Share />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
      {!isShare && <ChatWidget />}
      {!isShare && <RunToasts />}
    </div>
  );
}

function WorkspaceGate() {
  const isShare = !!useMatch('/share/:token');
  const [authenticated, setAuthenticated] = useState<boolean>();
  const [token, setToken] = useState('');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (isShare) return;
    let active = true;
    api.getSession().then(
      (session) => { if (active) setAuthenticated(session.authenticated); },
      () => { if (active) setError('Could not connect to the backend. Reload to retry.'); },
    );
    return () => { active = false; };
  }, [isShare]);

  if (isShare || authenticated) return <Shell />;
  if (authenticated === undefined) {
    return <main className="p-8" role="status">{error || 'Connecting to the workspace…'}</main>;
  }
  return (
    <main className="mx-auto max-w-sm px-6 py-16">
      <h1 className="text-xl font-semibold">Sign in to MarketMind</h1>
      <form className="mt-6 space-y-4" onSubmit={async (event) => {
        event.preventDefault();
        setSubmitting(true);
        setError('');
        try {
          const session = await api.signIn(token);
          setAuthenticated(session.authenticated);
          setToken('');
        } catch (err) {
          setError(err instanceof Error ? err.message : 'Sign-in failed');
        } finally {
          setSubmitting(false);
        }
      }}>
        <label className="block" htmlFor="workspace-token">Workspace token</label>
        <input id="workspace-token" type="password" required value={token}
          onChange={(event) => setToken(event.target.value)}
          className="w-full rounded border border-zinc-500 bg-transparent p-2" />
        <button type="submit" disabled={submitting}
          className="rounded bg-zinc-800 px-4 py-2 text-white">Sign in</button>
        {error && <p role="alert">{error}</p>}
      </form>
    </main>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <ThemedWorkspace />
    </BrowserRouter>
  );
}

function ThemedWorkspace() {
  const isShare = !!useMatch('/share/:token');
  return <ThemeProvider forceLight={isShare}><WorkspaceGate /></ThemeProvider>;
}
