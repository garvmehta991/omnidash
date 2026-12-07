import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  Brain,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Flame,
  Pause,
  Play,
  RotateCcw,
  Sparkles,
} from 'lucide-react';
import { apiFetch, emitRitualUpdated, loadLocalVendorScript } from '../../lib/api';
import { GamificationSnapshot, Sm2ReviewState } from '../../lib/types';
import { Badge, Button, Card, EmptyState, WorkspaceSkeleton } from '../../components/ui/Primitives';
import { useToast } from '../../components/ui/Toast';
import { renderMathText } from './QuantPuzzlesPanel';

interface WarmupMathFact {
  key: string;
  prompt: string;
  answer: number;
  mode: string;
  source: 'struggled' | 'slow' | 'calibrated';
  weight?: number;
  elapsed_sec?: number;
}

interface WarmupPuzzle {
  id: string;
  title: string;
  category: string;
  difficulty: string;
  source?: string;
  question: string;
  hint?: string;
  solution?: string;
  srs?: Sm2ReviewState;
}

interface WarmupBundleResponse {
  duration_seconds: number;
  math_mode: string;
  math_facts: WarmupMathFact[];
  total_struggled_facts: number;
  puzzles: WarmupPuzzle[];
  due_count: number;
  total_bank: number;
}

interface DailyWarmupPanelProps {
  onGamificationUpdate: (g: GamificationSnapshot) => void;
}

function formatMMSS(sec: number): string {
  const s = Math.max(0, Math.floor(sec));
  const m = Math.floor(s / 60);
  const rem = s % 60;
  return `${String(m).padStart(2, '0')}:${String(rem).padStart(2, '0')}`;
}

export const DailyWarmupPanel: React.FC<DailyWarmupPanelProps> = ({
  onGamificationUpdate,
}) => {
  const { showToast } = useToast();
  const [bundle, setBundle] = useState<WarmupBundleResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [secondsLeft, setSecondsLeft] = useState(600);
  const [phase, setPhase] = useState<'math' | 'puzzle' | 'done'>('math');
  const [factIdx, setFactIdx] = useState(0);
  const [mathInput, setMathInput] = useState('');
  const [factsCompleted, setFactsCompleted] = useState(0);
  const [factStartMs, setFactStartMs] = useState(() => Date.now());
  const [puzzleIdx, setPuzzleIdx] = useState(0);
  const [puzzlesRated, setPuzzlesRated] = useState(0);
  const [showHint, setShowHint] = useState(false);
  const [showSolution, setShowSolution] = useState(false);
  const [submittingReview, setSubmittingReview] = useState(false);
  const [purifyReady, setPurifyReady] = useState(() => Boolean(window.DOMPurify));
  const inputRef = useRef<HTMLInputElement>(null);

  const loadWarmup = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiFetch<WarmupBundleResponse>('/api/v2/warmup/daily?math_limit=8&puzzle_limit=2');
      setBundle(res);
      setSecondsLeft(res.duration_seconds || 600);
      setPhase(res.math_facts.length > 0 ? 'math' : res.puzzles.length > 0 ? 'puzzle' : 'done');
      setFactIdx(0);
      setPuzzleIdx(0);
      setFactsCompleted(0);
      setPuzzlesRated(0);
      setMathInput('');
      setShowHint(false);
      setShowSolution(false);
      setFactStartMs(Date.now());
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to load daily warmup', 'error');
    } finally {
      setLoading(false);
    }
  }, [showToast]);

  useEffect(() => {
    loadWarmup();
    loadLocalVendorScript('/vendor/dompurify.min.js', () => Boolean(window.DOMPurify))
      .then(() => setPurifyReady(true))
      .catch(() => undefined);
  }, [loadWarmup]);

  useEffect(() => {
    if (!running || phase === 'done') return;
    if (secondsLeft <= 0) {
      setRunning(false);
      setPhase('done');
      showToast('10-minute Daily Warmup timer complete!', 'info');
      return;
    }
    const timerId = window.setTimeout(() => setSecondsLeft((s) => s - 1), 1000);
    return () => window.clearTimeout(timerId);
  }, [running, phase, secondsLeft, showToast]);

  const currentFact = bundle?.math_facts?.[factIdx] || null;
  const currentPuzzle = bundle?.puzzles?.[puzzleIdx] || null;

  const handleMathInput = async (val: string) => {
    setMathInput(val);
    if (!currentFact) return;
    const parsed = Number.parseInt(val.trim(), 10);
    if (Number.isNaN(parsed) || parsed !== currentFact.answer) return;

    if (!running) setRunning(true);
    const elapsedSec = Math.round(((Date.now() - factStartMs) / 1000) * 100) / 100;
    const nextDone = factsCompleted + 1;
    setFactsCompleted(nextDone);
    setMathInput('');
    setFactStartMs(Date.now());

    // Record fast solve improvement silently
    apiFetch('/api/v2/math/mastery', {
      method: 'POST',
      body: JSON.stringify({
        activeMode: currentFact.mode || bundle?.math_mode || 'zetamac_mul',
        modes: {
          [currentFact.mode || bundle?.math_mode || 'zetamac_mul']: {
            mastered: { [currentFact.key]: { time: elapsedSec } },
          },
        },
      }),
    }).catch(() => undefined);

    if (bundle && factIdx + 1 < bundle.math_facts.length) {
      setFactIdx((i) => i + 1);
      window.setTimeout(() => inputRef.current?.focus(), 10);
    } else if (bundle && bundle.puzzles.length > 0) {
      setPhase('puzzle');
      setPuzzleIdx(0);
      setShowHint(false);
      setShowSolution(false);
      showToast('Math warmup done! Moving to SM-2 Quant Puzzles.', 'success');
    } else {
      setRunning(false);
      setPhase('done');
    }
  };

  const handleRatePuzzle = async (quality: 1 | 3 | 4 | 5) => {
    if (!currentPuzzle || submittingReview) return;
    setSubmittingReview(true);
    try {
      const res = await apiFetch<{
        xp_awarded?: number;
        ritual_updated?: boolean;
        gamification?: GamificationSnapshot;
        review?: { interval_days?: number };
      }>(`/api/v2/puzzles/${encodeURIComponent(currentPuzzle.id)}/review`, {
        method: 'POST',
        body: JSON.stringify({ quality, title: currentPuzzle.title }),
      });
      if (res.gamification) onGamificationUpdate(res.gamification);
      if (res.ritual_updated) emitRitualUpdated();

      const nextInterval = res.review?.interval_days ?? 0;
      const nextMsg = nextInterval <= 0 ? 're-queued (10m)' : `next review in ${nextInterval}d`;
      showToast(
        res.xp_awarded
          ? `Rated · ${nextMsg} (+${res.xp_awarded} XP)`
          : `Rated · ${nextMsg}`,
        'success'
      );

      setPuzzlesRated((n) => n + 1);
      if (bundle && puzzleIdx + 1 < bundle.puzzles.length) {
        setPuzzleIdx((i) => i + 1);
        setShowHint(false);
        setShowSolution(false);
      } else {
        setRunning(false);
        setPhase('done');
      }
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to save rating', 'error');
    } finally {
      setSubmittingReview(false);
    }
  };

  const totalSteps = (bundle?.math_facts.length || 0) + (bundle?.puzzles.length || 0);
  const completedSteps = factsCompleted + puzzlesRated;
  const progressPct = totalSteps > 0 ? Math.round((completedSteps / totalSteps) * 100) : 0;

  if (loading) {
    return (
      <Card>
        <WorkspaceSkeleton label="Building your 10-minute Daily Warmup…" rows={3} />
      </Card>
    );
  }

  return (
    <div className="space-y-5">
      {/* Header Countdown & Progress */}
      <Card>
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[var(--sec-soft)] text-[var(--sec-text-accent)]">
              <Flame className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-lg font-semibold text-[var(--text)]">
                10-Min Daily Warmup
              </h2>
              <p className="text-xs text-[var(--text-muted)]">
                {bundle?.math_facts.length || 0} weak/calibrated math facts ·{' '}
                {bundle?.puzzles.length || 0} due SM-2 puzzles ({bundle?.due_count || 0} overdue)
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <div className="rounded-xl border border-[var(--line)] bg-[var(--bg)] px-4 py-2 text-2xl font-bold text-[var(--sec-text-accent)] font-time tabular">
              {formatMMSS(secondsLeft)}
            </div>
            <Button
              variant="tonal"
              size="sm"
              onClick={() => setRunning((r) => !r)}
              disabled={phase === 'done'}
            >
              {running ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4" />}
              {running ? 'Pause' : 'Start'}
            </Button>
            <Button variant="ghost" size="sm" onClick={loadWarmup} title="Reload daily warmup">
              <RotateCcw className="h-4 w-4" />
            </Button>
          </div>
        </div>

        <div className="mt-4">
          <div className="flex items-center justify-between text-xs text-[var(--text-muted)] mb-1.5">
            <span>
              {phase === 'math'
                ? 'Phase 1/2 · Speed Math Calibration'
                : phase === 'puzzle'
                  ? 'Phase 2/2 · Quant Puzzle Recall'
                  : 'Session Complete'}
            </span>
            <span className="font-time tabular">
              {completedSteps}/{totalSteps} ({progressPct}%)
            </span>
          </div>
          <div className="h-2 w-full rounded-full bg-[var(--surface-2)] overflow-hidden">
            <div
              className="h-full rounded-full bg-[var(--sec-accent)] transition-all duration-300"
              style={{ width: `${progressPct}%` }}
            />
          </div>
        </div>
      </Card>

      {/* Phase 1: Weak & Slow Math Facts */}
      {phase === 'math' && currentFact && (
        <Card>
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2">
              <Badge tone={currentFact.source === 'struggled' ? 'danger' : 'primary'}>
                {currentFact.source === 'struggled'
                  ? 'Struggled Fact'
                  : currentFact.source === 'slow'
                    ? `Slow (${currentFact.elapsed_sec}s)`
                    : 'Calibrated Drill'}
              </Badge>
              <span className="text-xs text-[var(--text-muted)] font-time tabular">
                Fact {factIdx + 1} of {bundle?.math_facts.length || 0}
              </span>
            </div>
            {bundle && bundle.puzzles.length > 0 && (
              <Button variant="ghost" size="sm" onClick={() => setPhase('puzzle')}>
                Skip to Puzzles
              </Button>
            )}
          </div>

          <div className="py-8 flex flex-col items-center gap-6">
            <div className="text-5xl font-bold tracking-tight text-[var(--text)] font-time tabular">
              {currentFact.prompt}
            </div>
            <input
              ref={inputRef}
              type="text"
              inputMode="numeric"
              value={mathInput}
              onChange={(e) => handleMathInput(e.target.value)}
              placeholder="Answer..."
              autoFocus
              className="w-48 rounded-2xl border border-[var(--sec-border)] bg-[var(--surface-2)] px-4 py-3 text-center text-2xl font-semibold text-[var(--text)] font-time tabular focus:outline-none focus:ring-2 focus:ring-[var(--sec-accent)]"
            />
          </div>
        </Card>
      )}

      {/* Phase 2: Due SM-2 Quant Puzzles */}
      {phase === 'puzzle' && currentPuzzle && (
        <Card>
          <div className="flex flex-wrap items-start justify-between gap-3 mb-4">
            <div>
              <div className="flex items-center gap-2 mb-1">
                <Badge tone="primary">
                  <Brain className="h-3 w-3 mr-1 inline" />
                  Puzzle {puzzleIdx + 1}/{bundle?.puzzles.length || 0}
                </Badge>
                <Badge tone={currentPuzzle.srs?.is_new ? 'warning' : 'success'}>
                  {currentPuzzle.srs?.is_new
                    ? 'New'
                    : `Interval ${currentPuzzle.srs?.interval_days || 1}d`}
                </Badge>
              </div>
              <h3 className="text-lg font-semibold text-[var(--text)]">{currentPuzzle.title}</h3>
            </div>
            <Badge tone="neutral">{currentPuzzle.difficulty}</Badge>
          </div>

          <div
            className="md-prose rounded-xl bg-[var(--surface-2)] border border-[var(--line)] shadow-[var(--shadow-tile)] p-5 mb-4"
            dangerouslySetInnerHTML={{
              __html: renderMathText(currentPuzzle.question || '', purifyReady),
            }}
          />

          {currentPuzzle.hint && (
            <div className="rounded-xl border border-[var(--line)] bg-[var(--bg)] mb-3 overflow-hidden">
              <button
                type="button"
                onClick={() => setShowHint((v) => !v)}
                className="w-full flex items-center justify-between px-4 py-2.5 text-xs font-medium text-[var(--text)] cursor-pointer hover:bg-[var(--surface)]"
              >
                <span>Hint</span>
                {showHint ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
              </button>
              {showHint && (
                <div
                  className="md-prose border-t border-[var(--line)] px-4 py-3 text-sm"
                  dangerouslySetInnerHTML={{
                    __html: renderMathText(currentPuzzle.hint, purifyReady),
                  }}
                />
              )}
            </div>
          )}

          {currentPuzzle.solution && (
            <div className="rounded-xl border border-[var(--line)] bg-[var(--bg)] mb-5 overflow-hidden">
              <button
                type="button"
                onClick={() => setShowSolution((v) => !v)}
                className="w-full flex items-center justify-between px-4 py-2.5 text-xs font-medium text-[var(--text)] cursor-pointer hover:bg-[var(--surface)]"
              >
                <span>Solution</span>
                {showSolution ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
              </button>
              {showSolution && (
                <div
                  className="md-prose border-t border-[var(--line)] px-4 py-3 text-sm"
                  dangerouslySetInnerHTML={{
                    __html: renderMathText(currentPuzzle.solution, purifyReady),
                  }}
                />
              )}
            </div>
          )}

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
            {(
              [
                { label: 'Again', q: 1 as const, key: 'again', cls: 'border-[var(--danger)]/40 text-[var(--danger)]' },
                { label: 'Hard', q: 3 as const, key: 'hard', cls: 'border-[var(--warn)]/40 text-[var(--warn)]' },
                { label: 'Good', q: 4 as const, key: 'good', cls: 'border-[var(--ok)]/40 text-[var(--ok)]' },
                { label: 'Easy', q: 5 as const, key: 'easy', cls: 'border-[var(--sec-border)] text-[var(--sec-text-accent)]' },
              ] as const
            ).map((btn) => (
              <button
                key={btn.label}
                type="button"
                disabled={submittingReview}
                onClick={() => handleRatePuzzle(btn.q)}
                className={`rounded-xl border bg-[var(--bg)] px-3 py-2.5 text-center transition-colors hover:bg-[var(--surface-2)] cursor-pointer disabled:opacity-50 ${btn.cls}`}
              >
                <div className="text-xs font-semibold">{btn.label}</div>
                <div className="text-[11px] opacity-80 font-time tabular">
                  {currentPuzzle.srs?.preview_intervals?.[btn.key] || '1d'}
                </div>
              </button>
            ))}
          </div>
        </Card>
      )}

      {/* Completion State */}
      {phase === 'done' && (
        <Card>
          <EmptyState
            icon={<CheckCircle2 className="h-6 w-6 text-[var(--ok)]" />}
            title="Daily Warmup Complete"
            description={`Completed ${factsCompleted} math facts and reviewed ${puzzlesRated} SM-2 puzzles in ${formatMMSS(
              (bundle?.duration_seconds || 600) - secondsLeft
            )}.`}
            action={
              <Button variant="primary" size="md" onClick={loadWarmup}>
                <Sparkles className="h-4 w-4" />
                Load Fresh Round
              </Button>
            }
          />
        </Card>
      )}
    </div>
  );
};
