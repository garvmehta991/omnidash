import React, { useCallback, useEffect, useState } from 'react';
import {
  CheckSquare,
  Clock,
  Edit3,
  Link2,
  Mail,
  Sparkles,
  Target,
  Terminal,
  Trophy,
} from 'lucide-react';
import { ApiError, apiFetch, getIstGreeting } from '../../lib/api';
import {
  ConfigData,
  ContestItem,
  CourseMap,
  DeadlineItem,
  GamificationSnapshot,
  InboxState,
  QuickNote,
  QuoteData,
} from '../../lib/types';
import { Modal } from '../../components/ui/Modal';
import { Button, Card, Input, PillTabs } from '../../components/ui/Primitives';
import { useToast } from '../../components/ui/Toast';
import { WeeklyTimetable } from '../calendar/WeeklyTimetable';
import { DeadlinesNotesCard } from './DeadlinesNotesCard';
import { InboxCard } from './InboxCard';
import { ContestsCoursesCard } from './ContestsCoursesCard';

interface SummaryResponse {
  config?: ConfigData;
  deadlines?: DeadlineItem[];
  courses?: CourseMap;
  contests?: ContestItem[];
  quote?: QuoteData;
  inbox?: InboxState;
  quick_notes?: QuickNote[];
  gamification?: GamificationSnapshot;
}

type SideTab = 'tasks' | 'inbox' | 'contests';

function formatCountdown(targetIso: string) {
  const cleaned = (targetIso || '').trim();
  const normalized = /^\d{4}-\d{2}-\d{2}$/.test(cleaned)
    ? `${cleaned}T00:00:00+05:30`
    : cleaned;
  const targetMs = new Date(normalized).getTime();
  if (Number.isNaN(targetMs)) {
    return { days: '--', hours: '--', mins: '--', secs: '--' };
  }
  const diff = Math.max(0, targetMs - Date.now());
  const days = Math.floor(diff / 86400000);
  const hours = Math.floor((diff % 86400000) / 3600000);
  const mins = Math.floor((diff % 3600000) / 60000);
  const secs = Math.floor((diff % 60000) / 1000);
  return {
    days: String(days),
    hours: String(hours).padStart(2, '0'),
    mins: String(mins).padStart(2, '0'),
    secs: String(secs).padStart(2, '0'),
  };
}

export const DashboardPage: React.FC<{
  onOpenConnections?: () => void;
}> = ({ onOpenConnections }) => {
  const { showToast } = useToast();
  const [config, setConfig] = useState<ConfigData>({});
  const [deadlines, setDeadlines] = useState<DeadlineItem[]>([]);
  const [courses, setCourses] = useState<CourseMap>({});
  const [contests, setContests] = useState<ContestItem[]>([]);
  const [quote, setQuote] = useState<QuoteData | null>(null);
  const [inbox, setInbox] = useState<InboxState>({
    connected: false,
    configured: false,
    items: [],
    count: 0,
  });
  const [quickNotes, setQuickNotes] = useState<QuickNote[]>([]);
  const [gamification, setGamification] = useState<GamificationSnapshot | null>(null);
  const [sideTab, setSideTab] = useState<SideTab>('tasks');
  const [loading, setLoading] = useState(true);

  const [clockText, setClockText] = useState('--:--:--');
  const [dateText, setDateText] = useState('');
  const [greeting, setGreeting] = useState(() => getIstGreeting());
  const [countdown, setCountdown] = useState(() =>
    formatCountdown('2027-08-01T00:00:00+05:30')
  );

  const [targetModalOpen, setTargetModalOpen] = useState(false);
  const [editTargetTitle, setEditTargetTitle] = useState('');
  const [editTargetDate, setEditTargetDate] = useState('');
  const [savingTarget, setSavingTarget] = useState(false);

  const loadSummary = useCallback(async () => {
    try {
      let res: SummaryResponse;
      try {
        res = await apiFetch<SummaryResponse>('/api/v2/dashboard/summary');
      } catch (err) {
        if (!(err instanceof ApiError) || err.status !== 404) throw err;
        const [cfgR, dlR, crsR, cntR, qR, inbR, noteR, gamR] = await Promise.all([
          apiFetch<{ config?: ConfigData }>('/api/v2/config').catch(() => ({ config: undefined })),
          apiFetch<{ deadlines?: DeadlineItem[] }>('/api/v2/deadlines').catch(() => ({ deadlines: [] })),
          apiFetch<{ courses?: CourseMap }>('/api/v2/courses').catch(() => ({ courses: {} })),
          apiFetch<{ contests?: ContestItem[] }>('/api/v2/contests').catch(() => ({ contests: [] })),
          apiFetch<{ quote?: QuoteData }>('/api/v2/quote/daily').catch(() => ({ quote: undefined })),
          apiFetch<InboxState>('/api/v2/inbox').catch(() => ({ connected: false, configured: false, items: [], count: 0 })),
          apiFetch<{ notes?: QuickNote[] }>('/api/v2/quick-notes').catch(() => ({ notes: [] })),
          apiFetch<{ gamification?: GamificationSnapshot }>('/api/v2/arena/gamification').catch(() => ({ gamification: undefined })),
        ]);
        res = {
          config: cfgR.config,
          deadlines: dlR.deadlines,
          courses: crsR.courses,
          contests: cntR.contests,
          quote: qR.quote,
          inbox: inbR,
          quick_notes: noteR.notes,
          gamification: gamR.gamification,
        };
      }
      if (res.config) setConfig(res.config);
      if (res.deadlines) setDeadlines(res.deadlines);
      if (res.courses) setCourses(res.courses);
      if (res.contests) setContests(res.contests);
      if (res.quote) setQuote(res.quote);
      if (res.inbox) setInbox(res.inbox);
      if (res.quick_notes) setQuickNotes(res.quick_notes);
      if (res.gamification) setGamification(res.gamification);
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to load dashboard', 'error');
    } finally {
      setLoading(false);
    }
  }, [showToast]);

  useEffect(() => {
    loadSummary();
  }, [loadSummary]);

  const targetDateRaw = config.intern_target_date || '2027-08-01T00:00:00+05:30';
  const targetTitle = config.intern_target_title || 'Target Milestone';

  useEffect(() => {
    const tick = () => {
      const now = new Date();
      setClockText(
        now.toLocaleTimeString('en-GB', { hour12: false, timeZone: 'Asia/Kolkata' })
      );
      setDateText(
        now.toLocaleDateString('en-US', {
          weekday: 'long',
          month: 'short',
          day: 'numeric',
          timeZone: 'Asia/Kolkata',
        })
      );
      setGreeting(getIstGreeting(now));
      setCountdown(formatCountdown(targetDateRaw));
    };
    tick();
    const id = window.setInterval(tick, 1000);
    return () => window.clearInterval(id);
  }, [targetDateRaw]);

  const handleSaveTarget = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingTarget(true);
    try {
      await apiFetch('/api/v2/config', {
        method: 'POST',
        body: JSON.stringify({
          intern_target_title: editTargetTitle.trim(),
          intern_target_date: editTargetDate.trim(),
        }),
      });
      setTargetModalOpen(false);
      showToast('Target milestone updated', 'success');
      await loadSummary();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to save target', 'error');
    } finally {
      setSavingTarget(false);
    }
  };

  const pendingCount = deadlines.filter((d) => !d.completed).length;
  const courseCount = Object.keys(courses).length;
  const formattedTargetDate = targetDateRaw.slice(0, 10);

  return (
    <div className="mx-auto max-w-[1600px] px-4 sm:px-6 py-5 space-y-5">
      {/* Top Minimalist Terminal Overview + Enlarged Reverse Counter */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-stretch">
        <Card className="lg:col-span-7 flex flex-col justify-between gap-4">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="space-y-1.5 min-w-0">
              <div className="inline-flex items-center gap-2 font-mono text-[11px] uppercase tracking-widest text-[var(--sec-text-accent)]">
                <Terminal className="h-3.5 w-3.5" />
                <span>~/dashboard</span>
                <span className="text-[var(--line-hi)]">/</span>
                <span className="text-[var(--text-dim)]">{dateText || 'IST'}</span>
              </div>
              <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight text-[var(--text)]">
                {greeting}
                {config.display_name ? `, ${config.display_name}` : ''}
              </h1>
              {(config.batch || config.target_role) && (
                <p className="text-xs font-mono text-[var(--text-dim)]">
                  {[config.batch, config.target_role].filter(Boolean).join(' · ')}
                </p>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div className="inline-flex items-center gap-2 rounded-md bg-[var(--bg)] border border-[var(--line)] px-3 py-1.5 font-mono tabular">
                <Clock className="h-3.5 w-3.5 text-[var(--sec-text-accent)]" />
                <span className="text-base font-semibold text-[var(--text)]">{clockText}</span>
                <span className="text-[11px] text-[var(--text-dim)]">IST</span>
              </div>
              {gamification && (
                <div className="inline-flex items-center gap-1.5 rounded-md bg-[var(--sec-soft)] border border-[var(--sec-border)] px-2.5 py-1.5 text-xs font-mono text-[var(--sec-text-accent)]">
                  <Sparkles className="h-3.5 w-3.5" />
                  <span>LVL {gamification.level}</span>
                  <span className="tabular text-[var(--text)]">· {gamification.xp_total} XP</span>
                </div>
              )}
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
            <div className="rounded-md bg-[var(--bg)] border border-[var(--line)] px-3 py-2">
              <div className="text-[10px] font-mono uppercase tracking-wider text-[var(--text-dim)]">
                Pending Tasks
              </div>
              <div className="mt-0.5 text-lg font-semibold font-mono tabular text-[var(--text)]">
                {pendingCount}
              </div>
            </div>
            <div className="rounded-md bg-[var(--bg)] border border-[var(--line)] px-3 py-2">
              <div className="text-[10px] font-mono uppercase tracking-wider text-[var(--text-dim)]">
                Inbox Queue
              </div>
              <div className="mt-0.5 text-lg font-semibold font-mono tabular text-[var(--text)]">
                {inbox.count}
              </div>
            </div>
            <div className="rounded-md bg-[var(--bg)] border border-[var(--line)] px-3 py-2">
              <div className="text-[10px] font-mono uppercase tracking-wider text-[var(--text-dim)]">
                Courses / Contests
              </div>
              <div className="mt-0.5 text-lg font-semibold font-mono tabular text-[var(--text)]">
                {courseCount} / {contests.length}
              </div>
            </div>
            <button
              type="button"
              onClick={onOpenConnections}
              className="rounded-md bg-[var(--bg)] border border-[var(--line)] hover:border-[var(--sec-border)] px-3 py-2 text-left transition-colors cursor-pointer group"
            >
              <div className="flex items-center justify-between text-[10px] font-mono uppercase tracking-wider text-[var(--text-dim)]">
                <span>Google Sync</span>
                <Link2 className="h-3 w-3 text-[var(--sec-text-accent)] group-hover:translate-x-0.5 transition-transform" />
              </div>
              <div className="mt-0.5 text-xs font-mono font-medium text-[var(--sec-text-accent)] truncate">
                {inbox.connected ? 'Manage Connections →' : 'Configure Connections →'}
              </div>
            </button>
          </div>

          {quote?.text && (
            <div className="rounded-md bg-[var(--bg)] border border-[var(--line)] px-3.5 py-2 text-xs text-[var(--text-muted)] flex flex-wrap items-center justify-between gap-2">
              <span className="font-mono text-[var(--sec-text-accent)] mr-1">&gt;</span>
              <span className="italic flex-1 min-w-[200px]">“{quote.text}”</span>
              <span className="text-[var(--text-dim)] shrink-0">— {quote.author}</span>
            </div>
          )}
        </Card>

        {/* Enlarged Reverse Counter Panel */}
        <Card className="lg:col-span-5 flex flex-col justify-between gap-4 border-[var(--line-hi)]">
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-2 min-w-0">
              <Target className="h-4 w-4 text-[var(--sec-text-accent)] shrink-0" />
              <div className="min-w-0">
                <div className="text-[10px] font-mono uppercase tracking-widest text-[var(--text-dim)]">
                  T-MINUS // REVERSE COUNTER
                </div>
                <div
                  className="truncate text-sm font-semibold text-[var(--text)]"
                  title={targetTitle}
                >
                  {targetTitle}
                </div>
              </div>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              <span className="hidden sm:inline font-mono text-[11px] text-[var(--text-dim)]">
                {formattedTargetDate}
              </span>
              <button
                type="button"
                onClick={() => {
                  setEditTargetTitle(targetTitle);
                  setEditTargetDate(targetDateRaw);
                  setTargetModalOpen(true);
                }}
                className="rounded-md border border-[var(--line)] bg-[var(--bg)] p-1.5 text-[var(--text-dim)] hover:border-[var(--sec-border)] hover:text-[var(--sec-text-accent)] cursor-pointer transition-colors"
                aria-label="Edit target milestone"
                title="Edit target milestone"
              >
                <Edit3 className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>

          <div className="grid grid-cols-4 gap-2.5 text-center">
            {[
              { label: 'Days', val: countdown.days, accent: true },
              { label: 'Hrs', val: countdown.hours, accent: false },
              { label: 'Min', val: countdown.mins, accent: false },
              { label: 'Sec', val: countdown.secs, accent: true },
            ].map((cell) => (
              <div
                key={cell.label}
                className="rounded-md bg-[var(--bg)] border border-[var(--line)] py-3.5 px-2 flex flex-col items-center justify-center"
              >
                <div
                  className={`text-3xl sm:text-4xl font-bold font-mono tabular leading-none tracking-tight ${
                    cell.accent ? 'text-[var(--sec-text-accent)]' : 'text-[var(--text)]'
                  }`}
                >
                  {cell.val}
                </div>
                <div className="mt-2 text-[10px] font-mono uppercase tracking-widest text-[var(--text-dim)]">
                  {cell.label}
                </div>
              </div>
            ))}
          </div>
        </Card>
      </div>

      {/* Main Workspace: Timetable + Side Workspace */}
      <div className="grid grid-cols-1 xl:grid-cols-[minmax(0,1fr)_410px] gap-5 items-start">
        <WeeklyTimetable courses={courses} />

        <Card className="flex flex-col gap-4">
          <PillTabs
            value={sideTab}
            onChange={setSideTab}
            className="w-full justify-between"
            options={[
              {
                id: 'tasks',
                label: 'Tasks',
                icon: <CheckSquare className="h-3.5 w-3.5" />,
                count: pendingCount,
              },
              {
                id: 'inbox',
                label: 'Inbox',
                icon: <Mail className="h-3.5 w-3.5" />,
                count: inbox.count,
              },
              {
                id: 'contests',
                label: 'Contests',
                icon: <Trophy className="h-3.5 w-3.5" />,
                count: contests.length,
              },
            ]}
          />

          {loading ? (
            <div className="py-12 text-center text-sm text-[var(--text-dim)]">
              Loading workspace…
            </div>
          ) : (
            <>
              {sideTab === 'tasks' && (
                <DeadlinesNotesCard
                  deadlines={deadlines}
                  quickNotes={quickNotes}
                  courses={courses}
                  onRefresh={loadSummary}
                />
              )}
              {sideTab === 'inbox' && (
                <InboxCard inbox={inbox} onRefresh={loadSummary} />
              )}
              {sideTab === 'contests' && (
                <ContestsCoursesCard
                  contests={contests}
                  courses={courses}
                  onRefresh={loadSummary}
                />
              )}
            </>
          )}
        </Card>
      </div>

      {/* Edit Target Modal */}
      <Modal
        isOpen={targetModalOpen}
        onClose={() => setTargetModalOpen(false)}
        title="Target Milestone"
        subtitle="Update your primary countdown label and date"
        maxWidthClass="max-w-md"
        footer={
          <>
            <Button variant="ghost" size="sm" onClick={() => setTargetModalOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" onClick={handleSaveTarget} disabled={savingTarget}>
              {savingTarget ? 'Saving…' : 'Save'}
            </Button>
          </>
        }
      >
        <form onSubmit={handleSaveTarget} className="space-y-4">
          <div>
            <label
              htmlFor="edit-target-title"
              className="mb-1.5 block text-xs font-medium text-[var(--text-muted)]"
            >
              Milestone Title
            </label>
            <Input
              id="edit-target-title"
              value={editTargetTitle}
              onChange={(e) => setEditTargetTitle(e.target.value)}
              required
            />
          </div>
          <div>
            <label
              htmlFor="edit-target-date"
              className="mb-1.5 block text-xs font-medium text-[var(--text-muted)]"
            >
              Target Date / ISO Timestamp
            </label>
            <Input
              id="edit-target-date"
              value={editTargetDate}
              onChange={(e) => setEditTargetDate(e.target.value)}
              placeholder="2027-08-01T00:00:00+05:30"
              required
            />
          </div>
        </form>
      </Modal>
    </div>
  );
};
