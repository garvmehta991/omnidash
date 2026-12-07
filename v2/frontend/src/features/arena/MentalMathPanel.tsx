import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Calculator, Play, RotateCcw, Square } from 'lucide-react';
import { apiFetch, emitRitualUpdated } from '../../lib/api';
import { GamificationSnapshot } from '../../lib/types';
import { Badge, Button, Card } from '../../components/ui/Primitives';
import { useToast } from '../../components/ui/Toast';

interface MathModeDef {
  id: string;
  label: string;
  universe: number;
}

const MATH_MODES: MathModeDef[] = [
  { id: 'easy', label: 'Warmup', universe: 64 },
  { id: 'tables12', label: 'Tables 12×12', universe: 121 },
  { id: 'zetamac_mul', label: 'Zetamac ×', universe: 1089 },
  { id: 'zetamac_div', label: 'Zetamac ÷', universe: 1089 },
  { id: 'zetamac_add', label: 'Zetamac +', universe: 9801 },
  { id: 'zetamac_sub', label: 'Zetamac −', universe: 9801 },
];

interface MathProblem {
  num1: number;
  num2: number;
  op: string;
  answer: number;
  key: string;
}

interface MathModeState {
  lap?: number;
  mastered?: Record<string, unknown>;
  struggled?: Record<string, unknown>;
  lapHistory?: unknown[];
}

interface MathMasteryPayload {
  activeMode?: string;
  modes?: Record<string, MathModeState>;
}

function generateProblem(mode: string): MathProblem {
  let n1 = 2;
  let n2 = 2;
  let op = '×';
  let ans = 4;

  if (mode === 'easy') {
    op = Math.random() < 0.5 ? '+' : '×';
    if (op === '+') {
      n1 = Math.floor(Math.random() * 20) + 2;
      n2 = Math.floor(Math.random() * 20) + 2;
      ans = n1 + n2;
    } else {
      n1 = Math.floor(Math.random() * 8) + 2;
      n2 = Math.floor(Math.random() * 8) + 2;
      ans = n1 * n2;
    }
  } else if (mode === 'tables12') {
    n1 = Math.floor(Math.random() * 11) + 2;
    n2 = Math.floor(Math.random() * 11) + 2;
    op = '×';
    ans = n1 * n2;
  } else if (mode === 'zetamac_mul') {
    n1 = Math.floor(Math.random() * 90) + 10;
    n2 = Math.floor(Math.random() * 10) + 2;
    op = '×';
    ans = n1 * n2;
  } else if (mode === 'zetamac_div') {
    n2 = Math.floor(Math.random() * 10) + 2;
    ans = Math.floor(Math.random() * 90) + 10;
    n1 = ans * n2;
    op = '÷';
  } else if (mode === 'zetamac_add') {
    n1 = Math.floor(Math.random() * 90) + 10;
    n2 = Math.floor(Math.random() * 90) + 10;
    op = '+';
    ans = n1 + n2;
  } else {
    const a = Math.floor(Math.random() * 90) + 10;
    const b = Math.floor(Math.random() * 90) + 10;
    n1 = Math.max(a, b);
    n2 = Math.min(a, b);
    op = '−';
    ans = n1 - n2;
  }

  return { num1: n1, num2: n2, op, answer: ans, key: `${n1}${op}${n2}` };
}

interface MentalMathPanelProps {
  onGamificationUpdate: (snap: GamificationSnapshot | null) => void;
}

export const MentalMathPanel: React.FC<MentalMathPanelProps> = ({
  onGamificationUpdate,
}) => {
  const { showToast } = useToast();
  const [mode, setMode] = useState('easy');
  const [mastery, setMastery] = useState<MathMasteryPayload | null>(null);
  const [universeSizes, setUniverseSizes] = useState<Record<string, number>>({});
  const [active, setActive] = useState(false);
  const [timeLeft, setTimeLeft] = useState(120);
  const [score, setScore] = useState(0);
  const [problem, setProblem] = useState<MathProblem>(() => generateProblem('easy'));
  const [answerInput, setAnswerInput] = useState('');
  const [problemStartMs, setProblemStartMs] = useState(Date.now());
  const inputRef = useRef<HTMLInputElement>(null);

  const loadMastery = useCallback(async () => {
    try {
      const res = await apiFetch<{
        data?: MathMasteryPayload;
        universe_sizes?: Record<string, number>;
      }>('/api/v2/math/mastery');
      if (res.data) setMastery(res.data);
      if (res.universe_sizes) setUniverseSizes(res.universe_sizes);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    loadMastery();
  }, [loadMastery]);

  const finishDrill = useCallback(async (finalScore: number) => {
    setActive(false);
    try {
      const res = await apiFetch<{
        data?: MathMasteryPayload;
        xp_awarded?: number;
        ritual_updated?: boolean;
        gamification?: GamificationSnapshot;
      }>('/api/v2/math/mastery', {
        method: 'POST',
        body: JSON.stringify({
          activeMode: mode,
          completed_drill: true,
          modes: mastery?.modes || {},
        }),
      });
      if (res.data) setMastery(res.data);
      if (res.gamification) onGamificationUpdate(res.gamification);
      if (res.ritual_updated) emitRitualUpdated();
      showToast(`Sprint complete! Score: ${finalScore} (+${res.xp_awarded || 0} XP)`, 'success');
    } catch {
      showToast(`Sprint complete! Score: ${finalScore}`, 'info');
    }
  }, [mastery, mode, onGamificationUpdate, showToast]);

  useEffect(() => {
    if (!active) return;
    if (timeLeft <= 0) {
      finishDrill(score);
      return;
    }
    const id = window.setTimeout(() => setTimeLeft((t) => t - 1), 1000);
    return () => window.clearTimeout(id);
  }, [active, finishDrill, score, timeLeft]);

  const startSprint = () => {
    setScore(0);
    setTimeLeft(120);
    setProblem(generateProblem(mode));
    setProblemStartMs(Date.now());
    setAnswerInput('');
    setActive(true);
    window.setTimeout(() => inputRef.current?.focus(), 20);
  };

  const handleAnswerChange = async (val: string) => {
    setAnswerInput(val);
    const parsed = Number.parseInt(val.trim(), 10);
    if (!active || Number.isNaN(parsed) || parsed !== problem.answer) return;

    const elapsedSec = (Date.now() - problemStartMs) / 1000;
    const nextScore = score + 1;
    setScore(nextScore);
    setProblem(generateProblem(mode));
    setProblemStartMs(Date.now());
    setAnswerInput('');

    // Save incremental mastery
    const existingMode = mastery?.modes?.[mode] || {
      lap: 1,
      mastered: {},
      struggled: {},
      lapHistory: [],
    };
    const nextMastered = {
      ...(existingMode.mastered || {}),
      [problem.key]: { time: Math.round(elapsedSec * 100) / 100 },
    };
    const nextStruggled = { ...(existingMode.struggled || {}) } as Record<string, number | Record<string, unknown>>;
    if (elapsedSec >= 3.5) {
      const prev = nextStruggled[problem.key];
      const prevCount =
        typeof prev === 'number'
          ? prev
          : typeof prev === 'object' && prev !== null && 'count' in prev
            ? Number(prev.count || 0)
            : 0;
      nextStruggled[problem.key] = {
        count: prevCount + 1,
        time: Math.round(elapsedSec * 100) / 100,
      };
    }
    try {
      const res = await apiFetch<{
        data?: MathMasteryPayload;
        gamification?: GamificationSnapshot;
        ritual_updated?: boolean;
      }>('/api/v2/math/mastery', {
        method: 'POST',
        body: JSON.stringify({
          activeMode: mode,
          modes: {
            [mode]: {
              ...existingMode,
              mastered: nextMastered,
              struggled: nextStruggled,
            },
          },
        }),
      });
      if (res.data) setMastery(res.data);
      if (res.gamification) onGamificationUpdate(res.gamification);
      if (res.ritual_updated) emitRitualUpdated();
    } catch {
      // ignore background mastery save failure
    }
  };

  const handleResetLap = async () => {
    try {
      const res = await apiFetch<{ data?: MathMasteryPayload; message?: string }>(
        '/api/v2/math/mastery/reset',
        {
          method: 'POST',
          body: JSON.stringify({ mode, force: true }),
        }
      );
      if (res.data) setMastery(res.data);
      showToast(res.message || 'Lap reset', 'info');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Reset failed', 'error');
    }
  };

  const currentModeState = mastery?.modes?.[mode];
  const masteredCount = Object.keys(currentModeState?.mastered || {}).length;
  const totalUniverse =
    universeSizes[mode] || MATH_MODES.find((m) => m.id === mode)?.universe || 100;
  const masteryPct = Math.min(100, Math.round((masteredCount / totalUniverse) * 100));

  return (
    <div className="space-y-6">
      {/* Mode Chips */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-2">
          {MATH_MODES.map((m) => (
            <button
              key={m.id}
              type="button"
              onClick={() => {
                setActive(false);
                setMode(m.id);
                setProblem(generateProblem(m.id));
                setAnswerInput('');
              }}
              className={`rounded-full px-3.5 py-1.5 text-xs font-medium cursor-pointer transition-colors ${
                mode === m.id
                  ? 'bg-[var(--sec-accent)] text-[var(--sec-on-accent)]'
                  : 'bg-[var(--surface)] border border-[var(--line-hi)] text-[var(--text-muted)] hover:text-[var(--text)]'
              }`}
            >
              {m.label}
            </button>
          ))}
        </div>

        <Button variant="ghost" size="sm" onClick={handleResetLap}>
          <RotateCcw className="h-3.5 w-3.5" />
          Reset Lap
        </Button>
      </div>

      {/* Sprint Card */}
      <Card className="mx-auto max-w-2xl py-8 space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Badge tone="primary">Lap {currentModeState?.lap ?? 1}</Badge>
            <Badge tone="success">
              {masteredCount} / {totalUniverse} mastered ({masteryPct}%)
            </Badge>
          </div>
          <div className="flex items-center gap-3 font-time tabular text-sm">
            <span className="text-[var(--text-dim)]">
              Score: <strong className="text-[var(--text)]">{score}</strong>
            </span>
            <span className={timeLeft <= 15 && active ? 'text-[var(--danger)] font-semibold' : 'text-[var(--sec-text-accent)]'}>
              {timeLeft}s
            </span>
          </div>
        </div>

        <div className="h-1.5 w-full rounded-full bg-[var(--bg)] overflow-hidden">
          <div
            className="h-full rounded-full bg-[var(--ok)] transition-all duration-300"
            style={{ width: `${masteryPct}%` }}
          />
        </div>

        {active ? (
          <div className="flex flex-col items-center gap-5 py-4">
            <div className="text-5xl sm:text-6xl font-semibold font-time tabular text-[var(--text)]">
              {problem.num1} {problem.op} {problem.num2}
            </div>
            <input
              ref={inputRef}
              type="text"
              inputMode="numeric"
              value={answerInput}
              onChange={(e) => handleAnswerChange(e.target.value)}
              placeholder="="
              className="w-44 rounded-2xl bg-[var(--bg)] border-2 border-[var(--sec-border)] px-4 py-3 text-center text-3xl font-time tabular text-[var(--text)] focus:border-[var(--sec-text-accent)] focus:outline-none"
            />
            <Button variant="danger" size="sm" onClick={() => finishDrill(score)}>
              <Square className="h-3.5 w-3.5" /> End Sprint
            </Button>
          </div>
        ) : (
          <div className="flex flex-col items-center gap-4 py-6 text-center">
            <div className="rounded-full bg-[var(--sec-soft)] p-4 text-[var(--sec-text-accent)]">
              <Calculator className="h-7 w-7" />
            </div>
            <div>
              <h3 className="text-lg font-semibold text-[var(--text)]">120-Second Arithmetic Sprint</h3>
              <p className="mt-1 text-xs text-[var(--text-dim)]">
                Type answers directly — correct solutions auto-advance immediately.
              </p>
            </div>
            <Button variant="primary" size="lg" onClick={startSprint}>
              <Play className="h-4 w-4" /> Start Sprint
            </Button>
          </div>
        )}
      </Card>
    </div>
  );
};
