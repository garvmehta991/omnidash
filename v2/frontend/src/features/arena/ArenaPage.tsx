import React, { useCallback, useEffect, useState } from 'react';
import {
  Calculator,
  Clock,
  Flame,
  Keyboard,
  Maximize2,
  Minimize2,
  Puzzle,
  Sparkles,
} from 'lucide-react';
import { keyRegistry } from '../../core/keyregistry';
import { apiFetch } from '../../lib/api';
import { CourseMap, GamificationSnapshot } from '../../lib/types';
import { Button, PillTabs } from '../../components/ui/Primitives';
import { FocusClockPanel } from './FocusClockPanel';
import { MentalMathPanel } from './MentalMathPanel';
import { CodeTypingPanel } from './CodeTypingPanel';
import { QuantPuzzlesPanel } from './QuantPuzzlesPanel';
import { DailyWarmupPanel } from './DailyWarmupPanel';

type ArenaTab = 'warmup' | 'timer' | 'math' | 'typing' | 'puzzles';

export const ArenaPage: React.FC = () => {
  const [tab, setTab] = useState<ArenaTab>('timer');
  const [zenMode, setZenMode] = useState(false);
  const [courses, setCourses] = useState<CourseMap>({});
  const [gamification, setGamification] = useState<GamificationSnapshot | null>(null);

  const loadArenaHeader = useCallback(async () => {
    try {
      const [gRes, cRes] = await Promise.all([
        apiFetch<{ gamification?: GamificationSnapshot }>('/api/v2/arena/gamification'),
        apiFetch<{ courses?: CourseMap }>('/api/v2/courses'),
      ]);
      if (gRes.gamification) setGamification(gRes.gamification);
      if (cRes.courses) setCourses(cRes.courses);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    loadArenaHeader();
  }, [loadArenaHeader]);

  useEffect(() => {
    keyRegistry.pushScope('arena');
    keyRegistry.register({
      id: 'arena-zen',
      keys: ['z'],
      scope: 'arena',
      description: 'Toggle Zen Mode',
      handler: () => setZenMode((v) => !v),
    });
    keyRegistry.register({
      id: 'arena-zen-esc',
      keys: ['Escape'],
      scope: 'arena',
      description: 'Exit Zen Mode',
      handler: () => {
        if (!zenMode) return false;
        setZenMode(false);
        return true;
      },
    });
    return () => {
      keyRegistry.unregister('arena-zen');
      keyRegistry.unregister('arena-zen-esc');
      keyRegistry.popScope('arena');
    };
  }, [zenMode]);

  return (
    <div className="mx-auto max-w-[1600px] px-4 sm:px-6 py-6 space-y-6">
      {/* Header & Tabs */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex flex-wrap items-center gap-4">
          <h1 className="text-2xl font-semibold tracking-tight text-[var(--text)]">
            Practice Arena
          </h1>
          {!zenMode && (
            <PillTabs
              value={tab}
              onChange={setTab}
              options={[
                { id: 'warmup', label: '10-Min Warmup', icon: <Flame className="h-3.5 w-3.5" /> },
                { id: 'timer', label: 'Focus Clock', icon: <Clock className="h-3.5 w-3.5" /> },
                { id: 'math', label: 'Mental Math', icon: <Calculator className="h-3.5 w-3.5" /> },
                { id: 'typing', label: 'Typing', icon: <Keyboard className="h-3.5 w-3.5" /> },
                { id: 'puzzles', label: 'Quant Puzzles', icon: <Puzzle className="h-3.5 w-3.5" /> },
              ]}
            />
          )}
        </div>

        <div className="flex items-center gap-3">
          {gamification && (
            <div className="inline-flex items-center gap-2 rounded-full bg-[var(--surface)] border border-[var(--line)] px-3.5 py-1.5 text-xs">
              <Sparkles className="h-3.5 w-3.5 text-[var(--sec-text-accent)]" />
              <span className="font-semibold text-[var(--text)]">Lvl {gamification.level}</span>
              <span className="font-time tabular text-[var(--text-dim)]">
                {gamification.xp_current}/{gamification.xp_target} XP
              </span>
              {gamification.streak_days > 0 && (
                <span className="inline-flex items-center gap-0.5 text-[var(--warn)] font-medium">
                  <Flame className="h-3.5 w-3.5" />
                  {gamification.streak_days}d
                </span>
              )}
            </div>
          )}

          {tab === 'timer' && (
            <Button
              variant={zenMode ? 'primary' : 'outlined'}
              size="sm"
              onClick={() => setZenMode((v) => !v)}
              title="Toggle Zen Mode (Z)"
            >
              {zenMode ? <Minimize2 className="h-3.5 w-3.5" /> : <Maximize2 className="h-3.5 w-3.5" />}
              {zenMode ? 'Exit Zen' : 'Zen Mode'}
            </Button>
          )}
        </div>
      </div>

      {/* Tab Content */}
      {tab === 'warmup' && <DailyWarmupPanel onGamificationUpdate={setGamification} />}
      {tab === 'timer' && (
        <FocusClockPanel
          courses={courses}
          zenMode={zenMode}
          onGamificationUpdate={setGamification}
        />
      )}
      {tab === 'math' && <MentalMathPanel onGamificationUpdate={setGamification} />}
      {tab === 'typing' && <CodeTypingPanel onGamificationUpdate={setGamification} />}
      {tab === 'puzzles' && <QuantPuzzlesPanel onGamificationUpdate={setGamification} />}
    </div>
  );
};
