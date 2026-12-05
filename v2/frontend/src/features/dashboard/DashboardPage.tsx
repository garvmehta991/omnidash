import React, { useCallback, useEffect, useState } from 'react';
import {
  CheckSquare,
  Clock,
  Edit3,
  Mail,
  Sparkles,
  Target,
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

export const DashboardPage: React.FC = () => {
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

  return (
    <div className="mx-auto max-w-[1600px] px-4 sm:px-6 py-6 space-y-6">
      {/* Top Overview Hero */}
      <div className="grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_auto] gap-4 items-stretch">
        <Card className="flex flex-col justify-between gap-4">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <h1 className="text-2xl font-semibold tracking-tight text-[var(--text)]">
                {greeting}
                {config.display_name ? `, ${config.display_name}` : ''}
              </h1>
              <p className="mt-1 text-sm text-[var(--text-dim)]">
                {dateText}
                {config.batch ? ` · ${config.batch}` : ''}
                {config.target_role ? ` · ${config.target_role}` : ''}
              </p>
            </div>

            <div className="flex items-center gap-3">
              <div className="inline-flex items-center gap-2 rounded-full bg-[var(--bg)] border border-[var(--line)] px-3.5 py-1.5 text-sm font-mono tabular text-[var(--text)]">
                <Clock className="h-3.5 w-3.5 text-[var(--sec-text-accent)]" />
                {clockText} <span className="text-xs text-[var(--text-dim)]">IST</span>
              </div>
              {gamification && (
                <div className="inline-flex items-center gap-1.5 rounded-full bg-[var(--sec-soft)] px-3.5 py-1.5 text-xs font-medium text-[var(--sec-text-accent)]">
                  <Sparkles className="h-3.5 w-3.5" />
                  <span>Lvl {gamification.level}</span>
                  <span className="font-mono tabular">· {gamification.xp_total} XP</span>
                </div>
              )}
            </div>
          </div>

          {quote?.text && (
            <div className="rounded-xl bg-[var(--bg)] border border-[var(--line)] px-4 py-2.5 text-xs text-[var(--text-muted)] flex flex-wrap items-center justify-between gap-2">
              <span className="italic">“{quote.text}”</span>
              <span className="text-[var(--text-dim)]">— {quote.author}</span>
            </div>
          )}
        </Card>

        {/* Target Countdown Card */}
        <Card className="flex flex-col justify-between gap-3 min-w-[290px]">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-xs font-medium text-[var(--sec-text-accent)]">
              <Target className="h-4 w-4" />
              <span className="truncate max-w-[220px]" title={targetTitle}>
                {targetTitle}
              </span>
            </div>
            <button
              type="button"
              onClick={() => {
                setEditTargetTitle(targetTitle);
                setEditTargetDate(targetDateRaw);
                setTargetModalOpen(true);
              }}
              className="rounded-full p-1 text-[var(--text-dim)] hover:bg-[var(--surface-2)] hover:text-[var(--text)] cursor-pointer"
              aria-label="Edit target milestone"
            >
              <Edit3 className="h-3.5 w-3.5" />
            </button>
          </div>

          <div className="grid grid-cols-4 gap-2 text-center">
            {[
              { label: 'Days', val: countdown.days },
              { label: 'Hrs', val: countdown.hours },
              { label: 'Min', val: countdown.mins },
              { label: 'Sec', val: countdown.secs },
            ].map((cell) => (
              <div
                key={cell.label}
                className="rounded-xl bg-[var(--bg)] border border-[var(--line)] py-2 px-2"
              >
                <div className="text-lg font-semibold font-mono tabular text-[var(--text)]">
                  {cell.val}
                </div>
                <div className="text-[10px] uppercase tracking-wider text-[var(--text-dim)]">
                  {cell.label}
                </div>
              </div>
            ))}
          </div>
        </Card>
      </div>

      {/* Main Workspace: Timetable + Side Workspace */}
      <div className="grid grid-cols-1 xl:grid-cols-[minmax(0,1fr)_420px] gap-6 items-start">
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
            <label className="mb-1.5 block text-xs font-medium text-[var(--text-muted)]">
              Milestone Title
            </label>
            <Input
              value={editTargetTitle}
              onChange={(e) => setEditTargetTitle(e.target.value)}
              required
            />
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-medium text-[var(--text-muted)]">
              Target Date / ISO Timestamp
            </label>
            <Input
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
