import React, { useCallback, useEffect, useMemo, useState } from 'react';
import katex from 'katex';
import { Check, ChevronDown, ChevronUp, Puzzle, Sparkles } from 'lucide-react';
import { apiFetch, emitRitualUpdated, loadLocalVendorScript } from '../../lib/api';
import { GamificationSnapshot } from '../../lib/types';
import { Badge, Button, Card, EmptyState, Input, Select } from '../../components/ui/Primitives';
import { useToast } from '../../components/ui/Toast';

interface QuantPuzzle {
  id: string;
  title: string;
  category: string;
  difficulty: string;
  source?: string;
  question: string;
  hint?: string;
  solution?: string;
  mastered?: boolean;
}

declare global {
  interface Window {
    DOMPurify?: {
      sanitize: (dirty: string, cfg?: Record<string, unknown>) => string;
    };
  }
}

function renderMathText(raw: string, purifyReady: boolean): string {
  const escaped = raw
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');
  const rendered = escaped
    .replace(/\$\$([\s\S]+?)\$\$/g, (_, expr: string) => {
      try {
        return katex.renderToString(expr, { displayMode: true, throwOnError: false });
      } catch {
        return expr;
      }
    })
    .replace(/\$([^$\n]+?)\$/g, (_, expr: string) => {
      try {
        return katex.renderToString(expr, { displayMode: false, throwOnError: false });
      } catch {
        return expr;
      }
    })
    .replace(/\n/g, '<br />');

  if (purifyReady && window.DOMPurify) {
    return window.DOMPurify.sanitize(rendered);
  }
  return rendered;
}

interface QuantPuzzlesPanelProps {
  onGamificationUpdate: (snap: GamificationSnapshot | null) => void;
}

export const QuantPuzzlesPanel: React.FC<QuantPuzzlesPanelProps> = ({
  onGamificationUpdate,
}) => {
  const { showToast } = useToast();
  const [puzzles, setPuzzles] = useState<QuantPuzzle[]>([]);
  const [dailyPuzzle, setDailyPuzzle] = useState<QuantPuzzle | null>(null);
  const [selectedId, setSelectedId] = useState('');
  const [search, setSearch] = useState('');
  const [difficulty, setDifficulty] = useState('all');
  const [showHint, setShowHint] = useState(false);
  const [showSolution, setShowSolution] = useState(false);
  const [purifyReady, setPurifyReady] = useState(() => Boolean(window.DOMPurify));

  const loadPuzzles = useCallback(async () => {
    try {
      const [listRes, dailyRes] = await Promise.all([
        apiFetch<{ puzzles?: QuantPuzzle[] }>('/api/v2/puzzles'),
        apiFetch<{ puzzle?: QuantPuzzle | null }>('/api/v2/puzzles/daily'),
      ]);
      const list = listRes.puzzles || [];
      setPuzzles(list);
      setDailyPuzzle(dailyRes.puzzle || null);
      if (!selectedId) {
        setSelectedId(dailyRes.puzzle?.id || list[0]?.id || '');
      }
    } catch {
      // ignore
    }
  }, [selectedId]);

  useEffect(() => {
    loadPuzzles();
    loadLocalVendorScript('/vendor/dompurify.min.js', () => Boolean(window.DOMPurify))
      .then(() => setPurifyReady(true))
      .catch(() => undefined);
  }, [loadPuzzles]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return puzzles.filter((p) => {
      if (difficulty !== 'all' && p.difficulty.toLowerCase() !== difficulty) return false;
      if (!q) return true;
      return (
        p.title.toLowerCase().includes(q) ||
        p.category.toLowerCase().includes(q) ||
        p.question.toLowerCase().includes(q)
      );
    });
  }, [difficulty, puzzles, search]);

  const selected = useMemo(
    () => puzzles.find((p) => p.id === selectedId) || dailyPuzzle || filtered[0] || null,
    [dailyPuzzle, filtered, puzzles, selectedId]
  );

  const toggleMastered = async (p: QuantPuzzle) => {
    const nextMastered = !p.mastered;
    try {
      const res = await apiFetch<{
        xp_awarded?: number;
        ritual_updated?: boolean;
        gamification?: GamificationSnapshot;
      }>(`/api/v2/puzzles/${encodeURIComponent(p.id)}/master`, {
        method: 'POST',
        body: JSON.stringify({ mastered: nextMastered, title: p.title }),
      });
      setPuzzles((prev) =>
        prev.map((item) => (item.id === p.id ? { ...item, mastered: nextMastered } : item))
      );
      if (dailyPuzzle?.id === p.id) {
        setDailyPuzzle({ ...dailyPuzzle, mastered: nextMastered });
      }
      if (res.gamification) onGamificationUpdate(res.gamification);
      if (res.ritual_updated) emitRitualUpdated();
      showToast(
        nextMastered
          ? `Marked mastered (+${res.xp_awarded || 0} XP)`
          : 'Unmarked mastered',
        nextMastered ? 'success' : 'info'
      );
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Update failed', 'error');
    }
  };

  const masteredCount = puzzles.filter((p) => p.mastered).length;

  return (
    <div className="grid grid-cols-1 lg:grid-cols-[340px_minmax(0,1fr)] gap-6 items-start">
      {/* Puzzle List */}
      <Card className="space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-[var(--text)]">Quant Bank</h3>
          <Badge tone="success">
            {masteredCount}/{puzzles.length} solved
          </Badge>
        </div>

        <Input
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Filter puzzles..."
        />

        <Select value={difficulty} onChange={(e) => setDifficulty(e.target.value)}>
          <option value="all">All difficulties</option>
          <option value="easy">Easy</option>
          <option value="medium">Medium</option>
          <option value="hard">Hard</option>
        </Select>

        {dailyPuzzle && (
          <button
            type="button"
            onClick={() => {
              setSelectedId(dailyPuzzle.id);
              setShowHint(false);
              setShowSolution(false);
            }}
            className="w-full flex items-center justify-between gap-2 rounded-xl bg-[var(--sec-soft)] border border-[var(--sec-border)] px-3 py-2 text-left text-xs cursor-pointer"
          >
            <span className="flex items-center gap-1.5 font-medium text-[var(--sec-text-accent)] truncate">
              <Sparkles className="h-3.5 w-3.5 shrink-0" />
              Daily: {dailyPuzzle.title}
            </span>
          </button>
        )}

        <div className="space-y-1.5 max-h-[440px] overflow-y-auto pr-1">
          {filtered.map((p) => {
            const active = selected?.id === p.id;
            return (
              <button
                key={p.id}
                type="button"
                onClick={() => {
                  setSelectedId(p.id);
                  setShowHint(false);
                  setShowSolution(false);
                }}
                className={`w-full flex items-center justify-between gap-2 rounded-xl px-3 py-2 text-left text-xs cursor-pointer transition-colors ${
                  active
                    ? 'bg-[var(--surface-2)] border border-[var(--sec-border)] text-[var(--text)]'
                    : 'bg-[var(--bg)] border border-[var(--line)] text-[var(--text-muted)] hover:bg-[var(--surface-2)]'
                }`}
              >
                <span className="truncate font-medium">{p.title}</span>
                {p.mastered && <Check className="h-3.5 w-3.5 shrink-0 text-[var(--ok)]" />}
              </button>
            );
          })}
        </div>
      </Card>

      {/* Selected Puzzle */}
      <Card>
        {!selected ? (
          <EmptyState icon={<Puzzle className="h-5 w-5" />} title="Select a puzzle" />
        ) : (
          <div className="space-y-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h2 className="text-xl font-semibold text-[var(--text)]">{selected.title}</h2>
                <div className="mt-2 flex flex-wrap gap-2">
                  <Badge tone="primary">{selected.category}</Badge>
                  <Badge
                    tone={
                      selected.difficulty.toLowerCase() === 'hard'
                        ? 'danger'
                        : selected.difficulty.toLowerCase() === 'medium'
                          ? 'warning'
                          : 'success'
                    }
                  >
                    {selected.difficulty}
                  </Badge>
                  {selected.source && <Badge tone="neutral">{selected.source}</Badge>}
                </div>
              </div>

              <Button
                variant={selected.mastered ? 'tonal' : 'primary'}
                size="md"
                onClick={() => toggleMastered(selected)}
              >
                <Check className="h-4 w-4" />
                {selected.mastered ? 'Mastered' : 'Mark Mastered'}
              </Button>
            </div>

            <div
              className="md-prose rounded-2xl bg-[var(--bg)] border border-[var(--line)] p-5"
              dangerouslySetInnerHTML={{
                __html: renderMathText(selected.question || '', purifyReady),
              }}
            />

            {selected.hint && (
              <div className="rounded-2xl border border-[var(--line)] bg-[var(--bg)] overflow-hidden">
                <button
                  type="button"
                  onClick={() => setShowHint((v) => !v)}
                  className="w-full flex items-center justify-between px-4 py-3 text-sm font-medium text-[var(--text)] cursor-pointer hover:bg-[var(--surface)]"
                >
                  <span>Hint</span>
                  {showHint ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
                </button>
                {showHint && (
                  <div
                    className="md-prose border-t border-[var(--line)] px-4 py-3 text-sm"
                    dangerouslySetInnerHTML={{
                      __html: renderMathText(selected.hint, purifyReady),
                    }}
                  />
                )}
              </div>
            )}

            {selected.solution && (
              <div className="rounded-2xl border border-[var(--line)] bg-[var(--bg)] overflow-hidden">
                <button
                  type="button"
                  onClick={() => setShowSolution((v) => !v)}
                  className="w-full flex items-center justify-between px-4 py-3 text-sm font-medium text-[var(--text)] cursor-pointer hover:bg-[var(--surface)]"
                >
                  <span>Solution</span>
                  {showSolution ? (
                    <ChevronUp className="h-4 w-4" />
                  ) : (
                    <ChevronDown className="h-4 w-4" />
                  )}
                </button>
                {showSolution && (
                  <div
                    className="md-prose border-t border-[var(--line)] px-4 py-3 text-sm"
                    dangerouslySetInnerHTML={{
                      __html: renderMathText(selected.solution, purifyReady),
                    }}
                  />
                )}
              </div>
            )}
          </div>
        )}
      </Card>
    </div>
  );
};
