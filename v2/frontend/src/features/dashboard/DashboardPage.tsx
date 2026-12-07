import React, { useCallback, useEffect, useState } from 'react';
import {
  BarChart3,
  CheckSquare,
  ChevronLeft,
  ChevronRight,
  Clock,
  Edit3,
  Mail,
  PanelRightClose,
  PanelRightOpen,
  Plus,
  Star,
  Target,
  Trash2,
  Trophy,
  X,
} from 'lucide-react';
import { ApiError, apiFetch, getIstGreeting } from '../../lib/api';
import {
  ConfigData,
  ContestItem,
  CourseMap,
  DeadlineItem,
  InboxState,
  MilestoneItem,
  QuickNote,
  QuoteData,
} from '../../lib/types';
import { Modal } from '../../components/ui/Modal';
import { Button, Card, Input, PillTabs, WorkspaceSkeleton } from '../../components/ui/Primitives';
import { useToast } from '../../components/ui/Toast';
import { WeeklyTimetable } from '../calendar/WeeklyTimetable';
import { DeadlinesNotesCard } from './DeadlinesNotesCard';
import { InboxCard } from './InboxCard';
import { ContestsCoursesCard } from './ContestsCoursesCard';
import { ReviewPanel } from './ReviewPanel';

interface SummaryResponse {
  config?: ConfigData;
  milestones?: MilestoneItem[];
  deadlines?: DeadlineItem[];
  courses?: CourseMap;
  contests?: ContestItem[];
  quote?: QuoteData;
  inbox?: InboxState;
  quick_notes?: QuickNote[];
}

type SideTab = 'tasks' | 'inbox' | 'contests' | 'review';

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
  const [milestones, setMilestones] = useState<MilestoneItem[]>([]);
  const [activeMilestoneIdx, setActiveMilestoneIdx] = useState(0);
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
  const [sideTab, setSideTab] = useState<SideTab>('tasks');
  const [sidebarOpen, setSidebarOpen] = useState<boolean>(() => {
    try {
      const saved = localStorage.getItem('omnidash_sidebar_open');
      if (saved === 'true') return true;
      if (saved === 'false') return false;
      return typeof window !== 'undefined' ? window.innerWidth >= 1280 : false;
    } catch {
      return false;
    }
  });
  const [loading, setLoading] = useState(true);
  const [timetableVersion, setTimetableVersion] = useState(0);

  const toggleSidebarTab = (tab: SideTab) => {
    setSidebarOpen((prevOpen) => {
      const nextOpen = prevOpen && sideTab === tab ? false : true;
      try {
        localStorage.setItem('omnidash_sidebar_open', String(nextOpen));
      } catch {
        // ignore
      }
      return nextOpen;
    });
    setSideTab(tab);
  };

  const setSidebarVisible = (open: boolean) => {
    setSidebarOpen(open);
    try {
      localStorage.setItem('omnidash_sidebar_open', String(open));
    } catch {
      // ignore
    }
  };

  const [clockText, setClockText] = useState('--:--:--');
  const [dateText, setDateText] = useState('');
  const [greeting, setGreeting] = useState(() => getIstGreeting());
  const [countdown, setCountdown] = useState(() =>
    formatCountdown('2027-08-01T00:00:00+05:30')
  );

  const [targetModalOpen, setTargetModalOpen] = useState(false);
  const [draftMilestones, setDraftMilestones] = useState<MilestoneItem[]>([]);
  const [savingTarget, setSavingTarget] = useState(false);

  const loadSummary = useCallback(async () => {
    try {
      let res: SummaryResponse;
      try {
        res = await apiFetch<SummaryResponse>('/api/v2/dashboard/summary');
      } catch (err) {
        if (!(err instanceof ApiError) || err.status !== 404) throw err;
        const [cfgR, dlR, crsR, cntR, qR, inbR, noteR] = await Promise.all([
          apiFetch<{ config?: ConfigData }>('/api/v2/config').catch(() => ({ config: undefined })),
          apiFetch<{ deadlines?: DeadlineItem[] }>('/api/v2/deadlines').catch(() => ({ deadlines: [] })),
          apiFetch<{ courses?: CourseMap }>('/api/v2/courses').catch(() => ({ courses: {} })),
          apiFetch<{ contests?: ContestItem[] }>('/api/v2/contests').catch(() => ({ contests: [] })),
          apiFetch<{ quote?: QuoteData }>('/api/v2/quote/daily').catch(() => ({ quote: undefined })),
          apiFetch<InboxState>('/api/v2/inbox').catch(() => ({ connected: false, configured: false, items: [], count: 0 })),
          apiFetch<{ notes?: QuickNote[] }>('/api/v2/quick-notes').catch(() => ({ notes: [] })),
        ]);
        res = {
          config: cfgR.config,
          deadlines: dlR.deadlines,
          courses: crsR.courses,
          contests: cntR.contests,
          quote: qR.quote,
          inbox: inbR,
          quick_notes: noteR.notes,
        };
      }
      if (res.config) setConfig(res.config);
      if (Array.isArray(res.milestones) && res.milestones.length > 0) {
        setMilestones(res.milestones);
        const primaryIdx = res.milestones.findIndex((m) => m.is_primary);
        setActiveMilestoneIdx(primaryIdx >= 0 ? primaryIdx : 0);
      }
      if (res.deadlines) setDeadlines(res.deadlines);
      if (res.courses) setCourses(res.courses);
      if (res.contests) setContests(res.contests);
      if (res.quote) setQuote(res.quote);
      if (res.inbox) setInbox(res.inbox);
      if (res.quick_notes) setQuickNotes(res.quick_notes);
      setTimetableVersion((v) => v + 1);
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to load dashboard', 'error');
    } finally {
      setLoading(false);
    }
  }, [showToast]);

  useEffect(() => {
    loadSummary();
    const onSessionSaved = () => {
      loadSummary();
    };
    window.addEventListener('omnidash:session-saved', onSessionSaved);
    return () => {
      window.removeEventListener('omnidash:session-saved', onSessionSaved);
    };
  }, [loadSummary]);

  const activeMilestone: MilestoneItem | null =
    milestones[activeMilestoneIdx] || milestones[0] || null;
  const targetDateRaw =
    activeMilestone?.target_date || config.intern_target_date || '2027-08-01T00:00:00+05:30';
  const targetTitle =
    activeMilestone?.title || config.intern_target_title || 'Target Milestone';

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

  const openMilestonesModal = () => {
    const list =
      milestones.length > 0
        ? milestones.map((m) => ({ ...m }))
        : [
            {
              id: 'ms-primary',
              title: targetTitle,
              target_date: targetDateRaw,
              category: 'goal',
              is_primary: true,
            },
          ];
    setDraftMilestones(list);
    setTargetModalOpen(true);
  };

  const handleSaveMilestones = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = draftMilestones
      .map((m) => ({
        ...m,
        title: m.title.trim(),
        target_date: m.target_date.trim(),
      }))
      .filter((m) => m.title && m.target_date);
    if (!cleaned.length) {
      showToast('Keep at least one valid milestone', 'error');
      return;
    }
    setSavingTarget(true);
    try {
      await apiFetch('/api/v2/milestones', {
        method: 'PUT',
        body: JSON.stringify({ milestones: cleaned }),
      });
      setTargetModalOpen(false);
      showToast('Milestones updated', 'success');
      await loadSummary();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to save milestones', 'error');
    } finally {
      setSavingTarget(false);
    }
  };

  const pendingCount = deadlines.filter((d) => !d.completed).length;

  return (
    <div className="mx-auto max-w-[1600px] px-4 sm:px-6 py-4 space-y-4">
      {/* Combined Overview Card: Greeting, Ticking Clock + Quote & Reverse Counter */}
      <Card className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-center">
        <div className="lg:col-span-7 flex flex-col gap-3 min-w-0">
          <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
            <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight text-[var(--text)]">
              {greeting}
              {config.display_name ? `, ${config.display_name}` : ''}
            </h1>
            <span className="font-time text-xs text-[var(--text-dim)]">
              {dateText || 'IST'}
            </span>
          </div>

          <div className="flex items-baseline gap-2.5">
            <Clock className="h-4 w-4 text-[var(--sec-text-accent)] self-center shrink-0" />
            <span className="font-time tabular text-3xl sm:text-4xl font-semibold tracking-tight text-[var(--text)] leading-none">
              {clockText}
            </span>
            <span className="font-time text-xs font-medium uppercase tracking-wider text-[var(--text-dim)]">
              IST
            </span>
          </div>

          {quote?.text && (
            <p className="text-xs sm:text-sm text-[var(--text-muted)] leading-relaxed border-l-2 border-[var(--sec-border)] pl-3">
              <span className="italic">“{quote.text}”</span>{' '}
              <span className="text-[var(--text-dim)] not-italic">— {quote.author}</span>
            </p>
          )}
        </div>

        <div className="lg:col-span-5 flex flex-col gap-3 border-t lg:border-t-0 lg:border-l border-[var(--line)] pt-4 lg:pt-0 lg:pl-6 min-w-0">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 min-w-0">
              <Target className="h-4 w-4 text-[var(--sec-text-accent)] shrink-0" />
              <div
                className="truncate text-sm font-semibold text-[var(--text)]"
                title={targetTitle}
              >
                {targetTitle}
              </div>
            </div>
            <div className="flex items-center gap-1 shrink-0">
              {milestones.length > 1 && (
                <>
                  <button
                    type="button"
                    onClick={() =>
                      setActiveMilestoneIdx((i) => (i - 1 + milestones.length) % milestones.length)
                    }
                    className="rounded-lg border border-[var(--line)] bg-[var(--surface-2)] p-1 text-[var(--text-dim)] hover:text-[var(--text)] hover:bg-[var(--surface-3)] cursor-pointer transition-colors"
                    aria-label="Previous milestone"
                    title="Previous milestone"
                  >
                    <ChevronLeft className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      setActiveMilestoneIdx((i) => (i + 1) % milestones.length)
                    }
                    className="rounded-lg border border-[var(--line)] bg-[var(--surface-2)] p-1 text-[var(--text-dim)] hover:text-[var(--text)] hover:bg-[var(--surface-3)] cursor-pointer transition-colors"
                    aria-label="Next milestone"
                    title="Next milestone"
                  >
                    <ChevronRight className="h-3.5 w-3.5" />
                  </button>
                </>
              )}
              <button
                type="button"
                onClick={openMilestonesModal}
                className="rounded-lg border border-[var(--line)] bg-[var(--surface-2)] p-1.5 text-[var(--text-dim)] hover:border-[var(--sec-border)] hover:text-[var(--sec-text-accent)] cursor-pointer transition-colors shrink-0"
                aria-label="Manage milestones"
                title="Manage milestones"
              >
                <Edit3 className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>

          <div className="grid grid-cols-4 gap-2 text-center">
            {[
              { label: 'Days', val: countdown.days, accent: true },
              { label: 'Hrs', val: countdown.hours, accent: false },
              { label: 'Min', val: countdown.mins, accent: false },
              { label: 'Sec', val: countdown.secs, accent: true },
            ].map((cell) => (
              <div
                key={cell.label}
                className="rounded-xl bg-[var(--surface-2)] border border-[var(--line)] shadow-[var(--shadow-tile)] py-3 px-2 flex flex-col items-center justify-center"
              >
                <div
                  className={`text-2xl sm:text-3xl font-bold font-time tabular leading-none tracking-tight ${
                    cell.accent ? 'text-[var(--sec-text-accent)]' : 'text-[var(--text)]'
                  }`}
                >
                  {cell.val}
                </div>
                <div className="mt-1.5 font-time text-[10px] uppercase tracking-widest text-[var(--text-dim)]">
                  {cell.label}
                </div>
              </div>
            ))}
          </div>
        </div>
      </Card>

      {/* Main Workspace: Full-width Timetable + Collapsible Terminal Sidebar */}
      <div className="flex flex-col xl:flex-row gap-4 items-stretch">
        <div className="min-w-0 flex-1">
          <WeeklyTimetable courses={courses} refreshToken={timetableVersion} />
        </div>

        {/* Collapsed Dock Rail (xl+) / Mobile Strip */}
        {!sidebarOpen && (
          <Card className="flex xl:flex-col items-center justify-between xl:justify-start gap-2 p-2 xl:w-14 shrink-0">
            <button
              type="button"
              onClick={() => setSidebarVisible(true)}
              className="hidden xl:flex h-9 w-9 items-center justify-center rounded-md text-[var(--text-dim)] hover:bg-[var(--surface-2)] hover:text-[var(--text)] transition-colors cursor-pointer"
              title="Open workspace sidebar"
              aria-label="Open workspace sidebar"
            >
              <PanelRightOpen className="h-4 w-4" />
            </button>
            <div className="flex xl:flex-col items-center gap-2 w-full justify-around xl:justify-start">
              {(
                [
                  {
                    id: 'tasks' as const,
                    label: 'Tasks',
                    icon: <CheckSquare className="h-4 w-4" />,
                    count: pendingCount,
                  },
                  {
                    id: 'inbox' as const,
                    label: 'Inbox',
                    icon: <Mail className="h-4 w-4" />,
                    count: inbox.count,
                  },
                  {
                    id: 'contests' as const,
                    label: 'Contests',
                    icon: <Trophy className="h-4 w-4" />,
                    count: contests.length,
                  },
                  {
                    id: 'review' as const,
                    label: 'Review',
                    icon: <BarChart3 className="h-4 w-4" />,
                    count: null,
                  },
                ] as const
              ).map((item) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => toggleSidebarTab(item.id)}
                  title={item.count !== null ? `${item.label} (${item.count})` : item.label}
                  className="relative flex xl:flex-col items-center justify-center gap-1.5 rounded-md border border-[var(--line)] bg-[var(--bg)] hover:border-[var(--sec-border)] hover:text-[var(--sec-text-accent)] px-3 py-2 xl:px-1.5 xl:py-2.5 xl:w-full text-xs text-[var(--text-dim)] transition-colors cursor-pointer"
                >
                  {item.icon}
                  <span className="xl:hidden font-medium">{item.label}</span>
                  {item.count !== null && (
                    <span className="font-time tabular text-[10px] font-semibold text-[var(--sec-text-accent)]">
                      {item.count}
                    </span>
                  )}
                </button>
              ))}
            </div>
          </Card>
        )}

        {/* Expanded Collapsible Workspace Sidebar (Docked on xl+, Overlay Drawer on < xl) */}
        {sidebarOpen && (
          <>
            <div
              className="fixed inset-0 z-40 bg-black/60 backdrop-blur-[1px] xl:hidden"
              onClick={() => setSidebarVisible(false)}
              aria-hidden="true"
            />
            <aside
              aria-label="Tasks, Inbox & Contests Workspace"
              className="fixed inset-y-0 right-0 z-50 w-full max-w-[430px] xl:static xl:z-auto xl:w-[420px] shrink-0 bg-[var(--bg)] border-l xl:border border-[var(--line)] xl:rounded-md p-4 flex flex-col gap-4 overflow-y-auto overscroll-contain [scrollbar-gutter:stable]"
            >
              <div className="flex items-center gap-2">
                <PillTabs
                  value={sideTab}
                  onChange={setSideTab}
                  className="flex-1 justify-between"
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
                    {
                      id: 'review',
                      label: 'Review',
                      icon: <BarChart3 className="h-3.5 w-3.5" />,
                    },
                  ]}
                />
                <button
                  type="button"
                  onClick={() => setSidebarVisible(false)}
                  className="rounded-md border border-[var(--line)] bg-[var(--bg)] p-2 text-[var(--text-dim)] hover:border-[var(--line-hi)] hover:text-[var(--text)] transition-colors cursor-pointer shrink-0"
                  title="Collapse sidebar"
                  aria-label="Collapse workspace sidebar"
                >
                  <PanelRightClose className="hidden xl:block h-4 w-4" />
                  <X className="xl:hidden h-4 w-4" />
                </button>
              </div>

              {loading ? (
                <WorkspaceSkeleton label="Loading workspace…" rows={4} compact />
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
                  {sideTab === 'review' && (
                    <ReviewPanel onRefreshDashboard={loadSummary} />
                  )}
                </>
              )}
            </aside>
          </>
        )}
      </div>

      {/* Milestones Manager Modal */}
      <Modal
        isOpen={targetModalOpen}
        onClose={() => setTargetModalOpen(false)}
        title="Custom Milestones"
        subtitle="Manage countdown targets and pin your primary goal"
        maxWidthClass="max-w-lg"
        footer={
          <div className="w-full flex items-center justify-between gap-2">
            <Button
              type="button"
              variant="tonal"
              size="sm"
              onClick={() =>
                setDraftMilestones((prev) => [
                  ...prev,
                  {
                    id: `ms-${Date.now()}`,
                    title: '',
                    target_date: '2027-01-01T00:00:00+05:30',
                    category: 'goal',
                    is_primary: false,
                  },
                ])
              }
            >
              <Plus className="h-3.5 w-3.5" /> Add milestone
            </Button>
            <div className="flex items-center gap-2">
              <Button variant="ghost" size="sm" onClick={() => setTargetModalOpen(false)}>
                Cancel
              </Button>
              <Button variant="primary" size="sm" onClick={handleSaveMilestones} disabled={savingTarget}>
                {savingTarget ? 'Saving…' : 'Save'}
              </Button>
            </div>
          </div>
        }
      >
        <form onSubmit={handleSaveMilestones} className="space-y-3 max-h-[55vh] overflow-y-auto pr-1">
          {draftMilestones.map((ms, idx) => (
            <div
              key={ms.id || idx}
              className={`rounded-md border p-3 space-y-2 ${
                ms.is_primary
                  ? 'border-[var(--sec-border)] bg-[var(--sec-soft)]/25'
                  : 'border-[var(--line)] bg-[var(--bg)]'
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <button
                  type="button"
                  onClick={() =>
                    setDraftMilestones((prev) =>
                      prev.map((row, rIdx) => ({ ...row, is_primary: rIdx === idx }))
                    )
                  }
                  className={`inline-flex items-center gap-1 rounded px-2 py-0.5 text-[11px] font-medium cursor-pointer ${
                    ms.is_primary
                      ? 'bg-[var(--sec-accent)] text-[var(--sec-on-accent)]'
                      : 'bg-[var(--surface-2)] text-[var(--text-dim)] hover:text-[var(--text)]'
                  }`}
                >
                  <Star className="h-3 w-3" />
                  {ms.is_primary ? 'Primary' : 'Set Primary'}
                </button>
                <button
                  type="button"
                  disabled={draftMilestones.length <= 1}
                  onClick={() =>
                    setDraftMilestones((prev) => prev.filter((_, rIdx) => rIdx !== idx))
                  }
                  className="rounded p-1 text-[var(--text-dim)] hover:text-[var(--danger)] disabled:opacity-35 cursor-pointer"
                  title="Remove milestone"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
              <Input
                value={ms.title}
                onChange={(e) =>
                  setDraftMilestones((prev) =>
                    prev.map((row, rIdx) => (rIdx === idx ? { ...row, title: e.target.value } : row))
                  )
                }
                placeholder="e.g., Endterm Exams / Contest Target / Launch v1"
                required
              />
              <Input
                value={ms.target_date}
                onChange={(e) =>
                  setDraftMilestones((prev) =>
                    prev.map((row, rIdx) =>
                      rIdx === idx ? { ...row, target_date: e.target.value } : row
                    )
                  )
                }
                placeholder="YYYY-MM-DD or YYYY-MM-DDTHH:MM:SS+05:30"
                required
              />
            </div>
          ))}
        </form>
      </Modal>
    </div>
  );
};
