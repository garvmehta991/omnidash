import React, { useCallback, useEffect, useState } from 'react';
import { Lock } from 'lucide-react';
import { TopBar } from './components/layout/TopBar';
import { CommandPalette } from './components/modal/CommandPalette';
import { RitualModal } from './components/modal/RitualModal';
import { ShortcutsModal } from './components/modal/ShortcutsModal';
import { ToastProvider } from './components/ui/Toast';
import { ErrorBoundary } from './components/ui/Primitives';
import { ArenaPage } from './features/arena/ArenaPage';
import { DashboardPage } from './features/dashboard/DashboardPage';
import { ProfilePage } from './features/profile/ProfilePage';
import { ReferencePage } from './features/reference/ReferencePage';
import { VaultPage } from './features/vault/VaultPage';
import { apiFetch } from './lib/api';
import { RitualData, RouteId } from './lib/types';

const getInitialRoute = (): RouteId => {
  if (typeof window === 'undefined') return 'dashboard';
  const path = window.location.pathname;
  if (path.startsWith('/profile') || path.startsWith('/analytics')) return 'profile';
  if (path.startsWith('/arena') || path.startsWith('/puzzles') || path.startsWith('/quant')) {
    return 'arena';
  }
  if (path.startsWith('/vault') || path.startsWith('/drive') || path.startsWith('/storage')) {
    return 'vault';
  }
  if (path.startsWith('/reference') || path.startsWith('/help')) return 'reference';
  return 'dashboard';
};

const computeRitualCount = (data: RitualData | null): number => {
  if (!data) return 0;
  if (typeof data.count === 'number') return data.count;
  const c = data.commitments;
  if (!c) return 0;
  const activeIds = (data.habits || []).map((h) => h.id);
  const keys = activeIds.length > 0 ? activeIds : Object.keys(c);
  return keys.filter((k) => Boolean(c[k])).length;
};

const computeRitualTotal = (data: RitualData | null): number => {
  if (!data) return 4;
  if (typeof data.total === 'number') return data.total;
  if (Array.isArray(data.habits) && data.habits.length > 0) return data.habits.length;
  return 4;
};

const AppShell: React.FC = () => {
  const [route, setRoute] = useState<RouteId>(getInitialRoute);
  const [vaultDeepLink, setVaultDeepLink] = useState<string | null>(null);
  const [referenceTabOverride, setReferenceTabOverride] = useState<string | null>(() => {
    if (typeof window === 'undefined') return null;
    return new URLSearchParams(window.location.search).get('tab');
  });
  const [searchOpen, setSearchOpen] = useState(false);
  const [shortcutsOpen, setShortcutsOpen] = useState(false);
  const [ritualOpen, setRitualOpen] = useState(false);
  const [ritualData, setRitualData] = useState<RitualData | null>(null);
  const [togglingItem, setTogglingItem] = useState<string | null>(null);

  const [authChecked, setAuthChecked] = useState(false);
  const [authRequired, setAuthRequired] = useState(false);
  const [authenticated, setAuthenticated] = useState(false);
  const [loginPassword, setLoginPassword] = useState('');
  const [loginError, setLoginError] = useState<string | null>(null);
  const [loggingIn, setLoggingIn] = useState(false);

  const checkAuthStatus = useCallback(async () => {
    try {
      const res = await apiFetch<{ auth_required?: boolean; authenticated?: boolean }>(
        '/api/v2/auth/status'
      );
      setAuthRequired(Boolean(res.auth_required));
      setAuthenticated(Boolean(res.authenticated));
    } catch {
      setAuthenticated(true);
    } finally {
      setAuthChecked(true);
    }
  }, []);

  useEffect(() => {
    checkAuthStatus();
    const onAuthReq = () => {
      setAuthRequired(true);
      setAuthenticated(false);
    };
    window.addEventListener('omnidash:auth-required', onAuthReq);
    return () => window.removeEventListener('omnidash:auth-required', onAuthReq);
  }, [checkAuthStatus]);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!loginPassword) return;
    setLoggingIn(true);
    setLoginError(null);
    try {
      await apiFetch('/api/v2/auth/login', {
        method: 'POST',
        body: JSON.stringify({ password: loginPassword }),
      });
      setLoginPassword('');
      setAuthenticated(true);
    } catch (err) {
      setLoginError(err instanceof Error ? err.message : 'Invalid password');
    } finally {
      setLoggingIn(false);
    }
  };

  const handleLogout = useCallback(async () => {
    try {
      await apiFetch('/api/v2/auth/logout', { method: 'POST' });
    } catch {
      // ignore
    }
    setAuthenticated(false);
  }, []);

  const fetchRitual = useCallback(async () => {
    try {
      const res = await apiFetch<{ data?: RitualData | null }>('/api/v2/ritual');
      setRitualData(res.data || null);
    } catch {
      // ignore transient poll error
    }
  }, []);

  useEffect(() => {
    document.body.dataset.section = route;
  }, [route]);

  useEffect(() => {
    const onPopState = () => setRoute(getInitialRoute());
    window.addEventListener('popstate', onPopState);
    return () => window.removeEventListener('popstate', onPopState);
  }, []);

  useEffect(() => {
    if (!authChecked || (authRequired && !authenticated)) return;
    fetchRitual();
    const onUpdated = (e: Event) => {
      const custom = e as CustomEvent<RitualData | undefined>;
      if (custom.detail && typeof custom.detail === 'object' && 'commitments' in custom.detail) {
        setRitualData(custom.detail);
      } else {
        fetchRitual();
      }
    };
    window.addEventListener('omnidash:ritual-updated', onUpdated);
    window.addEventListener('focus', fetchRitual);
    return () => {
      window.removeEventListener('omnidash:ritual-updated', onUpdated);
      window.removeEventListener('focus', fetchRitual);
    };
  }, [authChecked, authRequired, authenticated, fetchRitual]);

  const navigate = useCallback(
    (nextRoute: RouteId, extra?: { vaultFile?: string; referenceTab?: string }) => {
      if (extra?.vaultFile) {
        setVaultDeepLink(extra.vaultFile);
      }
      if (extra?.referenceTab) {
        setReferenceTabOverride(extra.referenceTab);
      }
      setRoute(nextRoute);
      const basePath = nextRoute === 'dashboard' ? '/' : `/${nextRoute}`;
      const targetUrl =
        nextRoute === 'reference' && extra?.referenceTab
          ? `${basePath}?tab=${encodeURIComponent(extra.referenceTab)}`
          : basePath;
      if (`${window.location.pathname}${window.location.search}` !== targetUrl) {
        window.history.pushState({}, '', targetUrl);
      }
    },
    []
  );

  const handleToggleRitual = useCallback(
    async (item: string) => {
      if (togglingItem) return;
      setTogglingItem(item);
      try {
        const res = await apiFetch<{ data?: RitualData | null }>('/api/v2/ritual/toggle', {
          method: 'POST',
          body: JSON.stringify({ item }),
        });
        const updated = res.data || null;
        setRitualData(updated);
        window.dispatchEvent(new CustomEvent('omnidash:ritual-updated', { detail: updated }));
      } catch {
        await fetchRitual();
      } finally {
        setTogglingItem(null);
      }
    },
    [fetchRitual, togglingItem]
  );

  const handleRitualDataUpdated = useCallback((updated: RitualData | null) => {
    setRitualData(updated);
    window.dispatchEvent(new CustomEvent('omnidash:ritual-updated', { detail: updated }));
  }, []);

  if (!authChecked) {
    return (
      <div className="min-h-screen bg-[var(--bg)] text-[var(--text-dim)] flex items-center justify-center font-mono text-xs">
        Verifying session…
      </div>
    );
  }

  if (authRequired && !authenticated) {
    return (
      <div className="min-h-screen bg-[var(--bg)] text-[var(--text)] flex items-center justify-center p-4">
        <form
          onSubmit={handleLogin}
          className="w-full max-w-sm rounded-md border border-[var(--line)] bg-[var(--bg)] p-6 space-y-4"
        >
          <div className="flex items-center gap-2.5">
            <div className="rounded-md bg-[var(--sec-soft)] border border-[var(--sec-border)] p-2 text-[var(--sec-text-accent)]">
              <Lock className="h-4 w-4" />
            </div>
            <div>
              <h1 className="text-base font-semibold text-[var(--text)]">Unlock OmniDash</h1>
              <p className="text-xs text-[var(--text-dim)]">Enter your workspace admin password</p>
            </div>
          </div>

          {loginError && (
            <div className="rounded-md border border-[var(--danger)]/40 bg-[var(--danger-soft)] px-3 py-2 text-xs text-[var(--danger)]">
              {loginError}
            </div>
          )}

          <input
            type="password"
            value={loginPassword}
            onChange={(e) => setLoginPassword(e.target.value)}
            placeholder="OMNIDASH_ADMIN_PASSWORD"
            autoFocus
            required
            className="w-full rounded-md bg-[var(--bg)] border border-[var(--line-hi)] focus:border-[var(--sec-border)] px-3 py-2 text-sm text-[var(--text)] focus:outline-none"
          />

          <button
            type="submit"
            disabled={loggingIn}
            className="w-full rounded-md bg-[var(--sec-accent)] text-[var(--sec-on-accent)] hover:bg-[var(--sec-accent-hover)] py-2 text-sm font-semibold cursor-pointer transition-colors disabled:opacity-50"
          >
            {loggingIn ? 'Unlocking…' : 'Sign In'}
          </button>
        </form>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-transparent text-[var(--text)] flex flex-col">
      <TopBar
        currentRoute={route}
        onRouteChange={navigate}
        onOpenSearch={() => {
          setShortcutsOpen(false);
          setRitualOpen(false);
          setSearchOpen(true);
        }}
        onToggleRituals={() => {
          setSearchOpen(false);
          setShortcutsOpen(false);
          setRitualOpen((prev) => {
            const next = !prev;
            if (next) fetchRitual();
            return next;
          });
        }}
        onOpenShortcuts={() => {
          setSearchOpen(false);
          setRitualOpen(false);
          setShortcutsOpen((prev) => !prev);
        }}
        ritualCount={computeRitualCount(ritualData)}
        ritualTotal={computeRitualTotal(ritualData)}
        ritualStreak={ritualData?.streak ?? 0}
        onLogout={authRequired ? handleLogout : undefined}
      />

      <main className="flex-1 overflow-x-hidden pb-16 sm:pb-0">
        <ErrorBoundary key={route} title="Workspace View">
          {route === 'dashboard' && <DashboardPage />}
          {route === 'profile' && <ProfilePage />}
          {route === 'arena' && <ArenaPage />}
          {route === 'vault' && (
            <VaultPage
              initialFilePath={vaultDeepLink}
              onClearInitialFile={() => setVaultDeepLink(null)}
            />
          )}
          {route === 'reference' && (
            <ReferencePage
              initialTab={referenceTabOverride}
              onClearInitialTab={() => setReferenceTabOverride(null)}
            />
          )}
        </ErrorBoundary>
      </main>

      <CommandPalette
        isOpen={searchOpen}
        onClose={() => setSearchOpen(false)}
        onRouteChange={navigate}
        onToggleRituals={() => setRitualOpen(true)}
        onOpenShortcuts={() => setShortcutsOpen(true)}
      />

      <RitualModal
        isOpen={ritualOpen}
        onClose={() => setRitualOpen(false)}
        ritualData={ritualData}
        togglingItem={togglingItem}
        onToggleItem={handleToggleRitual}
        onRitualDataUpdated={handleRitualDataUpdated}
      />

      <ShortcutsModal
        isOpen={shortcutsOpen}
        onClose={() => setShortcutsOpen(false)}
        onOpenReference={() => navigate('reference')}
      />
    </div>
  );
};

export const App: React.FC = () => (
  <ToastProvider>
    <AppShell />
  </ToastProvider>
);

export default App;
