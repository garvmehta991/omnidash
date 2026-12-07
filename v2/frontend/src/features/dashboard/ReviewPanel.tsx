import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  ArrowRight,
  Calendar,
  CheckCircle2,
  Clock,
  Flame,
  Play,
  RefreshCw,
  RotateCcw,
  Sparkles,
  Trophy,
} from 'lucide-react';
import { globalTimer } from '../../core/timer_lock';
import { apiFetch, getIstTodayIso } from '../../lib/api';
import { formatDueDate } from '../../lib/date';
import { ContestItem, DeadlineItem } from '../../lib/types';
import { Badge, Button, EmptyState, WorkspaceSkeleton } from '../../components/ui/Primitives';
import { useToast } from '../../components/ui/Toast';

interface HoursCourseBucket {
  key: string;
  label: string;
  course_code?: string;
  mode?: string;
  minutes: number;
  hours: number;
  sessions: number;
}

interface UnfinishedTaskItem {
  id: string;
  title: string;
  course?: string;
  due_date?: string;
  overdue?: boolean;
}

interface DigestPayload {
  week_start?: string;
  week_end?: string;
  is_sunday?: boolean;
  focus?: {
    total_hours?: number;
    total_minutes?: number;
    session_count?: number;
    active_days?: number;
  };
  ritual?: {
    completed_days?: number;
    completion_rate_pct?: number;
    current_streak?: number;
  };
  habits?: {
    active_mode?: string;
    mode_name?: string;
    streak?: number;
    completed_today?: boolean;
    count?: number;
    total?: number;
  };
  solved_problems?: {
    puzzles_reviewed_7d?: number;
    puzzles_mastered_total?: number;
    puzzles_due_now?: number;
    typing_runs?: number;
    typing_best_wpm?: number;
    cf_total_solved?: number;
    cf_recent_7d?: number;
    xp_7d?: number;
  };
  hours_by_course?: HoursCourseBucket[];
  unfinished_tasks?: UnfinishedTaskItem[];
  codeforces?: {
    handle?: string;
    rating?: number;
    total_solved?: number;
  };
  upcoming?: {
    deadlines?: DeadlineItem[];
    contests?: ContestItem[];
  };
}

interface TimerSummaryDay {
  date: string;
  minutes: number;
  sessions: number;
}

interface ReviewPanelProps {
  onRefreshDashboard?: () => Promise<void>;
}

function addDays(iso: string, offset: number): string {
  const dt = new Date(`${iso}T00:00:00+05:30`);
  dt.setUTCDate(dt.getUTCDate() + offset);
  return dt.toISOString().slice(0, 10);
}

export const ReviewPanel: React.FC<ReviewPanelProps> = ({ onRefreshDashboard }) => {
  const { showToast } = useToast();
  const [digest, setDigest] = useState<DigestPayload | null>(null);
  const [days, setDays] = useState<TimerSummaryDay[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [selectedRollover, setSelectedRollover] = useState<Record<string, boolean>>({});
  const [rollingOver, setRollingOver] = useState(false);

  const loadReview = useCallback(async () => {
    try {
      const [digestRes, timerRes] = await Promise.all([
        apiFetch<{ digest?: DigestPayload }>('/api/v2/digest/preview'),
        apiFetch<{ days?: TimerSummaryDay[] }>('/api/v2/timer/summary?range=7d'),
      ]);
      const d = digestRes.digest || null;
      setDigest(d);
      setDays(timerRes.days || []);
      const initialSelected: Record<string, boolean> = {};
      for (const task of d?.unfinished_tasks || []) {
        initialSelected[task.id] = true;
      }
      setSelectedRollover(initialSelected);
    } catch {
      // keep existing review payload
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadReview();
  }, [loadReview]);

  const handleRefresh = async () => {
    setRefreshing(true);
    try {
      await loadReview();
      await onRefreshDashboard?.();
      showToast('Weekly review refreshed', 'success');
    } finally {
      setRefreshing(false);
    }
  };

  const handleRollover = async () => {
    const ids = Object.entries(selectedRollover)
      .filter(([, checked]) => checked)
      .map(([id]) => id);
    if (ids.length === 0) {
      showToast('Select at least one unfinished task to roll over', 'error');
      return;
    }
    setRollingOver(true);
    try {
      const res = await apiFetch<{ count?: number; review?: DigestPayload }>(
        '/api/v2/digest/rollover',
        {
          method: 'POST',
          body: JSON.stringify({ deadline_ids: ids, shift_days: 7 }),
        }
      );
      if (res.review) setDigest(res.review);
      await Promise.all([loadReview(), onRefreshDashboard?.()]);
      showToast(
        `Rolled ${res.count ?? ids.length} task(s) to next week & synced calendar`,
        'success'
      );
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Rollover failed', 'error');
    } finally {
      setRollingOver(false);
    }
  };

  const handleStartTaskFocus = (dl: DeadlineItem) => {
    if (globalTimer.getState().isRunning) {
      showToast('A focus timer is already running in Arena.', 'info');
      return;
    }
    globalTimer.startTaskFocus({
      taskId: dl.id,
      title: dl.title,
      courseCode: dl.course || null,
      durationSeconds: 25 * 60,
    });
    showToast(`Started focus on "${dl.title}"`, 'success');
  };

  const maxMinutes = useMemo(
    () => Math.max(60, ...days.map((d) => Number(d.minutes || 0))),
    [days]
  );

  const courseBuckets = digest?.hours_by_course || [];
  const maxCourseMinutes = useMemo(
    () => Math.max(30, ...courseBuckets.map((b) => Number(b.minutes || 0))),
    [courseBuckets]
  );

  const todayIso = getIstTodayIso();
  const nextWeekEnd = addDays(todayIso, 7);

  const upcomingDeadlines = useMemo(
    () =>
      (digest?.upcoming?.deadlines || [])
        .filter((d) => !d.completed)
        .slice(0, 6),
    [digest]
  );
  const upcomingContests = useMemo(
    () => (digest?.upcoming?.contests || []).slice(0, 4),
    [digest]
  );
  const unfinishedTasks = useMemo(
    () => digest?.unfinished_tasks || [],
    [digest]
  );

  if (loading) {
    return <WorkspaceSkeleton label="Compiling Sunday Weekly Review…" rows={4} />;
  }

  const solved = digest?.solved_problems;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <div className="text-xs text-[var(--text-dim)] font-time tabular">
            {digest?.week_start && digest?.week_end
              ? `${digest.week_start} → ${digest.week_end}`
              : 'Rolling 7-Day Telemetry'}
          </div>
          {digest?.habits?.mode_name && (
            <Badge tone="primary">{digest.habits.mode_name}</Badge>
          )}
          {digest?.is_sunday && <Badge tone="warning">Sunday Review</Badge>}
        </div>
        <button
          type="button"
          onClick={handleRefresh}
          disabled={refreshing}
          className="inline-flex items-center gap-1 rounded-md border border-[var(--line)] bg-[var(--bg)] px-2.5 py-1 text-xs font-medium text-[var(--text-muted)] hover:text-[var(--text)] cursor-pointer"
        >
          <RefreshCw className={`h-3 w-3 ${refreshing ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      </div>

      {/* 4 Compact Summary Metrics */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
        <div className="rounded-xl border border-[var(--line)] bg-[var(--surface-2)] shadow-[var(--shadow-tile)] p-3">
          <div className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wider text-[var(--text-dim)]">
            <Clock className="h-3 w-3 text-[var(--sec-text-accent)]" />
            Focus 7d
          </div>
          <div className="mt-1 text-base font-semibold font-time tabular text-[var(--text)]">
            {digest?.focus?.total_hours ?? 0}h
          </div>
          <div className="text-[10px] font-time tabular text-[var(--text-dim)]">
            {digest?.focus?.session_count ?? 0} sessions · {digest?.focus?.active_days ?? 0}d active
          </div>
        </div>

        <div className="rounded-xl border border-[var(--line)] bg-[var(--surface-2)] shadow-[var(--shadow-tile)] p-3">
          <div className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wider text-[var(--text-dim)]">
            <Flame className="h-3 w-3 text-[var(--warn)]" />
            Habit Streak
          </div>
          <div className="mt-1 text-base font-semibold font-time tabular text-[var(--text)]">
            {digest?.habits?.streak ?? digest?.ritual?.current_streak ?? 0}d
          </div>
          <div className="text-[10px] font-time tabular text-[var(--text-dim)]">
            Today {digest?.habits?.count ?? 0}/{digest?.habits?.total ?? 0} ·{' '}
            {digest?.ritual?.completion_rate_pct ?? 0}% 7d
          </div>
        </div>

        <div className="rounded-xl border border-[var(--line)] bg-[var(--surface-2)] shadow-[var(--shadow-tile)] p-3">
          <div className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wider text-[var(--text-dim)]">
            <Sparkles className="h-3 w-3 text-[var(--sec-text-accent)]" />
            Problems & XP
          </div>
          <div className="mt-1 text-base font-semibold font-time tabular text-[var(--text)]">
            +{solved?.xp_7d ?? 0} XP
          </div>
          <div className="text-[10px] font-time tabular text-[var(--text-dim)]">
            {solved?.puzzles_reviewed_7d ?? 0} puzzles 7d · {solved?.puzzles_due_now ?? 0} due
          </div>
        </div>

        <div className="rounded-xl border border-[var(--line)] bg-[var(--surface-2)] shadow-[var(--shadow-tile)] p-3">
          <div className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wider text-[var(--text-dim)]">
            <Trophy className="h-3 w-3 text-[var(--ok)]" />
            CP & Typing
          </div>
          <div className="mt-1 text-base font-semibold font-time tabular text-[var(--text)]">
            {solved?.cf_total_solved ?? digest?.codeforces?.total_solved ?? 0}
          </div>
          <div className="text-[10px] font-time tabular text-[var(--text-dim)]">
            CF {digest?.codeforces?.rating || 'unrated'} · {solved?.typing_best_wpm ?? 0} WPM
          </div>
        </div>
      </div>

      {/* Hours Per Course / Project */}
      <div className="rounded-xl border border-[var(--line)] bg-[var(--surface-2)] shadow-[var(--shadow-tile)] p-3.5">
        <div className="mb-2 flex items-center justify-between text-xs">
          <span className="font-medium text-[var(--text)]">Hours by Course & Focus Track (7d)</span>
          <span className="font-time tabular text-[var(--text-dim)]">
            {courseBuckets.length} bucket{courseBuckets.length === 1 ? '' : 's'}
          </span>
        </div>
        {courseBuckets.length === 0 ? (
          <p className="text-xs text-[var(--text-dim)] py-1">
            No focus blocks logged in the last 7 days yet.
          </p>
        ) : (
          <div className="space-y-2">
            {courseBuckets.slice(0, 6).map((b) => (
              <div
                key={b.key}
                className="grid grid-cols-[minmax(120px,180px)_1fr_64px] items-center gap-2.5 text-xs"
              >
                <span className="truncate text-[var(--text-muted)]" title={b.label}>
                  {b.label}
                </span>
                <div className="h-2 rounded-full bg-[var(--surface-3)] overflow-hidden">
                  <div
                    className="h-full rounded-full bg-[var(--sec-accent)]"
                    style={{ width: `${Math.min(100, Math.round((b.minutes / maxCourseMinutes) * 100))}%` }}
                  />
                </div>
                <span className="text-right font-time tabular text-[var(--text)]">
                  {b.hours.toFixed(1)}h
                </span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* 7-Day Daily Cadence Bars */}
      <div className="rounded-xl border border-[var(--line)] bg-[var(--surface-2)] shadow-[var(--shadow-tile)] p-3.5">
        <div className="mb-2 flex items-center justify-between text-xs">
          <span className="font-medium text-[var(--text)]">7-Day Focus Cadence</span>
          <span className="font-time tabular text-[var(--text-dim)]">
            {digest?.focus?.total_minutes ?? 0} mins
          </span>
        </div>
        {days.length === 0 ? (
          <p className="text-xs text-[var(--text-dim)] py-3 text-center">No sessions logged this week.</p>
        ) : (
          <div className="grid grid-cols-7 gap-1.5 items-end h-20 pt-2">
            {days.map((d) => {
              const pct = Math.max(8, Math.round((Number(d.minutes || 0) / maxMinutes) * 100));
              const dayLabel = d.date.slice(5);
              return (
                <div
                  key={d.date}
                  className="flex flex-col items-center gap-1 h-full justify-end"
                  title={`${d.date}: ${d.minutes}m (${d.sessions} sessions)`}
                >
                  <div className="w-full flex-1 flex items-end">
                    <div
                      className={`w-full rounded-sm transition-all ${
                        d.minutes > 0 ? 'bg-[var(--sec-accent)]' : 'bg-[var(--surface-3)]'
                      }`}
                      style={{ height: `${pct}%` }}
                    />
                  </div>
                  <span className="text-[10px] font-time tabular text-[var(--text-dim)]">
                    {dayLabel}
                  </span>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Interactive Unfinished Tasks Rollover */}
      <div className="rounded-xl border border-[var(--line)] bg-[var(--surface-2)] shadow-[var(--shadow-tile)] p-3.5 space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 text-xs font-medium text-[var(--text)]">
            <RotateCcw className="h-3.5 w-3.5 text-[var(--warn)]" />
            <span>Unfinished Tasks ({unfinishedTasks.length})</span>
          </div>
          {unfinishedTasks.length > 0 && (
            <Button
              variant="primary"
              size="sm"
              onClick={handleRollover}
              disabled={rollingOver}
            >
              <ArrowRight className="h-3.5 w-3.5" />
              {rollingOver ? 'Rolling Over…' : 'Roll Over Selected (+7d)'}
            </Button>
          )}
        </div>
        {unfinishedTasks.length === 0 ? (
          <div className="flex items-center gap-2 text-xs text-[var(--ok)] py-1">
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            No overdue or due-today tasks left to roll over.
          </div>
        ) : (
          <div className="space-y-1.5 max-h-[180px] overflow-y-auto overscroll-contain pr-0.5">
            {unfinishedTasks.map((t) => (
              <label
                key={t.id}
                className="flex items-center justify-between gap-2 rounded-lg border border-[var(--line)] bg-[var(--surface-3)]/60 px-2.5 py-1.5 text-xs cursor-pointer"
              >
                <div className="flex items-center gap-2 min-w-0">
                  <input
                    type="checkbox"
                    checked={Boolean(selectedRollover[t.id])}
                    onChange={(e) =>
                      setSelectedRollover((prev) => ({
                        ...prev,
                        [t.id]: e.target.checked,
                      }))
                    }
                    className="accent-[var(--sec-accent)]"
                  />
                  <span className="truncate font-medium text-[var(--text)]">{t.title}</span>
                  {t.course && <Badge tone="primary">{t.course}</Badge>}
                </div>
                <span
                  className={`shrink-0 text-[11px] font-time tabular ${
                    t.overdue ? 'text-[var(--danger)]' : 'text-[var(--text-dim)]'
                  }`}
                >
                  {formatDueDate(t.due_date || 'Unscheduled')}
                </span>
              </label>
            ))}
          </div>
        )}
      </div>

      {/* Upcoming Week Deadlines (with Focus trigger) */}
      <div>
        <div className="mb-2 flex items-center justify-between text-xs">
          <span className="font-medium text-[var(--text)]">Next 7 Days Deadlines</span>
          <span className="font-time tabular text-[var(--text-dim)]">
            {todayIso.slice(5)} → {nextWeekEnd.slice(5)}
          </span>
        </div>
        {upcomingDeadlines.length === 0 ? (
          <EmptyState
            icon={<Calendar className="h-4 w-4" />}
            title="Clear runway"
            description="No pending deadlines in the upcoming week."
          />
        ) : (
          <div className="space-y-1.5">
            {upcomingDeadlines.map((dl) => (
              <div
                key={dl.id}
                className="flex items-center justify-between gap-2 rounded-md border border-[var(--line)] bg-[var(--bg)] px-2.5 py-2 text-xs"
              >
                <div className="min-w-0">
                  <div className="font-medium text-[var(--text)] truncate">{dl.title}</div>
                  <div className="mt-0.5 flex items-center gap-1.5 text-[11px] text-[var(--text-dim)] font-time tabular">
                    {dl.course && <Badge tone="primary">{dl.course}</Badge>}
                    <span>{formatDueDate(dl.due_date)}</span>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => handleStartTaskFocus(dl)}
                  className="shrink-0 inline-flex items-center gap-1 rounded-md border border-[var(--line)] bg-[var(--surface)] px-2 py-1 text-[11px] font-medium text-[var(--sec-text-accent)] hover:bg-[var(--surface-2)] cursor-pointer"
                  title="Start locked focus session"
                >
                  <Play className="h-3 w-3" /> Focus
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Upcoming Contests */}
      {upcomingContests.length > 0 && (
        <div>
          <div className="mb-2 text-xs font-medium text-[var(--text)]">Upcoming Contests</div>
          <div className="space-y-1.5">
            {upcomingContests.map((c, idx) => (
              <div
                key={c.id || `${c.name}-${idx}`}
                className="flex items-center justify-between gap-2 rounded-md border border-[var(--line)] bg-[var(--bg)] px-2.5 py-1.5 text-xs"
              >
                <span className="truncate text-[var(--text)]">{c.name}</span>
                <span className="shrink-0 font-time tabular text-[11px] text-[var(--text-dim)]">
                  {c.start_time_ist || c.platform}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
