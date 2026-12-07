import React, { useEffect, useRef, useState } from 'react';
import {
  CalendarCheck,
  Check,
  Flame,
  FolderOpen,
  HelpCircle,
  LayoutDashboard,
  Lock,
  Pause,
  Play,
  RotateCcw,
  Search,
  Timer,
  User,
} from 'lucide-react';
import { globalTimer, TimerState } from '../../core/timer_lock';
import { keyRegistry } from '../../core/keyregistry';
import { apiFetch, emitRitualUpdated, emitSessionSaved } from '../../lib/api';
import { RouteId } from '../../lib/types';
import { useToast } from '../ui/Toast';
import { StatusDot, Tooltip } from '../ui/Primitives';

interface TopBarProps {
  currentRoute: RouteId;
  onRouteChange: (route: RouteId) => void;
  onOpenSearch: () => void;
  onToggleRituals: () => void;
  onOpenShortcuts: () => void;
  ritualCount: number;
  ritualTotal?: number;
  ritualStreak: number;
  onLogout?: () => void;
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
    label: 'Dashboard',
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
    accentHex: '#ff4757',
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
  ritualTotal = 4,
  ritualStreak,
  onLogout,
}) => {
  const { showToast } = useToast();
  const [timerState, setTimerState] = useState<TimerState>(() => globalTimer.getState());
  const [savingTimer, setSavingTimer] = useState(false);
  const currentRouteRef = useRef<RouteId>(currentRoute);

  useEffect(() => {
    currentRouteRef.current = currentRoute;
  }, [currentRoute]);

  useEffect(() => {
    const offTimer = globalTimer.subscribe((state) => setTimerState(state));
    return () => {
      offTimer();
    };
  }, []);

  useEffect(() => {
    keyRegistry.register({
      id: 'nav-dashboard',
      keys: ['Alt', '1'],
      scope: 'global',
      description: 'Go to Dashboard',
      handler: () => onRouteChange('dashboard'),
    });
    keyRegistry.register({
      id: 'nav-prev-tab',
      keys: ['['],
      scope: 'global',
      description: 'Switch to previous tab',
      handler: () => {
        if (keyRegistry.getActiveScope() !== 'global') return false;
        const idx = NAV_ITEMS.findIndex((item) => item.id === currentRouteRef.current);
        const nextIdx = idx === -1 ? NAV_ITEMS.length - 1 : (idx - 1 + NAV_ITEMS.length) % NAV_ITEMS.length;
        onRouteChange(NAV_ITEMS[nextIdx].id);
      },
    });
    keyRegistry.register({
      id: 'nav-next-tab',
      keys: [']'],
      scope: 'global',
      description: 'Switch to next tab',
      handler: () => {
        if (keyRegistry.getActiveScope() !== 'global') return false;
        const idx = NAV_ITEMS.findIndex((item) => item.id === currentRouteRef.current);
        const nextIdx = idx === -1 ? 0 : (idx + 1) % NAV_ITEMS.length;
        onRouteChange(NAV_ITEMS[nextIdx].id);
      },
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
        'nav-prev-tab',
        'nav-next-tab',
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

  const timerElapsedSec =
    timerState.mode === 'stopwatch'
      ? timerState.elapsedSeconds
      : timerState.elapsedSeconds > 0
        ? timerState.elapsedSeconds
        : Math.max(0, timerState.totalSeconds - timerState.secondsRemaining);

  const handleQuickSaveTimer = async () => {
    if (savingTimer || timerElapsedSec < 5) return;
    setSavingTimer(true);
    try {
      const res = await apiFetch<{ xp_awarded?: number; ritual_updated?: boolean }>(
        '/api/v2/timer/sessions',
        {
          method: 'POST',
          body: JSON.stringify({
            label: timerState.label || 'Focus Session',
            duration_ms: Math.max(60_000, Math.round(timerElapsedSec * 1000)),
            mode: 'focus',
            course_code: timerState.courseCode || null,
            task_id: timerState.taskId || null,
            complete_task: false,
          }),
        }
      );
      if (res.ritual_updated) emitRitualUpdated();
      emitSessionSaved();
      showToast(`Logged focus session (+${res.xp_awarded || 0} XP)`, 'success');
      globalTimer.clearTaskContext();
      globalTimer.reset(
        timerState.mode === 'stopwatch' ? 0 : timerState.totalSeconds,
        timerState.mode
      );
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to save timer', 'error');
    } finally {
      setSavingTimer(false);
    }
  };

  return (
    <header className="sticky top-0 z-40 h-14 bg-[var(--bg)]/88 backdrop-blur-md border-b border-[var(--line)]">
      <div className="mx-auto flex h-full max-w-[1600px] items-center justify-between gap-3 px-4 sm:px-6">
        {/* Brand + 4 Minimalist Terminal Tabs */}
        <div className="flex items-center gap-2 sm:gap-4 min-w-0">
          <button
            type="button"
            onClick={() => onRouteChange('dashboard')}
            className="flex items-center rounded-md p-1 hover:bg-[var(--surface-2)] transition-colors cursor-pointer shrink-0"
            title="OmniDash Dashboard"
            aria-label="OmniDash Dashboard"
          >
            <svg
              xmlns="http://www.w3.org/2000/svg"
              viewBox="0 0 40 40"
              fill="none"
              aria-hidden="true"
              className="h-7 w-7 rounded"
            >
              <rect
                x="1.5"
                y="1.5"
                width="37"
                height="37"
                rx="8"
                fill="#0b0c0e"
                stroke="#23262b"
                strokeWidth="1.25"
              />
              <line
                x1="12"
                y1="2"
                x2="28"
                y2="2"
                stroke="var(--sec-accent, #00ff88)"
                strokeWidth="1.5"
                strokeLinecap="round"
                opacity="0.85"
              />
              <path
                d="M12.5 11.5H9.5V28.5H12.5"
                stroke="#6b7280"
                strokeWidth="1.8"
                strokeLinecap="square"
              />
              <path
                d="M27.5 11.5H30.5V28.5H27.5"
                stroke="#6b7280"
                strokeWidth="1.8"
                strokeLinecap="square"
              />
              <path
                d="M14.5 15.5L20 20L14.5 24.5"
                stroke="#e7e9ee"
                strokeWidth="2.1"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
              <line
                x1="21.5"
                y1="24.5"
                x2="25.5"
                y2="24.5"
                stroke="var(--sec-accent, #00ff88)"
                strokeWidth="2.2"
                strokeLinecap="round"
              />
            </svg>
          </button>

          <nav
            className="fixed bottom-0 inset-x-0 z-40 grid grid-cols-5 border-t border-[var(--line)] bg-[var(--bg)]/95 backdrop-blur-md px-1 py-1 sm:static sm:flex sm:items-center sm:gap-1 sm:border-t-0 sm:bg-transparent sm:backdrop-blur-none sm:p-0"
            aria-label="Primary sections"
          >
            {NAV_ITEMS.map((item) => {
              const active = currentRoute === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => onRouteChange(item.id)}
                  aria-current={active ? 'page' : undefined}
                  title={`${item.label} (${item.shortcut})`}
                  style={
                    active
                      ? {
                          color: item.accentHex,
                          backgroundColor: `${item.accentHex}14`,
                          borderColor: item.accentHex,
                        }
                      : undefined
                  }
                  className={`inline-flex flex-col sm:flex-row items-center justify-center sm:justify-start gap-0.5 sm:gap-1.5 rounded-md border-t-2 sm:border-t-0 sm:border-b-2 border-transparent px-1.5 sm:px-3 py-1.5 text-[11px] sm:text-xs font-medium tracking-wide transition-colors cursor-pointer whitespace-nowrap min-w-0 ${
                    active
                      ? ''
                      : 'text-[var(--text-dim)] hover:bg-[var(--surface-2)] hover:text-[var(--text)]'
                  }`}
                >
                  {item.icon}
                  <span className="truncate max-w-full">{item.label}</span>
                </button>
              );
            })}
          </nav>
        </div>

        {/* Right Telemetry & Actions (with Search shifted right, no Ctrl+K badge) */}
        <div className="flex items-center gap-1.5 shrink-0">
          <button
            type="button"
            onClick={onOpenSearch}
            className="hidden md:flex w-60 lg:w-72 items-center gap-2 rounded-lg bg-[var(--surface-1)] hover:bg-[var(--surface-2)] border border-[var(--line)] hover:border-[var(--line-hi)] shadow-[var(--shadow-tile)] px-3 py-1.5 text-xs text-[var(--text-dim)] transition-colors cursor-pointer mr-1"
            aria-label="Search workspace and commands"
          >
            <span className="flex items-center gap-2 truncate font-mono">
              <span className="text-[var(--sec-text-accent)]">&gt;_</span>
              <Search className="h-3.5 w-3.5 text-[var(--text-dim)] shrink-0" />
              <span className="truncate">Search files, puzzles, commands…</span>
            </span>
          </button>
          <button
            type="button"
            onClick={onOpenSearch}
            className="md:hidden rounded-md p-2 text-[var(--text-dim)] hover:bg-[var(--surface-2)] hover:text-[var(--text)] cursor-pointer"
            aria-label="Search"
            title="Search"
          >
            <Search className="h-4 w-4" />
          </button>

          {showTimerChip && (
            <div className="inline-flex items-center gap-1.5 rounded-md bg-[var(--surface-2)] border border-[var(--line)] pl-2.5 pr-1 py-1 text-xs">
              <StatusDot
                status={timerState.isRunning ? 'online' : 'warn'}
                pulse={timerState.isRunning}
              />
              <button
                type="button"
                onClick={() => onRouteChange('arena')}
                className="font-time tabular font-semibold text-[var(--text)] hover:text-[var(--sec-text-accent)] cursor-pointer"
                title={timerState.label || 'Open Focus Timer'}
              >
                {timerDisplay}
              </button>
              <button
                type="button"
                onClick={() => (timerState.isRunning ? globalTimer.pause() : globalTimer.start())}
                className="rounded p-1 text-[var(--text-dim)] hover:bg-[var(--surface-3)] hover:text-[var(--text)] cursor-pointer"
                title={timerState.isRunning ? 'Pause timer' : 'Resume timer'}
              >
                {timerState.isRunning ? <Pause className="h-3 w-3" /> : <Play className="h-3 w-3" />}
              </button>
              {timerElapsedSec >= 5 && (
                <button
                  type="button"
                  onClick={handleQuickSaveTimer}
                  disabled={savingTimer}
                  className="rounded p-1 text-[var(--text-dim)] hover:bg-[var(--ok-soft)] hover:text-[var(--ok)] cursor-pointer disabled:opacity-50"
                  title="Log session & earn XP"
                  aria-label="Log focus session"
                >
                  <Check className="h-3 w-3" />
                </button>
              )}
              <button
                type="button"
                onClick={() => {
                  globalTimer.clearTaskContext();
                  globalTimer.reset();
                }}
                className="rounded p-1 text-[var(--text-dim)] hover:bg-[var(--surface-3)] hover:text-[var(--danger)] cursor-pointer"
                title="Reset timer"
              >
                <RotateCcw className="h-3 w-3" />
              </button>
            </div>
          )}

          <Tooltip content="Daily Habits & Focus Mode" shortcut="R">
            <button
              type="button"
              onClick={onToggleRituals}
              aria-label="Daily Habits & Focus Mode"
              className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs font-medium transition-colors cursor-pointer ${
                ritualTotal > 0 && ritualCount === ritualTotal
                  ? 'bg-[var(--ok-soft)] border-[var(--ok)]/40 text-[var(--ok)]'
                  : 'bg-[var(--surface-2)] border-[var(--line)] text-[var(--text)] hover:border-[var(--line-hi)]'
              }`}
            >
              <CalendarCheck className="h-3.5 w-3.5" />
              <span className="font-time tabular">
                {ritualCount}/{ritualTotal}
              </span>
              {ritualStreak > 0 && (
                <span className="hidden sm:inline-flex items-center gap-0.5 text-[var(--warn)] font-time tabular">
                  <Flame className="h-3 w-3" />
                  {ritualStreak}
                </span>
              )}
            </button>
          </Tooltip>

          <Tooltip content="Connections & Settings" shortcut="Alt+5">
            <button
              type="button"
              onClick={() => onRouteChange('reference')}
              aria-label="Connections & Settings"
            style={
              currentRoute === 'reference'
                ? {
                    color: 'var(--sec-text-accent)',
                    backgroundColor: 'var(--sec-soft)',
                    borderColor: 'var(--sec-border)',
                  }
                : undefined
            }
            className="rounded-md border border-transparent p-1.5 text-[var(--text-dim)] hover:bg-[var(--surface-2)] hover:text-[var(--text)] transition-colors cursor-pointer"
          >
            <HelpCircle className="h-4 w-4" />
          </button>
          </Tooltip>

          {onLogout && (
            <button
              type="button"
              onClick={onLogout}
              title="Lock session"
              aria-label="Lock session"
              className="rounded-md border border-transparent p-1.5 text-[var(--text-dim)] hover:bg-[var(--surface-2)] hover:text-[var(--danger)] transition-colors cursor-pointer"
            >
              <Lock className="h-4 w-4" />
            </button>
          )}
        </div>
      </div>
    </header>
  );
};
