import React, { useCallback, useEffect, useState } from 'react';
import { TopBar } from './components/layout/TopBar';
import { CommandPalette } from './components/modal/CommandPalette';
import { RitualModal } from './components/modal/RitualModal';
import { ShortcutsModal } from './components/modal/ShortcutsModal';
import { ToastProvider } from './components/ui/Toast';
import { ArenaPage } from './features/arena/ArenaPage';
import { DashboardPage } from './features/dashboard/DashboardPage';
import { ProfilePage } from './features/profile/ProfilePage';
import { ReferencePage } from './features/reference/ReferencePage';
import { VaultPage } from './features/vault/VaultPage';
import { apiFetch } from './lib/api';
import { RitualCommitments, RitualData, RouteId } from './lib/types';

const RITUAL_KEYS: Array<keyof RitualCommitments> = ['math', 'prob', 'cp', 'course'];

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
  return RITUAL_KEYS.filter((k) => Boolean(c[k])).length;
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
  }, [fetchRitual]);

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
    async (item: keyof RitualCommitments) => {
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
        ritualStreak={ritualData?.streak ?? 0}
      />

      <main className="flex-1 overflow-x-hidden">
        {route === 'dashboard' && (
          <DashboardPage
            onOpenConnections={() => navigate('reference', { referenceTab: 'connections' })}
          />
        )}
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
