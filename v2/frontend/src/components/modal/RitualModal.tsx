import React, { useEffect, useState } from 'react';
import { Check, Edit3, Flame, Plus, Save, SlidersHorizontal, Trash2, X } from 'lucide-react';
import { Modal } from '../ui/Modal';
import { Button, Input } from '../ui/Primitives';
import { useToast } from '../ui/Toast';
import { apiFetch } from '../../lib/api';
import { HabitItem, HabitModeSummary, RitualData } from '../../lib/types';

const FALLBACK_HABITS: HabitItem[] = [
  { id: 'math', label: 'Mental Math Sprint', hint: 'Zetamac arithmetic practice' },
  { id: 'prob', label: 'Quant & Probability Puzzle', hint: 'Solve or review a daily puzzle' },
  { id: 'cp', label: 'Competitive Programming', hint: 'Daily Codeforces or LeetCode problem' },
  { id: 'course', label: 'Course Revision / Study', hint: 'Logged focus block or lecture prep' },
];

const FALLBACK_MODES: HabitModeSummary[] = [
  { id: 'semester', name: 'Semester Mode', count: 4 },
  { id: 'contest', name: 'Contest Prep Mode', count: 4 },
  { id: 'builder', name: 'Builder / Project Mode', count: 4 },
];

interface RitualModalProps {
  isOpen: boolean;
  onClose: () => void;
  ritualData: RitualData | null;
  togglingItem: string | null;
  onToggleItem: (item: string) => void;
  onRitualDataUpdated?: (updated: RitualData | null) => void;
}

export const RitualModal: React.FC<RitualModalProps> = ({
  isOpen,
  onClose,
  ritualData,
  togglingItem,
  onToggleItem,
  onRitualDataUpdated,
}) => {
  const { showToast } = useToast();
  const [switchingMode, setSwitchingMode] = useState(false);
  const [editing, setEditing] = useState(false);
  const [draftItems, setDraftItems] = useState<HabitItem[]>([]);
  const [savingItems, setSavingItems] = useState(false);

  const habits = ritualData?.habits?.length ? ritualData.habits : FALLBACK_HABITS;
  const modes = ritualData?.modes?.length ? ritualData.modes : FALLBACK_MODES;
  const activeMode = ritualData?.active_mode || 'contest';

  useEffect(() => {
    if (!isOpen) {
      setEditing(false);
    }
  }, [isOpen]);

  const count = habits.filter((item) => Boolean(ritualData?.commitments?.[item.id])).length;
  const total = habits.length || 1;
  const pct = Math.round((count / total) * 100);

  const handleModeSwitch = async (modeId: string) => {
    if (modeId === activeMode || switchingMode) return;
    setSwitchingMode(true);
    try {
      const res = await apiFetch<{ data?: RitualData }>('/api/v2/habits/mode', {
        method: 'PUT',
        body: JSON.stringify({ mode_id: modeId }),
      });
      if (res.data) {
        onRitualDataUpdated?.(res.data);
      }
      setEditing(false);
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Could not switch mode', 'error');
    } finally {
      setSwitchingMode(false);
    }
  };

  const startEditing = () => {
    setDraftItems(habits.map((h) => ({ ...h })));
    setEditing(true);
  };

  const handleSaveCustomHabits = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = draftItems
      .map((it) => ({
        id: it.id.trim(),
        label: it.label.trim(),
        hint: it.hint.trim(),
      }))
      .filter((it) => it.label.length > 0);
    if (!cleaned.length) {
      showToast('Keep at least one daily habit', 'error');
      return;
    }
    setSavingItems(true);
    try {
      const res = await apiFetch<{ data?: RitualData }>('/api/v2/habits/items', {
        method: 'PUT',
        body: JSON.stringify({
          mode_id: activeMode,
          items: cleaned,
        }),
      });
      if (res.data) {
        onRitualDataUpdated?.(res.data);
      }
      setEditing(false);
      showToast('Updated daily habits for current mode', 'success');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to save habits', 'error');
    } finally {
      setSavingItems(false);
    }
  };

  return (
    <Modal
      isOpen={isOpen}
      onClose={onClose}
      title="Daily Habits & Focus Mode"
      subtitle={`${count} of ${habits.length} completed today · ${ritualData?.mode_name || 'Active Mode'}`}
      maxWidthClass="max-w-lg"
      footer={
        <div className="w-full flex items-center justify-between gap-2 text-xs text-[var(--text-dim)]">
          <span className="inline-flex items-center gap-1.5 text-[var(--warn)] font-medium font-time tabular">
            <Flame className="h-3.5 w-3.5" />
            {ritualData?.streak ?? 0} day streak
          </span>
          <div className="flex items-center gap-2">
            {editing ? (
              <>
                <Button variant="ghost" size="sm" onClick={() => setEditing(false)}>
                  <X className="h-3.5 w-3.5" /> Cancel
                </Button>
                <Button
                  variant="primary"
                  size="sm"
                  onClick={handleSaveCustomHabits}
                  disabled={savingItems}
                >
                  <Save className="h-3.5 w-3.5" />
                  {savingItems ? 'Saving…' : 'Save Habits'}
                </Button>
              </>
            ) : (
              <Button variant="ghost" size="sm" onClick={startEditing}>
                <SlidersHorizontal className="h-3.5 w-3.5" /> Customize
              </Button>
            )}
          </div>
        </div>
      }
    >
      {/* Mode Switcher */}
      <div className="mb-3 flex flex-wrap gap-1.5" role="tablist" aria-label="Habit focus mode">
        {modes.map((m) => {
          const isCurrent = m.id === activeMode;
          return (
            <button
              key={m.id}
              type="button"
              role="tab"
              aria-selected={isCurrent}
              disabled={switchingMode}
              onClick={() => handleModeSwitch(m.id)}
              className={`rounded-md border px-2.5 py-1 text-xs font-medium transition-colors cursor-pointer ${
                isCurrent
                  ? 'border-[var(--sec-border)] bg-[var(--sec-soft)] text-[var(--sec-text-accent)]'
                  : 'border-[var(--line)] bg-[var(--bg)] text-[var(--text-dim)] hover:text-[var(--text)]'
              }`}
            >
              {m.name}
            </button>
          );
        })}
      </div>

      {!editing ? (
        <>
          <div className="mb-4 h-2 w-full rounded-full bg-[var(--bg)] border border-[var(--line)] overflow-hidden">
            <div
              className="h-full rounded-full bg-[var(--sec-accent)] transition-all duration-300"
              style={{ width: `${pct}%` }}
            />
          </div>

          <div className="flex flex-col gap-2">
            {habits.map((item) => {
              const done = Boolean(ritualData?.commitments?.[item.id]);
              const busy = togglingItem === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  disabled={busy}
                  onClick={() => onToggleItem(item.id)}
                  className={`w-full flex items-center gap-3 rounded-md border px-3.5 py-2.5 text-left transition-colors cursor-pointer ${
                    done
                      ? 'bg-[var(--ok-soft)] border-[var(--ok)]/40'
                      : 'bg-[var(--bg)] border-[var(--line)] hover:border-[var(--line-hi)]'
                  }`}
                >
                  <span
                    className={`flex h-5 w-5 items-center justify-center rounded border shrink-0 transition-colors ${
                      done
                        ? 'bg-[var(--ok)] border-[var(--ok)] text-[#0b0c0e]'
                        : 'border-[var(--text-dim)] bg-transparent'
                    }`}
                  >
                    {done && <Check className="h-3.5 w-3.5 stroke-[3]" />}
                  </span>
                  <div className="min-w-0 flex-1">
                    <div
                      className={`text-sm font-medium ${
                        done ? 'line-through text-[var(--text-dim)]' : 'text-[var(--text)]'
                      }`}
                    >
                      {item.label}
                    </div>
                    {item.hint && (
                      <div className="text-xs text-[var(--text-dim)] truncate">{item.hint}</div>
                    )}
                  </div>
                </button>
              );
            })}
          </div>
        </>
      ) : (
        <form onSubmit={handleSaveCustomHabits} className="space-y-2.5">
          <div className="text-xs text-[var(--text-dim)] flex items-center justify-between">
            <span className="inline-flex items-center gap-1.5">
              <Edit3 className="h-3.5 w-3.5 text-[var(--sec-text-accent)]" />
              Editing {ritualData?.mode_name || activeMode}
            </span>
            <Button
              type="button"
              variant="tonal"
              size="sm"
              onClick={() =>
                setDraftItems((prev) => [
                  ...prev,
                  { id: `habit_${Date.now()}`, label: '', hint: '' },
                ])
              }
            >
              <Plus className="h-3.5 w-3.5" /> Add habit
            </Button>
          </div>
          <div className="space-y-2 max-h-[300px] overflow-y-auto pr-1">
            {draftItems.map((it, idx) => (
              <div
                key={it.id || idx}
                className="rounded-md border border-[var(--line)] bg-[var(--bg)] p-2.5 space-y-1.5"
              >
                <div className="flex items-center gap-2">
                  <Input
                    value={it.label}
                    onChange={(e) =>
                      setDraftItems((prev) =>
                        prev.map((row, rIdx) => (rIdx === idx ? { ...row, label: e.target.value } : row))
                      )
                    }
                    placeholder="Habit name"
                    required
                  />
                  <button
                    type="button"
                    onClick={() =>
                      setDraftItems((prev) => prev.filter((_, rIdx) => rIdx !== idx))
                    }
                    disabled={draftItems.length <= 1}
                    title="Remove habit"
                    className="rounded p-1.5 text-[var(--text-dim)] hover:text-[var(--danger)] disabled:opacity-40 cursor-pointer"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
                <Input
                  value={it.hint}
                  onChange={(e) =>
                    setDraftItems((prev) =>
                      prev.map((row, rIdx) => (rIdx === idx ? { ...row, hint: e.target.value } : row))
                    )
                  }
                  placeholder="Short description / hint (optional)"
                />
              </div>
            ))}
          </div>
        </form>
      )}
    </Modal>
  );
};
