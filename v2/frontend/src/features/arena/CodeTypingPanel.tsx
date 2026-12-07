import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Keyboard, RotateCcw, Trash2 } from 'lucide-react';
import { apiFetch, emitRitualUpdated } from '../../lib/api';
import { GamificationSnapshot } from '../../lib/types';
import { Badge, Button, Card, EmptyState, Select } from '../../components/ui/Primitives';
import { useToast } from '../../components/ui/Toast';

interface TypingSnippet {
  id: string;
  category: string;
  categoryLabel?: string;
  title: string;
  code: string;
}

interface TypingStats {
  bestWpm: number;
  runs: number;
  totalWpmSum?: number;
  completedIds?: string[];
  snippetPbs?: Record<string, number>;
}

interface CodeTypingPanelProps {
  onGamificationUpdate: (snap: GamificationSnapshot | null) => void;
}

export const CodeTypingPanel: React.FC<CodeTypingPanelProps> = ({
  onGamificationUpdate,
}) => {
  const { showToast } = useToast();
  const [snippets, setSnippets] = useState<TypingSnippet[]>([]);
  const [stats, setStats] = useState<TypingStats>({ bestWpm: 0, runs: 0 });
  const [category, setCategory] = useState('all');
  const [selectedId, setSelectedId] = useState('');
  const [typed, setTyped] = useState('');
  const [startMs, setStartMs] = useState<number | null>(null);
  const [errors, setErrors] = useState(0);
  const [completed, setCompleted] = useState(false);
  const [wpm, setWpm] = useState(0);
  const [accuracy, setAccuracy] = useState(100);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const loadTyping = useCallback(async () => {
    try {
      const [snipRes, statRes] = await Promise.all([
        apiFetch<{ snippets?: TypingSnippet[] }>('/api/v2/typing/snippets'),
        apiFetch<{ stats?: TypingStats }>('/api/v2/typing/stats'),
      ]);
      const list = snipRes.snippets || [];
      setSnippets(list);
      if (list.length > 0 && !selectedId) {
        setSelectedId(list[0].id);
      }
      if (statRes.stats) setStats(statRes.stats);
    } catch {
      // ignore
    }
  }, [selectedId]);

  useEffect(() => {
    loadTyping();
  }, [loadTyping]);

  const categories = useMemo(() => {
    const map = new Map<string, string>();
    snippets.forEach((s) => {
      if (!map.has(s.category)) {
        map.set(
          s.category,
          s.categoryLabel ||
            s.category
              .replace(/_/g, ' ')
              .replace(/\b\w/g, (ch) => ch.toUpperCase())
        );
      }
    });
    return [{ id: 'all', label: 'All Categories' }, ...Array.from(map, ([id, label]) => ({ id, label }))];
  }, [snippets]);

  const filteredSnippets = useMemo(() => {
    if (category === 'all') return snippets;
    return snippets.filter((s) => s.category === category);
  }, [category, snippets]);

  const activeSnippet = useMemo(
    () =>
      filteredSnippets.find((s) => s.id === selectedId) ||
      filteredSnippets[0] ||
      null,
    [filteredSnippets, selectedId]
  );

  const resetAttempt = useCallback(() => {
    setTyped('');
    setStartMs(null);
    setErrors(0);
    setCompleted(false);
    setWpm(0);
    setAccuracy(100);
    window.setTimeout(() => textareaRef.current?.focus(), 20);
  }, []);

  const submitRun = async (finalWpm: number, finalAcc: number, durSec: number, errCount: number) => {
    if (!activeSnippet) return;
    try {
      const res = await apiFetch<{
        stats?: TypingStats;
        xp_awarded?: number;
        ritual_updated?: boolean;
        gamification?: GamificationSnapshot;
      }>('/api/v2/typing/stats', {
        method: 'POST',
        body: JSON.stringify({
          snippet_id: activeSnippet.id,
          wpm: finalWpm,
          accuracy: finalAcc,
          time_taken_seconds: durSec,
          error_count: errCount,
        }),
      });
      if (res.stats) setStats(res.stats);
      if (res.gamification) onGamificationUpdate(res.gamification);
      if (res.ritual_updated) emitRitualUpdated();
      showToast(`Completed at ${finalWpm} WPM (+${res.xp_awarded || 0} XP)`, 'success');
    } catch {
      showToast(`Completed at ${finalWpm} WPM`, 'info');
    }
  };

  const handleTypingChange = (val: string) => {
    if (!activeSnippet || completed) return;
    const target = activeSnippet.code;
    const started = startMs ?? Date.now();
    if (!startMs) setStartMs(started);

    let errCnt = errors;
    if (val.length > typed.length) {
      const idx = val.length - 1;
      if (val[idx] !== target[idx]) errCnt += 1;
    }
    setErrors(errCnt);
    setTyped(val);

    let correctChars = 0;
    for (let i = 0; i < val.length; i += 1) {
      if (val[i] === target[i]) correctChars += 1;
    }
    const elapsedMin = Math.max(0.01, (Date.now() - started) / 60000);
    const curWpm = Math.round(correctChars / 5 / elapsedMin);
    const totalAttempts = Math.max(1, val.length + errCnt);
    const curAcc = Math.max(0, Math.min(100, Math.round((correctChars / totalAttempts) * 100)));
    setWpm(curWpm);
    setAccuracy(curAcc);

    if (val === target) {
      setCompleted(true);
      const durSec = Math.round((Date.now() - started) / 100) / 10;
      submitRun(curWpm, curAcc, durSec, errCnt);
    }
  };

  const handleClearStats = async () => {
    try {
      const res = await apiFetch<{ stats?: TypingStats }>('/api/v2/typing/stats/clear', {
        method: 'POST',
      });
      if (res.stats) setStats(res.stats);
      showToast('Typing stats cleared', 'info');
    } catch {
      showToast('Failed to clear stats', 'error');
    }
  };

  return (
    <div className="space-y-5">
      {/* Top Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <Select
            className="w-44"
            value={category}
            onChange={(e) => {
              setCategory(e.target.value);
              resetAttempt();
            }}
          >
            {categories.map((c) => (
              <option key={c.id} value={c.id}>
                {c.label}
              </option>
            ))}
          </Select>

          <Select
            className="w-64"
            value={activeSnippet?.id || ''}
            onChange={(e) => {
              setSelectedId(e.target.value);
              resetAttempt();
            }}
          >
            {filteredSnippets.map((s) => (
              <option key={s.id} value={s.id}>
                {s.title}
              </option>
            ))}
          </Select>
        </div>

        <div className="flex items-center gap-2">
          <Badge tone="primary">Best: {Math.round(stats.bestWpm || 0)} WPM</Badge>
          <Badge tone="neutral">Runs: {stats.runs || 0}</Badge>
          <Button variant="ghost" size="sm" onClick={handleClearStats} title="Clear stats">
            <Trash2 className="h-3.5 w-3.5" />
          </Button>
        </div>
      </div>

      {/* Typing Surface */}
      {!activeSnippet ? (
        <Card>
          <EmptyState
            icon={<Keyboard className="h-5 w-5" />}
            title="No typing snippets found"
          />
        </Card>
      ) : (
        <Card className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="text-base font-semibold text-[var(--text)]">{activeSnippet.title}</h3>
              <p className="text-xs text-[var(--text-dim)]">
                {activeSnippet.categoryLabel || activeSnippet.category}
              </p>
            </div>
            <div className="flex items-center gap-3 font-time tabular text-sm">
              <span className="text-[var(--sec-text-accent)] font-semibold">{wpm} WPM</span>
              <span className="text-[var(--ok)]">{accuracy}% acc</span>
              <Button variant="tonal" size="sm" onClick={resetAttempt}>
                <RotateCcw className="h-3.5 w-3.5" />
                Restart
              </Button>
            </div>
          </div>

          <pre className="rounded-2xl bg-[var(--bg)] border border-[var(--line)] p-4 font-mono text-sm leading-relaxed overflow-x-auto whitespace-pre-wrap">
            {activeSnippet.code.split('').map((ch, idx) => {
              let cls = 'text-[var(--text-dim)]';
              if (idx < typed.length) {
                cls =
                  typed[idx] === ch
                    ? 'text-[var(--ok)]'
                    : 'bg-[var(--danger-soft)] text-[var(--danger)]';
              } else if (idx === typed.length) {
                cls = 'bg-[var(--sec-soft)] text-[var(--text)] underline';
              }
              return (
                <span key={idx} className={cls}>
                  {ch}
                </span>
              );
            })}
          </pre>

          <textarea
            ref={textareaRef}
            rows={4}
            value={typed}
            onChange={(e) => handleTypingChange(e.target.value)}
            placeholder="Start typing the snippet above..."
            spellCheck={false}
            autoCapitalize="off"
            autoCorrect="off"
            className="w-full rounded-2xl bg-[var(--bg)] border border-[var(--line-hi)] p-4 font-mono text-sm text-[var(--text)] placeholder-[var(--text-faint)] focus:border-[var(--sec-text-accent)] focus:outline-none"
          />
        </Card>
      )}
    </div>
  );
};
