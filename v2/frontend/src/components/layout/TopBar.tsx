import React, { useEffect, useState } from 'react';
import {
  CalendarCheck,
  Flame,
  FolderOpen,
  HelpCircle,
  LayoutDashboard,
  Pause,
  Play,
  RotateCcw,
  Search,
  Timer,
  User,
} from 'lucide-react';
import { liveWs, VitalsTelemetryData } from '../../core/websocket';
import { globalTimer, TimerState } from '../../core/timer_lock';
import { keyRegistry } from '../../core/keyregistry';
import { RouteId } from '../../lib/types';

interface TopBarProps {
  currentRoute: RouteId;
  onRouteChange: (route: RouteId) => void;
  onOpenSearch: () => void;
  onToggleRituals: () => void;
  onOpenShortcuts: () => void;
  ritualCount: number;
  ritualStreak: number;
}

const NAV_ITEMS: Array<{
  id: RouteId;
  label: string;
  shortcut: string;
  accentHex: string;
  icon: React.ReactNode;
}> = [
  {
    id: 'dashboard',
    label: 'War Room',
    shortcut: 'Alt+1',
    accentHex: '#00ff88',
    icon: <LayoutDashboard className="h-4 w-4" />,
  },
  {
    id: 'profile',
    label: 'Profile',
    shortcut: 'Alt+2',
    accentHex: '#6ea8fe',
    icon: <User className="h-4 w-4" />,
  },
  {
    id: 'arena',
    label: 'Arena',
    shortcut: 'Alt+3',
    accentHex: '#c77dff',
    icon: <Timer className="h-4 w-4" />,
  },
  {
    id: 'vault',
    label: 'Vault',
    shortcut: 'Alt+4',
    accentHex: '#eab308',
    icon: <FolderOpen className="h-4 w-4" />,
  },
];

function formatTimerClock(sec: number): string {
  const safe = Math.max(0, Math.floor(sec));
  const m = Math.floor(safe / 60);
  const s = safe % 60;
  return `${m.toString().padStart(2, '0')}:${s.toString().padStart(2, '0')}`;
}

export const TopBar: React.FC<TopBarProps> = ({
  currentRoute,
  onRouteChange,
  onOpenSearch,
  onToggleRituals,
  onOpenShortcuts,
  ritualCount,
  ritualStreak,
}) => {
  const [vitals, setVitals] = useState<VitalsTelemetryData | null>(null);
  const [wsConnected, setWsConnected] = useState<boolean>(liveWs.isConnected);
  const [timerState, setTimerState] = useState<TimerState>(() => globalTimer.getState());

  useEffect(() => {
    const offVitals = liveWs.on('vitals', (data: VitalsTelemetryData) => setVitals(data));
    const offConn = liveWs.on('connection_change', (conn: boolean) => setWsConnected(conn));
    const offTimer = globalTimer.subscribe((state) => setTimerState(state));
    return () => {
      offVitals();
      offConn();
      offTimer();
    };
  }, []);

  useEffect(() => {
    keyRegistry.register({
      id: 'nav-dashboard',
      keys: ['Alt', '1'],
      scope: 'global',
      description: 'Go to War Room',
      handler: () => onRouteChange('dashboard'),
    });
    keyRegistry.register({
      id: 'nav-profile',
      keys: ['Alt', '2'],
      scope: 'global',
      description: 'Go to Profile',
      handler: () => onRouteChange('profile'),
    });
    keyRegistry.register({
      id: 'nav-arena',
      keys: ['Alt', '3'],
      scope: 'global',
      description: 'Go to Arena',
      handler: () => onRouteChange('arena'),
    });
    keyRegistry.register({
      id: 'nav-vault',
      keys: ['Alt', '4'],
      scope: 'global',
      description: 'Go to Vault',
      handler: () => onRouteChange('vault'),
    });
    keyRegistry.register({
      id: 'nav-reference',
      keys: ['Alt', '5'],
      scope: 'global',
      description: 'Go to Help & Settings',
      handler: () => onRouteChange('reference'),
    });
    keyRegistry.register({
      id: 'nav-palette',
      keys: ['Control', 'k'],
      scope: 'global',
      description: 'Open Search & Command Palette',
      handler: onOpenSearch,
    });
    keyRegistry.register({
      id: 'nav-ritual',
      keys: ['r'],
      scope: 'global',
      description: 'Toggle Daily Rituals',
      handler: onToggleRituals,
    });
    keyRegistry.register({
      id: 'nav-shortcuts-q',
      keys: ['Shift', '?'],
      scope: 'global',
      description: 'Keyboard Shortcuts',
      handler: onOpenShortcuts,
    });
    keyRegistry.register({
      id: 'nav-shortcuts-f1',
      keys: ['F1'],
      scope: 'global',
      description: 'Keyboard Shortcuts',
      handler: onOpenShortcuts,
    });

    return () => {
      [
        'nav-dashboard',
        'nav-profile',
        'nav-arena',
        'nav-vault',
        'nav-reference',
        'nav-palette',
        'nav-ritual',
        'nav-shortcuts-q',
        'nav-shortcuts-f1',
      ].forEach((id) => keyRegistry.unregister(id));
    };
  }, [onRouteChange, onOpenSearch, onToggleRituals, onOpenShortcuts]);

  const showTimerChip =
    timerState.isRunning ||
    (timerState.mode === 'stopwatch'
      ? timerState.elapsedSeconds > 0
      : timerState.secondsRemaining < timerState.totalSeconds);

  const timerDisplay =
    timerState.mode === 'stopwatch'
      ? formatTimerClock(timerState.elapsedSeconds)
      : formatTimerClock(timerState.secondsRemaining);

  return (
    <header className="sticky top-0 z-40 h-16 bg-[var(--surface)]/95 backdrop-blur-md border-b border-[var(--line)]">
      <div className="mx-auto flex h-full max-w-[1600px] items-center justify-between gap-3 px-4 sm:px-6">
        {/* Brand + 4 Section-Themed Tabs */}
        <div className="flex items-center gap-2 sm:gap-4 min-w-0">
          <button
            type="button"
            onClick={() => onRouteChange('dashboard')}
            className="flex items-center gap-2 rounded-lg px-2 py-1 hover:bg-[var(--surface-2)] transition-colors cursor-pointer shrink-0"
            title="OmniDash Home"
          >
            <img src="/logo.svg" alt="" className="h-6 w-6 rounded-md" />
            <span
              className="hidden sm:inline font-mono text-sm font-bold tracking-wider px-2 py-0.5 rounded border"
              style={{
                color: 'var(--sec-text-accent)',
                borderColor: 'var(--sec-border)',
                backgroundColor: 'var(--sec-soft)',
              }}
            >
              OMNIDASH
            </span>
          </button>

          <nav className="flex items-center gap-1 overflow-x-auto" aria-label="Primary sections">
            {NAV_ITEMS.map((item) => {
              const active = currentRoute === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => onRouteChange(item.id)}
                  title={`${item.label} (${item.shortcut})`}
                  style={
                    active
                      ? {
                          color: item.accentHex,
                          backgroundColor: `${item.accentHex}1c`,
                          borderColor: `${item.accentHex}55`,
                        }
                      : undefined
                  }
                  className={`inline-flex items-center gap-2 rounded-full border px-3.5 py-1.5 text-sm font-medium transition-colors cursor-pointer whitespace-nowrap ${
                    active
                      ? ''
                      : 'border-transparent text-[var(--text-dim)] hover:bg-[var(--surface-2)] hover:text-[var(--text)]'
                  }`}
                >
                  {item.icon}
                  <span>{item.label}</span>
                </button>
              );
            })}
          </nav>
        </div>

        {/* Center Terminal Search Trigger */}
        <button
          type="button"
          onClick={onOpenSearch}
          className="hidden md:flex flex-1 max-w-md items-center justify-between gap-3 rounded-full bg-[var(--bg)] hover:bg-[var(--surface-2)] border border-[var(--line)] hover:border-[var(--line-hi)] px-4 py-1.5 text-sm text-[var(--text-dim)] transition-colors cursor-pointer"
          aria-label="Search workspace and commands"
        >
          <span className="flex items-center gap-2.5 truncate">
            <Search className="h-4 w-4 text-[var(--sec-text-accent)] shrink-0" />
            <span className="truncate">Search files, puzzles, commands…</span>
          </span>
          <kbd className="rounded bg-[var(--surface-2)] border border-[var(--line-hi)] px-2 py-0.5 text-[11px] font-mono text-[var(--text-dim)]">
            Ctrl+K
          </kbd>
        </button>

        {/* Right Telemetry & Actions */}
        <div className="flex items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={onOpenSearch}
            className="md:hidden rounded-full p-2 text-[var(--text-dim)] hover:bg-[var(--surface-2)] hover:text-[var(--text)] cursor-pointer"
            aria-label="Search"
            title="Search (Ctrl+K)"
          >
            <Search className="h-4 w-4" />
          </button>

          {showTimerChip && (
            <div className="inline-flex items-center gap-1.5 rounded-full bg-[var(--surface-2)] border border-[var(--line-hi)] pl-3 pr-1.5 py-1 text-xs">
              <span
                className={`h-2 w-2 rounded-full ${
                  timerState.isRunning ? 'bg-[var(--ok)] animate-pulse' : 'bg-[var(--warn)]'
                }`}
              />
              <button
                type="button"
                onClick={() => onRouteChange('arena')}
                className="font-mono tabular font-semibold text-[var(--text)] hover:text-[var(--sec-text-accent)] cursor-pointer"
                title={timerState.label || 'Open Focus Timer'}
              >
                {timerDisplay}
              </button>
              <button
                type="button"
                onClick={() => (timerState.isRunning ? globalTimer.pause() : globalTimer.start())}
                className="rounded-full p-1 text-[var(--text-dim)] hover:bg-[var(--surface-3)] hover:text-[var(--text)] cursor-pointer"
                title={timerState.isRunning ? 'Pause timer' : 'Resume timer'}
              >
                {timerState.isRunning ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
              </button>
              <button
                type="button"
                onClick={() => globalTimer.reset()}
                className="rounded-full p-1 text-[var(--text-dim)] hover:bg-[var(--surface-3)] hover:text-[var(--danger)] cursor-pointer"
                title="Reset timer"
              >
                <RotateCcw className="h-3 w-3" />
              </button>
            </div>
          )}

          <button
            type="button"
            onClick={onToggleRituals}
            title="Daily Commitments (r)"
            className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer ${
              ritualCount === 4
                ? 'bg-[var(--ok-soft)] border-[var(--ok)]/40 text-[var(--ok)]'
                : 'bg-[var(--surface-2)] border-[var(--line-hi)] text-[var(--text)] hover:bg-[var(--surface-3)]'
            }`}
          >
            <CalendarCheck className="h-3.5 w-3.5" />
            <span className="font-mono tabular">{ritualCount}/4</span>
            {ritualStreak > 0 && (
              <span className="hidden sm:inline-flex items-center gap-0.5 text-[var(--warn)]">
                <Flame className="h-3 w-3" />
                {ritualStreak}
              </span>
            )}
          </button>

          <div
            className="hidden sm:inline-flex items-center gap-2 rounded-full bg-[var(--surface-2)] border border-[var(--line)] px-3 py-1.5 text-xs text-[var(--text-dim)]"
            title={
              vitals
                ? `CPU ${vitals.cpu_percent}% • RAM ${vitals.ram_used_gb}/${vitals.ram_total_gb} GB • Up ${vitals.uptime}`
                : 'System Telemetry'
            }
          >
            <span
              className={`h-2 w-2 rounded-full ${
                wsConnected ? 'bg-[var(--ok)] shadow-[0_0_6px_#3fb950]' : 'bg-[var(--danger)]'
              }`}
            />
            <span className="font-mono tabular">
              {vitals ? `CPU ${vitals.cpu_percent}% · ${vitals.uptime}` : 'LIVE'}
            </span>
          </div>

          <button
            type="button"
            onClick={() => onRouteChange('reference')}
            title="Help & Workspace Settings (Alt+5)"
            aria-label="Help & Settings"
            style={
              currentRoute === 'reference'
                ? {
                    color: 'var(--sec-text-accent)',
                    backgroundColor: 'var(--sec-soft)',
                  }
                : undefined
            }
            className="rounded-full p-2 text-[var(--text-dim)] hover:bg-[var(--surface-2)] hover:text-[var(--text)] transition-colors cursor-pointer"
          >
            <HelpCircle className="h-4 w-4" />
          </button>
        </div>
      </div>
    </header>
  );
};
