import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  BookOpen,
  Flag,
  Link2,
  Pause,
  Play,
  Plus,
  RotateCcw,
  Save,
  Trash2,
  X,
} from 'lucide-react';
import { globalTimer, TimerMode, TimerState } from '../../core/timer_lock';
import { keyRegistry } from '../../core/keyregistry';
import { apiFetch, emitRitualUpdated, emitSessionSaved } from '../../lib/api';
import { CourseMap, GamificationSnapshot } from '../../lib/types';
import { Modal } from '../../components/ui/Modal';
import { Badge, Button, Card, EmptyState, Input, Select } from '../../components/ui/Primitives';
import { useToast } from '../../components/ui/Toast';

type HistoryPeriod = 'day' | 'week' | 'month';

interface TimerSessionItem {
  id: string;
  label?: string;
  duration_ms?: number;
  duration_minutes?: number;
  timestamp?: number;
  mode?: string;
  course_code?: string | null;
  xp_awarded?: number;
}

interface TimerLap {
  idx: number;
  elapsed_ms: number;
  formatted: string;
}

const PRESETS = [
  { id: '15m', label: '15m', secs: 15 * 60 },
  { id: '25m', label: '25m', secs: 25 * 60 },
  { id: '45m', label: '45m', secs: 45 * 60 },
  { id: '60m', label: '60m', secs: 60 * 60 },
];

function formatClock(seconds: number): string {
  const safe = Math.max(0, Math.floor(seconds));
  const h = Math.floor(safe / 3600);
  const m = Math.floor((safe % 3600) / 60);
  const s = safe % 60;
  if (h > 0) {
    return `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
  }
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

interface FocusClockPanelProps {
  courses: CourseMap;
  zenMode: boolean;
  onGamificationUpdate: (snap: GamificationSnapshot | null) => void;
}

export const FocusClockPanel: React.FC<FocusClockPanelProps> = ({
  courses,
  zenMode,
  onGamificationUpdate,
}) => {
  const { showToast } = useToast();
  const [timerState, setTimerState] = useState<TimerState>(() => globalTimer.getState());
  const [studyMode, setStudyMode] = useState<'pomodoro' | 'stopwatch' | 'class_study'>(() =>
    globalTimer.getState().mode === 'stopwatch' ? 'stopwatch' : 'pomodoro'
  );
  const [selectedCourse, setSelectedCourse] = useState<string>(
    () => Object.keys(courses)[0] || ''
  );
  const [laps, setLaps] = useState<TimerLap[]>([]);
  const [period, setPeriod] = useState<HistoryPeriod>('day');
  const [sessions, setSessions] = useState<TimerSessionItem[]>([]);
  const [saving, setSaving] = useState(false);
  const [completeLinkedTask, setCompleteLinkedTask] = useState(false);

  const [customOpen, setCustomOpen] = useState(false);
  const [customMins, setCustomMins] = useState('30');

  useEffect(() => {
    const unsub = globalTimer.subscribe((st) => setTimerState(st));
    return () => unsub();
  }, []);

  useEffect(() => {
    if (!selectedCourse && Object.keys(courses).length > 0) {
      setSelectedCourse(Object.keys(courses)[0]);
    }
  }, [courses, selectedCourse]);

  const fetchSessions = useCallback(async (p: HistoryPeriod) => {
    try {
      const res = await apiFetch<{ sessions?: TimerSessionItem[] }>(
        `/api/v2/timer/sessions?period=${encodeURIComponent(p)}`
      );
      setSessions(Array.isArray(res.sessions) ? res.sessions : []);
    } catch {
      // ignore initial error
    }
  }, []);

  useEffect(() => {
    fetchSessions(period);
  }, [period, fetchSessions]);

  useEffect(() => {
    keyRegistry.register({
      id: 'arena-space-toggle',
      keys: [' '],
      scope: 'arena',
      description: 'Start or pause timer',
      handler: () => {
        const st = globalTimer.getState();
        if (st.isRunning) globalTimer.pause();
        else globalTimer.start();
      },
    });
    return () => keyRegistry.unregister('arena-space-toggle');
  }, []);

  const switchClockMode = (next: 'pomodoro' | 'stopwatch' | 'class_study') => {
    setStudyMode(next);
    setLaps([]);
    const targetMode: TimerMode = next === 'stopwatch' ? 'stopwatch' : 'countdown';
    if (next === 'class_study') {
      const courseName = selectedCourse ? `Class Study: ${selectedCourse}` : 'Class Study';
      globalTimer.setLabel(courseName);
      globalTimer.reset(45 * 60, 'countdown');
    } else if (next === 'stopwatch') {
      globalTimer.setLabel('Stopwatch Session');
      globalTimer.reset(0, 'stopwatch');
    } else {
      globalTimer.setLabel('Focus Session');
      globalTimer.reset(25 * 60, 'countdown');
    }
    if (targetMode === 'stopwatch' && globalTimer.getState().mode !== 'stopwatch') {
      globalTimer.reset(0, 'stopwatch');
    }
  };

  const handleRecordLap = () => {
    const ms = Math.max(1000, timerState.elapsedSeconds * 1000);
    setLaps((prev) => [
      { idx: prev.length + 1, elapsed_ms: ms, formatted: formatClock(timerState.elapsedSeconds) },
      ...prev,
    ]);
  };

  const handleSaveSession = async () => {
    const elapsedSec =
      timerState.mode === 'stopwatch'
        ? timerState.elapsedSeconds
        : timerState.elapsedSeconds > 0
          ? timerState.elapsedSeconds
          : timerState.totalSeconds - timerState.secondsRemaining;

    const durMs = Math.max(60_000, Math.round(elapsedSec * 1000));
    if (elapsedSec < 5) {
      showToast('Run the timer for at least a few seconds before saving', 'info');
      return;
    }

    setSaving(true);
    try {
      const modeVal = studyMode === 'class_study' ? 'class_study' : 'focus';
      const labelVal =
        studyMode === 'class_study' && selectedCourse
          ? `${selectedCourse} Study`
          : timerState.label || 'Focus Session';
      const resolvedCourseCode =
        studyMode === 'class_study' && selectedCourse
          ? selectedCourse
          : timerState.courseCode && courses[timerState.courseCode]
            ? timerState.courseCode
            : null;

      const res = await apiFetch<{
        xp_awarded?: number;
        ritual_updated?: boolean;
        task_completed?: boolean;
        gamification?: GamificationSnapshot;
      }>('/api/v2/timer/sessions', {
        method: 'POST',
        body: JSON.stringify({
          label: labelVal,
          duration_ms: durMs,
          mode: modeVal,
          course_code: resolvedCourseCode,
          ritual_category: studyMode === 'class_study' ? 'course' : undefined,
          task_id: timerState.taskId || null,
          complete_task: Boolean(timerState.taskId && completeLinkedTask),
          laps: laps.map((l) => ({ idx: l.idx, elapsed_ms: l.elapsed_ms })),
        }),
      });
      if (res.gamification) onGamificationUpdate(res.gamification);
      if (res.ritual_updated) emitRitualUpdated();
      emitSessionSaved();
      showToast(
        res.task_completed
          ? `Saved session (+${res.xp_awarded || 0} XP) & completed task`
          : `Saved session (+${res.xp_awarded || 0} XP)`,
        'success'
      );
      setLaps([]);
      setCompleteLinkedTask(false);
      globalTimer.clearTaskContext();
      globalTimer.reset(
        studyMode === 'stopwatch' ? 0 : timerState.totalSeconds,
        studyMode === 'stopwatch' ? 'stopwatch' : 'countdown'
      );
      await fetchSessions(period);
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to save session', 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteSession = async (id: string) => {
    try {
      await apiFetch(`/api/v2/timer/sessions/${encodeURIComponent(id)}`, {
        method: 'DELETE',
      });
      showToast('Session deleted', 'info');
      await fetchSessions(period);
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Delete failed', 'error');
    }
  };

  const applyCustomDuration = (e: React.FormEvent) => {
    e.preventDefault();
    const mins = Number.parseInt(customMins, 10);
    if (Number.isNaN(mins) || mins < 1 || mins > 240) {
      showToast('Enter between 1 and 240 minutes', 'error');
      return;
    }
    globalTimer.reset(mins * 60, 'countdown');
    setCustomOpen(false);
  };

  const totalFocusMinutes = useMemo(() => {
    const ms = sessions.reduce((acc, s) => acc + Number(s.duration_ms || 0), 0);
    return Math.round(ms / 60000);
  }, [sessions]);

  const progressPct =
    timerState.mode === 'countdown' && timerState.totalSeconds > 0
      ? Math.min(
          100,
          Math.max(
            0,
            ((timerState.totalSeconds - timerState.secondsRemaining) /
              timerState.totalSeconds) *
              100
          )
        )
      : 0;

  return (
    <div
      className={`grid gap-6 ${
        zenMode ? 'grid-cols-1 max-w-2xl mx-auto' : 'grid-cols-1 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]'
      }`}
    >
      {/* Left Clock Card */}
      <Card className="flex flex-col items-center justify-between gap-6 py-8">
        <div className="flex flex-wrap items-center justify-center gap-2">
          {[
            { id: 'pomodoro' as const, label: 'Pomodoro' },
            { id: 'stopwatch' as const, label: 'Stopwatch' },
            { id: 'class_study' as const, label: 'Class Study' },
          ].map((m) => (
            <button
              key={m.id}
              type="button"
              onClick={() => switchClockMode(m.id)}
              className={`rounded-full px-4 py-1.5 text-xs font-medium cursor-pointer transition-colors ${
                studyMode === m.id
                  ? 'bg-[var(--sec-accent)] text-[var(--sec-on-accent)]'
                  : 'bg-[var(--bg)] border border-[var(--line-hi)] text-[var(--text-muted)] hover:text-[var(--text)]'
              }`}
            >
              {m.label}
            </button>
          ))}
        </div>

        {studyMode === 'class_study' && (
          <div className="w-full max-w-xs">
            <Select
              value={selectedCourse}
              onChange={(e) => {
                setSelectedCourse(e.target.value);
                globalTimer.setLabel(`Class Study: ${e.target.value}`);
              }}
            >
              {Object.entries(courses).map(([code, info]) => (
                <option key={code} value={code}>
                  {code} — {info.name}
                </option>
              ))}
            </Select>
          </div>
        )}

        {/* Giant Crisp Clock Readout */}
        <div className="w-full max-w-md text-center space-y-4">
          {timerState.taskId && (
            <div className="mx-auto flex flex-wrap items-center justify-center gap-2 rounded-lg border border-[var(--sec-border)] bg-[var(--sec-soft)] px-3 py-1.5 text-xs">
              <span className="inline-flex items-center gap-1.5 font-medium text-[var(--sec-text-accent)] min-w-0">
                <Link2 className="h-3.5 w-3.5 shrink-0" />
                <span className="truncate max-w-[220px]">{timerState.label}</span>
              </span>
              <label className="inline-flex items-center gap-1 text-[11px] text-[var(--text-muted)] cursor-pointer select-none">
                <input
                  type="checkbox"
                  checked={completeLinkedTask}
                  onChange={(e) => setCompleteLinkedTask(e.target.checked)}
                  className="accent-[var(--sec-accent)]"
                />
                <span>Done on save</span>
              </label>
              <button
                type="button"
                onClick={() => {
                  setCompleteLinkedTask(false);
                  globalTimer.clearTaskContext();
                }}
                className="rounded p-0.5 text-[var(--text-dim)] hover:text-[var(--text)] cursor-pointer"
                title="Unlink task"
                aria-label="Unlink task"
              >
                <X className="h-3 w-3" />
              </button>
            </div>
          )}

          <div className="text-6xl sm:text-7xl font-semibold font-time tabular tracking-tight text-[var(--text)]">
            {timerState.mode === 'stopwatch'
              ? formatClock(timerState.elapsedSeconds)
              : formatClock(timerState.secondsRemaining)}
          </div>

          {timerState.mode === 'countdown' && (
            <div className="mx-auto h-1.5 w-64 rounded-full bg-[var(--bg)] overflow-hidden">
              <div
                className="h-full rounded-full bg-[var(--sec-accent)] transition-all duration-300"
                style={{ width: `${progressPct}%` }}
              />
            </div>
          )}

          {studyMode !== 'stopwatch' && (
            <div className="flex flex-wrap items-center justify-center gap-2">
              {PRESETS.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => globalTimer.reset(p.secs, 'countdown')}
                  className={`rounded-full px-3 py-1 text-xs font-time tabular cursor-pointer transition-colors ${
                    timerState.totalSeconds === p.secs
                      ? 'bg-[var(--sec-soft)] text-[var(--sec-text-accent)] border border-[var(--sec-border)]'
                      : 'bg-[var(--bg)] border border-[var(--line)] text-[var(--text-dim)] hover:text-[var(--text)]'
                  }`}
                >
                  {p.label}
                </button>
              ))}
              <button
                type="button"
                onClick={() => setCustomOpen(true)}
                className="inline-flex items-center gap-1 rounded-full bg-[var(--bg)] border border-[var(--line)] px-3 py-1 text-xs text-[var(--text-dim)] hover:text-[var(--text)] cursor-pointer"
              >
                <Plus className="h-3 w-3" />
                Custom
              </button>
            </div>
          )}
        </div>

        {/* Main Controls */}
        <div className="flex flex-wrap items-center justify-center gap-3">
          <Button
            variant="primary"
            size="lg"
            onClick={() => (timerState.isRunning ? globalTimer.pause() : globalTimer.start())}
          >
            {timerState.isRunning ? (
              <>
                <Pause className="h-4 w-4" /> Pause
              </>
            ) : (
              <>
                <Play className="h-4 w-4" /> Start
              </>
            )}
          </Button>

          {studyMode === 'stopwatch' && (
            <Button variant="tonal" size="lg" onClick={handleRecordLap}>
              <Flag className="h-4 w-4" /> Lap
            </Button>
          )}

          <Button
            variant="outlined"
            size="lg"
            onClick={handleSaveSession}
            disabled={saving}
          >
            <Save className="h-4 w-4" />
            {saving ? 'Saving…' : 'Finish & Save'}
          </Button>

          <Button
            variant="ghost"
            size="lg"
            onClick={() => {
              setLaps([]);
              globalTimer.reset(
                studyMode === 'stopwatch' ? 0 : timerState.totalSeconds,
                studyMode === 'stopwatch' ? 'stopwatch' : 'countdown'
              );
            }}
          >
            <RotateCcw className="h-4 w-4" /> Reset
          </Button>
        </div>

        {laps.length > 0 && (
          <div className="w-full max-w-md rounded-xl bg-[var(--bg)] border border-[var(--line)] p-3 space-y-1 max-h-32 overflow-y-auto">
            {laps.map((l) => (
              <div key={l.idx} className="flex justify-between text-xs font-time tabular text-[var(--text-muted)]">
                <span>Lap {l.idx}</span>
                <span>{l.formatted}</span>
              </div>
            ))}
          </div>
        )}
      </Card>

      {/* Right Session History */}
      {!zenMode && (
        <Card className="flex flex-col gap-4">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-[var(--text)]">Focus History</h2>
              <p className="text-xs font-time tabular text-[var(--text-dim)]">
                {sessions.length} sessions · {totalFocusMinutes}m total
              </p>
            </div>
            <div className="flex items-center gap-1 rounded-full bg-[var(--bg)] p-0.5 border border-[var(--line)]">
              {(['day', 'week', 'month'] as const).map((p) => (
                <button
                  key={p}
                  type="button"
                  onClick={() => setPeriod(p)}
                  className={`rounded-full px-3 py-1 text-xs capitalize cursor-pointer ${
                    period === p
                      ? 'bg-[var(--sec-soft)] text-[var(--sec-text-accent)] font-medium'
                      : 'text-[var(--text-dim)] hover:text-[var(--text)]'
                  }`}
                >
                  {p === 'day' ? 'Today' : p}
                </button>
              ))}
            </div>
          </div>

          {sessions.length === 0 ? (
            <EmptyState
              icon={<BookOpen className="h-5 w-5" />}
              title="No sessions logged"
              description="Complete a Pomodoro or Class Study session to log XP and track time."
            />
          ) : (
            <div className="space-y-2 max-h-[420px] overflow-y-auto pr-1">
              {sessions.map((s) => {
                const mins =
                  s.duration_minutes || Math.max(1, Math.round((s.duration_ms || 0) / 60000));
                return (
                  <div
                    key={s.id}
                    className="flex items-center justify-between gap-3 rounded-xl bg-[var(--bg)] border border-[var(--line)] px-3.5 py-2.5"
                  >
                    <div className="min-w-0">
                      <div className="text-sm font-medium text-[var(--text)] truncate">
                        {s.label || 'Focus Session'}
                      </div>
                      <div className="mt-1 flex flex-wrap items-center gap-1.5 text-xs">
                        <Badge tone="primary" className="font-time tabular">{mins}m</Badge>
                        {s.course_code && <Badge tone="success">{s.course_code}</Badge>}
                        {s.xp_awarded ? (
                          <span className="text-[var(--text-dim)] font-time tabular">+{s.xp_awarded} XP</span>
                        ) : null}
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleDeleteSession(s.id)}
                      className="rounded-full p-1.5 text-[var(--text-dim)] hover:bg-[var(--danger-soft)] hover:text-[var(--danger)] cursor-pointer"
                      aria-label="Delete session"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                );
              })}
            </div>
          )}
        </Card>
      )}

      {/* Custom Timer Modal */}
      <Modal
        isOpen={customOpen}
        onClose={() => setCustomOpen(false)}
        title="Custom Timer Duration"
        maxWidthClass="max-w-xs"
        footer={
          <>
            <Button variant="ghost" size="sm" onClick={() => setCustomOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" onClick={applyCustomDuration}>
              Set Timer
            </Button>
          </>
        }
      >
        <form onSubmit={applyCustomDuration}>
          <label className="mb-1.5 block text-xs font-medium text-[var(--text-muted)]">
            Minutes (1–240)
          </label>
          <Input
            type="number"
            min={1}
            max={240}
            value={customMins}
            onChange={(e) => setCustomMins(e.target.value)}
            autoFocus
          />
        </form>
      </Modal>
    </div>
  );
};
