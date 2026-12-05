import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  CalendarCheck,
  Clock,
  Compass,
  FileText,
  FolderOpen,
  HelpCircle,
  Keyboard,
  Puzzle,
  Search,
  Sparkles,
} from 'lucide-react';
import { globalTimer } from '../../core/timer_lock';
import { keyRegistry } from '../../core/keyregistry';
import { apiFetch } from '../../lib/api';
import { RouteId, VaultSearchHit } from '../../lib/types';

interface CommandPaletteProps {
  isOpen: boolean;
  onClose: () => void;
  onRouteChange: (route: RouteId, extra?: { vaultFile?: string }) => void;
  onToggleRituals: () => void;
  onOpenShortcuts: () => void;
}

interface ActionEntry {
  id: string;
  title: string;
  subtitle: string;
  group: string;
  shortcut?: string;
  icon: React.ReactNode;
  run: () => void;
}

export const CommandPalette: React.FC<CommandPaletteProps> = ({
  isOpen,
  onClose,
  onRouteChange,
  onToggleRituals,
  onOpenShortcuts,
}) => {
  const [query, setQuery] = useState('');
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [ftsHits, setFtsHits] = useState<VaultSearchHit[]>([]);
  const [searching, setSearching] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const staticActions = useMemo<ActionEntry[]>(
    () => [
      {
        id: 'go-home',
        title: 'Dashboard',
        subtitle: 'Schedule, deadlines, inbox, contests & notes',
        group: 'Navigate',
        shortcut: 'Alt+1',
        icon: <Compass className="h-4 w-4 text-[var(--sec-text-accent)]" />,
        run: () => {
          onRouteChange('dashboard');
          onClose();
        },
      },
      {
        id: 'go-profile',
        title: 'Profile & Projects',
        subtitle: 'Codeforces, LeetCode, GitHub & live service probes',
        group: 'Navigate',
        shortcut: 'Alt+2',
        icon: <Compass className="h-4 w-4 text-[var(--sec-text-accent)]" />,
        run: () => {
          onRouteChange('profile');
          onClose();
        },
      },
      {
        id: 'go-arena',
        title: 'Practice Arena',
        subtitle: 'Focus timer, mental math, typing & quant puzzles',
        group: 'Navigate',
        shortcut: 'Alt+3',
        icon: <Sparkles className="h-4 w-4 text-[var(--sec-text-accent)]" />,
        run: () => {
          onRouteChange('arena');
          onClose();
        },
      },
      {
        id: 'go-vault',
        title: 'Drive Vault',
        subtitle: 'Browse files, upload folders & open reader',
        group: 'Navigate',
        shortcut: 'Alt+4',
        icon: <FolderOpen className="h-4 w-4 text-[var(--sec-text-accent)]" />,
        run: () => {
          onRouteChange('vault');
          onClose();
        },
      },
      {
        id: 'go-help',
        title: 'Google Connections & Settings',
        subtitle: 'Calendar, Gmail, Drive folder sync, config & shortcuts',
        group: 'Navigate',
        shortcut: 'Alt+5',
        icon: <HelpCircle className="h-4 w-4 text-[var(--sec-text-accent)]" />,
        run: () => {
          onRouteChange('reference');
          onClose();
        },
      },
      {
        id: 'timer-start',
        title: 'Start Focus Timer',
        subtitle: 'Resume or begin active focus session',
        group: 'Quick Actions',
        icon: <Clock className="h-4 w-4 text-[var(--ok)]" />,
        run: () => {
          globalTimer.start();
          onClose();
        },
      },
      {
        id: 'timer-pause',
        title: 'Pause Focus Timer',
        subtitle: 'Pause active session',
        group: 'Quick Actions',
        icon: <Clock className="h-4 w-4 text-[var(--warn)]" />,
        run: () => {
          globalTimer.pause();
          onClose();
        },
      },
      {
        id: 'timer-reset',
        title: 'Reset Timer to 25m',
        subtitle: 'Reset default Pomodoro duration',
        group: 'Quick Actions',
        icon: <Clock className="h-4 w-4 text-[var(--text-dim)]" />,
        run: () => {
          globalTimer.reset(25 * 60);
          onClose();
        },
      },
      {
        id: 'rituals',
        title: 'Daily Commitments Checklist',
        subtitle: 'Toggle math, probability, CP & coursework',
        group: 'Quick Actions',
        shortcut: 'r',
        icon: <CalendarCheck className="h-4 w-4 text-[var(--ok)]" />,
        run: () => {
          onClose();
          onToggleRituals();
        },
      },
      {
        id: 'shortcuts',
        title: 'Keyboard Shortcuts',
        subtitle: 'View all global and tool keybindings',
        group: 'Quick Actions',
        shortcut: '?',
        icon: <Keyboard className="h-4 w-4 text-[var(--text-dim)]" />,
        run: () => {
          onClose();
          onOpenShortcuts();
        },
      },
    ],
    [onClose, onOpenShortcuts, onRouteChange, onToggleRituals]
  );

  const filteredActions = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return staticActions;
    return staticActions.filter(
      (a) =>
        a.title.toLowerCase().includes(q) ||
        a.subtitle.toLowerCase().includes(q) ||
        a.group.toLowerCase().includes(q)
    );
  }, [query, staticActions]);

  const combinedItems = useMemo(() => {
    const ftsEntries: ActionEntry[] = ftsHits.map((hit, idx) => ({
      id: `fts-${idx}-${hit.path}`,
      title: hit.title || hit.path,
      subtitle: `${hit.scope === 'puzzles' ? 'Quant Puzzle' : hit.path}`,
      group: hit.scope === 'puzzles' ? 'Puzzles' : 'Vault Files',
      icon:
        hit.scope === 'puzzles' ? (
          <Puzzle className="h-4 w-4 text-[var(--warn)]" />
        ) : (
          <FileText className="h-4 w-4 text-[var(--sec-text-accent)]" />
        ),
      run: () => {
        if (hit.scope === 'vault') {
          onRouteChange('vault', { vaultFile: hit.path });
        } else {
          onRouteChange('arena');
        }
        onClose();
      },
    }));
    return [...filteredActions, ...ftsEntries];
  }, [filteredActions, ftsHits, onClose, onRouteChange]);

  useEffect(() => {
    if (!isOpen) {
      setQuery('');
      setFtsHits([]);
      setSelectedIndex(0);
      return;
    }

    keyRegistry.pushScope('modal');
    const focusTimer = window.setTimeout(() => inputRef.current?.focus(), 20);
    return () => {
      window.clearTimeout(focusTimer);
      keyRegistry.popScope('modal');
    };
  }, [isOpen]);

  useEffect(() => {
    if (!isOpen) return;
    const trimmed = query.trim();
    if (trimmed.length < 2) {
      setFtsHits([]);
      setSearching(false);
      return;
    }

    setSearching(true);
    const timer = window.setTimeout(async () => {
      try {
        const res = await apiFetch<{ results?: VaultSearchHit[] }>(
          `/api/v2/search?q=${encodeURIComponent(trimmed)}&limit=8`
        );
        setFtsHits(res.results || []);
      } catch {
        setFtsHits([]);
      } finally {
        setSearching(false);
      }
    }, 180);

    return () => window.clearTimeout(timer);
  }, [isOpen, query]);

  useEffect(() => {
    setSelectedIndex(0);
  }, [query, ftsHits.length]);

  useEffect(() => {
    if (!isOpen) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        onClose();
      } else if (e.key === 'ArrowDown') {
        e.preventDefault();
        setSelectedIndex((prev) =>
          combinedItems.length ? (prev + 1) % combinedItems.length : 0
        );
      } else if (e.key === 'ArrowUp') {
        e.preventDefault();
        setSelectedIndex((prev) =>
          combinedItems.length
            ? (prev - 1 + combinedItems.length) % combinedItems.length
            : 0
        );
      } else if (e.key === 'Enter' && combinedItems[selectedIndex]) {
        e.preventDefault();
        combinedItems[selectedIndex].run();
      }
    };
    window.addEventListener('keydown', handleKeyDown, true);
    return () => window.removeEventListener('keydown', handleKeyDown, true);
  }, [combinedItems, isOpen, onClose, selectedIndex]);

  if (!isOpen) return null;

  return (
    <div
      className="fixed inset-0 z-[1050] flex items-start justify-center bg-black/65 backdrop-blur-[2px] pt-[12vh] px-4"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Search workspace and commands"
        className="w-full max-w-2xl rounded-[24px] bg-[var(--surface-2)] border border-[var(--line-hi)] shadow-[0_16px_44px_rgba(0,0,0,0.65)] overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-3 px-5 py-4 border-b border-[var(--line-hi)]">
          <Search className="h-5 w-5 text-[var(--sec-text-accent)] shrink-0" />
          <input
            ref={inputRef}
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search files, quant puzzles, or run a command..."
            className="flex-1 bg-transparent text-base text-[var(--text)] placeholder-[var(--text-faint)] focus:outline-none"
          />
          {searching && (
            <span className="text-xs text-[var(--text-dim)]">Searching…</span>
          )}
          <kbd className="rounded-md bg-[var(--surface)] border border-[var(--line-hi)] px-2 py-0.5 text-[11px] font-mono text-[var(--text-dim)]">
            Esc
          </kbd>
        </div>

        <div className="max-h-[58vh] overflow-y-auto p-2">
          {combinedItems.length === 0 ? (
            <div className="py-10 text-center text-sm text-[var(--text-dim)]">
              No matching commands or files for “{query}”
            </div>
          ) : (
            combinedItems.map((item, idx) => {
              const selected = idx === selectedIndex;
              return (
                <button
                  key={item.id}
                  type="button"
                  onMouseEnter={() => setSelectedIndex(idx)}
                  onClick={item.run}
                  className={`w-full flex items-center justify-between gap-3 rounded-xl px-3.5 py-2.5 text-left transition-colors cursor-pointer ${
                    selected
                      ? 'bg-[var(--sec-soft)] text-[var(--text)]'
                      : 'text-[var(--text)] hover:bg-[var(--surface-3)]'
                  }`}
                >
                  <div className="flex items-center gap-3 min-w-0">
                    <div className="rounded-lg bg-[var(--surface)] p-2 shrink-0">
                      {item.icon}
                    </div>
                    <div className="min-w-0">
                      <div className="text-sm font-medium truncate">
                        {item.title}
                      </div>
                      <div className="text-xs text-[var(--text-dim)] truncate">
                        {item.group} · {item.subtitle}
                      </div>
                    </div>
                  </div>
                  {item.shortcut && (
                    <kbd className="rounded-md bg-[var(--surface)] border border-[var(--line-hi)] px-2 py-0.5 text-[11px] font-mono text-[var(--text-dim)] shrink-0">
                      {item.shortcut}
                    </kbd>
                  )}
                </button>
              );
            })
          )}
        </div>
      </div>
    </div>
  );
};
