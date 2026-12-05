import React from 'react';
import { Check, Flame } from 'lucide-react';
import { Modal } from '../ui/Modal';
import { RitualCommitments, RitualData } from '../../lib/types';

const RITUAL_ITEMS: Array<{ id: keyof RitualCommitments; label: string; hint: string }> = [
  { id: 'math', label: 'Mental Math Sprint', hint: 'Zetamac arithmetic practice' },
  { id: 'prob', label: 'Quant & Probability Puzzle', hint: 'Solve or review a daily puzzle' },
  { id: 'cp', label: 'Competitive Programming', hint: 'Daily Codeforces or LeetCode problem' },
  { id: 'course', label: 'Course Revision / Study', hint: 'Logged focus block or lecture prep' },
];

interface RitualModalProps {
  isOpen: boolean;
  onClose: () => void;
  ritualData: RitualData | null;
  togglingItem: string | null;
  onToggleItem: (item: keyof RitualCommitments) => void;
}

export const RitualModal: React.FC<RitualModalProps> = ({
  isOpen,
  onClose,
  ritualData,
  togglingItem,
  onToggleItem,
}) => {
  const count = RITUAL_ITEMS.filter((item) =>
    Boolean(ritualData?.commitments?.[item.id])
  ).length;
  const pct = Math.round((count / RITUAL_ITEMS.length) * 100);

  return (
    <Modal
      isOpen={isOpen}
      onClose={onClose}
      title="Daily Commitments"
      subtitle={`${count} of 4 completed today`}
      maxWidthClass="max-w-md"
      footer={
        <div className="w-full flex items-center justify-between text-xs text-[var(--text-dim)]">
          <span className="inline-flex items-center gap-1.5 text-[var(--warn)] font-medium">
            <Flame className="h-3.5 w-3.5" />
            {ritualData?.streak ?? 0} day streak
          </span>
          <span className="font-mono">Press r to toggle</span>
        </div>
      }
    >
      <div className="mb-4 h-2 w-full rounded-full bg-[var(--surface)] overflow-hidden">
        <div
          className="h-full rounded-full bg-[var(--sec-accent)] transition-all duration-300"
          style={{ width: `${pct}%` }}
        />
      </div>

      <div className="flex flex-col gap-2.5">
        {RITUAL_ITEMS.map((item) => {
          const done = Boolean(ritualData?.commitments?.[item.id]);
          const busy = togglingItem === item.id;
          return (
            <button
              key={item.id}
              type="button"
              disabled={busy}
              onClick={() => onToggleItem(item.id)}
              className={`w-full flex items-center gap-3 rounded-2xl border px-4 py-3 text-left transition-colors cursor-pointer ${
                done
                  ? 'bg-[var(--ok-soft)] border-[var(--ok)]/40'
                  : 'bg-[var(--surface)] border-[var(--line-hi)] hover:bg-[var(--surface-3)]'
              }`}
            >
              <span
                className={`flex h-5 w-5 items-center justify-center rounded-md border shrink-0 transition-colors ${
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
                <div className="text-xs text-[var(--text-dim)]">{item.hint}</div>
              </div>
            </button>
          );
        })}
      </div>
    </Modal>
  );
};
