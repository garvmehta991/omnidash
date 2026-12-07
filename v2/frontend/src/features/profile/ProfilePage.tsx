import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  BarChart3,
  Clock,
  Code2,
  Edit3,
  ExternalLink,
  Flame,
  FolderGit2,
  RefreshCw,
  Sparkles,
  Star,
} from 'lucide-react';
import { apiFetch, getIstTodayIso, isSafeHttpUrl } from '../../lib/api';
import { GamificationSnapshot } from '../../lib/types';
import { Modal } from '../../components/ui/Modal';
import { Badge, Button, Card, Input, PillTabs } from '../../components/ui/Primitives';
import { useToast } from '../../components/ui/Toast';
import { ProjectsPanel } from './ProjectsPanel';
import { ReviewPanel } from '../dashboard/ReviewPanel';

type ProfileTab = 'analytics' | 'projects';

interface ProfileCpResponse {
  profile?: {
    display_name?: string;
    batch?: string;
    target_role?: string;
    handle?: string;
    handles?: Record<string, string | undefined>;
  };
  codeforces?: {
    handle?: string;
    rating?: number;
    max_rating?: number;
    maxRating?: number;
    rank?: string;
    total_solved?: number;
    solved_count?: number;
    streak_days?: number;
    solved_today?: number;
    target_today?: number;
    rating_distribution?: Array<{ rating: number; count: number }> | Record<string, number>;
    tag_distribution?: Array<{ tag: string; count: number }> | Record<string, number>;
  };
  leetcode?: {
    username?: string;
    handle?: string;
    total_solved?: number;
    easy_solved?: number;
    medium_solved?: number;
    hard_solved?: number;
    ranking?: number;
  };
  github?: {
    username?: string;
    handle?: string;
    public_repos?: number;
    followers?: number;
    stars?: number;
    recent_repos?: Array<{
      name: string;
      description?: string;
      stars?: number;
      language?: string | null;
      url: string;
    }>;
  };
  focus_summary?: {
    total_sessions?: number;
    this_week_minutes?: number;
    total_hours?: number;
    total_minutes?: number;
    days?: Array<{ date: string; minutes: number; sessions: number }>;
  };
}

function normalizeDist(
  raw: Array<{ rating?: number; tag?: string; count: number }> | Record<string, number> | undefined,
  keyName: 'rating' | 'tag'
): Array<{ label: string; count: number }> {
  if (!raw) return [];
  if (Array.isArray(raw)) {
    return raw.map((r) => ({
      label: String(r[keyName] ?? ''),
      count: Number(r.count || 0),
    }));
  }
  return Object.entries(raw).map(([k, v]) => ({ label: k, count: Number(v || 0) }));
}

export const ProfilePage: React.FC = () => {
  const { showToast } = useToast();
  const [tab, setTab] = useState<ProfileTab>(() =>
    typeof window !== 'undefined' &&
    new URLSearchParams(window.location.search).get('tab') === 'projects'
      ? 'projects'
      : 'analytics'
  );
  const [data, setData] = useState<ProfileCpResponse>({});
  const [gamification, setGamification] = useState<GamificationSnapshot | null>(null);
  const [syncing, setSyncing] = useState(false);

  const [editOpen, setEditOpen] = useState(false);
  const [displayName, setDisplayName] = useState('');
  const [batch, setBatch] = useState('');
  const [targetRole, setTargetRole] = useState('');
  const [cfHandle, setCfHandle] = useState('');
  const [lcHandle, setLcHandle] = useState('');
  const [ghHandle, setGhHandle] = useState('');
  const [saving, setSaving] = useState(false);

  const loadProfile = useCallback(async () => {
    try {
      const [cpRes, gRes] = await Promise.all([
        apiFetch<ProfileCpResponse>('/api/v2/profile/cp'),
        apiFetch<{ gamification?: GamificationSnapshot }>('/api/v2/arena/gamification'),
      ]);
      setData(cpRes);
      if (gRes.gamification) setGamification(gRes.gamification);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    loadProfile();
    const onSessionSaved = () => {
      loadProfile();
    };
    window.addEventListener('omnidash:session-saved', onSessionSaved);
    return () => window.removeEventListener('omnidash:session-saved', onSessionSaved);
  }, [loadProfile]);

  const handleSync = async () => {
    setSyncing(true);
    try {
      const res = await apiFetch<ProfileCpResponse>('/api/v2/profile/sync', {
        method: 'POST',
      });
      setData((prev) => ({
        ...prev,
        codeforces: res.codeforces || prev.codeforces,
        leetcode: res.leetcode || prev.leetcode,
        github: res.github || prev.github,
        focus_summary: res.focus_summary || prev.focus_summary,
      }));
      showToast('Profile stats synchronized', 'success');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Sync failed', 'error');
    } finally {
      setSyncing(false);
    }
  };

  const openEdit = () => {
    const p = data.profile;
    const h = p?.handles || {};
    setDisplayName(p?.display_name || '');
    setBatch(p?.batch || '');
    setTargetRole(p?.target_role || '');
    setCfHandle(h.codeforces || p?.handle || '');
    setLcHandle(h.leetcode || '');
    setGhHandle(h.github || '');
    setEditOpen(true);
  };

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await apiFetch('/api/v2/profile/edit', {
        method: 'POST',
        body: JSON.stringify({
          display_name: displayName.trim(),
          batch: batch.trim(),
          target_role: targetRole.trim(),
          cf_handle: cfHandle.trim(),
          leetcode_handle: lcHandle.trim(),
          github_handle: ghHandle.trim(),
        }),
      });
      setEditOpen(false);
      showToast('Profile updated', 'success');
      await loadProfile();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Update failed', 'error');
    } finally {
      setSaving(false);
    }
  };

  const cf = data.codeforces;
  const lc = data.leetcode;
  const gh = data.github;
  const focus = data.focus_summary;
  const profile = data.profile;

  const ratingBars = useMemo(
    () =>
      normalizeDist(cf?.rating_distribution, 'rating')
        .sort((a, b) => Number(a.label) - Number(b.label))
        .slice(-10),
    [cf]
  );
  const maxRatingBar = Math.max(1, ...ratingBars.map((b) => b.count));

  const tagBars = useMemo(
    () =>
      normalizeDist(cf?.tag_distribution, 'tag')
        .sort((a, b) => b.count - a.count)
        .slice(0, 8),
    [cf]
  );
  const maxTagBar = Math.max(1, ...tagBars.map((b) => b.count));

  const initials = (profile?.display_name || 'OD')
    .split(/\s+/)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() || '')
    .join('');

  return (
    <div className="mx-auto max-w-[1600px] px-4 sm:px-6 py-6 space-y-6">
      {/* Profile Hero */}
      <Card className="flex flex-wrap items-center justify-between gap-5">
        <div className="flex items-center gap-4">
          <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-[var(--sec-soft)] text-lg font-semibold text-[var(--sec-text-accent)]">
            {initials || 'OD'}
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <h1 className="text-xl font-semibold text-[var(--text)]">
                {profile?.display_name || 'OmniDash User'}
              </h1>
              {profile?.batch && <Badge tone="primary">{profile.batch}</Badge>}
            </div>
            <p className="mt-0.5 text-sm text-[var(--text-dim)]">
              {profile?.target_role || 'Competitive Programming & Engineering'}
            </p>
            {gamification && (
              <div className="mt-2 flex flex-wrap items-center gap-3 text-xs text-[var(--text-muted)]">
                <span className="inline-flex items-center gap-1 text-[var(--sec-text-accent)] font-medium">
                  <Sparkles className="h-3.5 w-3.5" />
                  Level {gamification.level} ({gamification.xp_total} XP)
                </span>
                <span className="inline-flex items-center gap-1 text-[var(--warn)]">
                  <Flame className="h-3.5 w-3.5" />
                  {gamification.streak_days}d streak
                </span>
              </div>
            )}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <PillTabs
            value={tab}
            onChange={setTab}
            options={[
              { id: 'analytics', label: 'Analytics', icon: <BarChart3 className="h-3.5 w-3.5" /> },
              { id: 'projects', label: 'Projects', icon: <FolderGit2 className="h-3.5 w-3.5" /> },
            ]}
          />
          <Button variant="outlined" size="sm" onClick={openEdit}>
            <Edit3 className="h-3.5 w-3.5" /> Edit
          </Button>
          <Button variant="tonal" size="sm" onClick={handleSync} disabled={syncing}>
            <RefreshCw className={`h-3.5 w-3.5 ${syncing ? 'animate-spin' : ''}`} /> Sync
          </Button>
        </div>
      </Card>

      {tab === 'projects' ? (
        <ProjectsPanel />
      ) : (
        <div className="space-y-6">
          {/* Top Metrics Grid */}
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4">
            <Card>
              <div className="flex items-center justify-between text-xs text-[var(--text-dim)]">
                <span>Codeforces</span>
                <Code2 className="h-4 w-4 text-[var(--sec-text-accent)]" />
              </div>
              <div className="mt-2 text-3xl font-semibold font-time tabular text-[var(--text)]">
                {cf?.rating ?? '—'}
              </div>
              <div className="mt-1 text-xs text-[var(--text-dim)]">
                Max {cf?.max_rating ?? cf?.maxRating ?? '—'} · {cf?.rank || 'Unrated'} ·{' '}
                {cf?.total_solved ?? cf?.solved_count ?? 0} solved
              </div>
            </Card>

            <Card>
              <div className="flex items-center justify-between text-xs text-[var(--text-dim)]">
                <span>LeetCode</span>
                <BarChart3 className="h-4 w-4 text-[var(--warn)]" />
              </div>
              <div className="mt-2 text-3xl font-semibold font-time tabular text-[var(--text)]">
                {lc?.total_solved ?? 0}
              </div>
              <div className="mt-1 flex items-center gap-2 text-xs font-time tabular">
                <span className="text-[var(--ok)]">E {lc?.easy_solved ?? 0}</span>
                <span className="text-[var(--warn)]">M {lc?.medium_solved ?? 0}</span>
                <span className="text-[var(--danger)]">H {lc?.hard_solved ?? 0}</span>
              </div>
            </Card>

            <Card>
              <div className="flex items-center justify-between text-xs text-[var(--text-dim)]">
                <span>GitHub</span>
                <FolderGit2 className="h-4 w-4 text-[var(--ok)]" />
              </div>
              <div className="mt-2 text-3xl font-semibold font-time tabular text-[var(--text)]">
                {gh?.public_repos ?? 0} <span className="text-sm font-normal text-[var(--text-dim)]">repos</span>
              </div>
              <div className="mt-1 text-xs text-[var(--text-dim)]">
                {gh?.stars ?? 0} stars · {gh?.followers ?? 0} followers
              </div>
            </Card>

            <Card>
              <div className="flex items-center justify-between text-xs text-[var(--text-dim)]">
                <span>Focus Time</span>
                <Clock className="h-4 w-4 text-[var(--info)]" />
              </div>
              <div className="mt-2 text-3xl font-semibold font-time tabular text-[var(--text)]">
                {focus?.total_hours ?? 0}h
              </div>
              <div className="mt-1 text-xs font-time tabular text-[var(--text-dim)]">
                {focus?.total_sessions ?? 0} sessions · {focus?.this_week_minutes ?? 0}m this week
              </div>
            </Card>
          </div>

          {/* 26-Week Focus Activity Heatmap */}
          {(() => {
            const dayMap = new Map<string, { minutes: number; sessions: number }>();
            for (const d of focus?.days || []) {
              dayMap.set(d.date, { minutes: Number(d.minutes || 0), sessions: Number(d.sessions || 0) });
            }
            const todayIso = getIstTodayIso();
            const [ty, tm, td] = todayIso.split('-').map(Number);
            const todayUtc = new Date(Date.UTC(ty, (tm || 1) - 1, td || 1));
            const weekdayMon0 = (todayUtc.getUTCDay() + 6) % 7;
            const totalWeeks = 26;
            const totalCells = (totalWeeks - 1) * 7 + (weekdayMon0 + 1);
            const weeks: Array<Array<{ date: string; minutes: number; sessions: number }>> = [];
            for (let i = totalCells - 1; i >= 0; i--) {
              const dt = new Date(todayUtc.getTime() - i * 86400000);
              const iso = dt.toISOString().slice(0, 10);
              const entry = dayMap.get(iso) || { minutes: 0, sessions: 0 };
              const weekIdx = Math.floor((totalCells - 1 - i) / 7);
              if (!weeks[weekIdx]) weeks[weekIdx] = [];
              weeks[weekIdx].push({ date: iso, ...entry });
            }
            const activeDays = (focus?.days || []).filter((d) => d.minutes > 0).length;
            const cellColor = (mins: number) => {
              if (mins <= 0) return 'bg-[var(--surface-2)] border-[var(--line)]';
              if (mins < 25) return 'bg-[var(--sec-accent)]/25 border-[var(--sec-accent)]/35';
              if (mins < 60) return 'bg-[var(--sec-accent)]/50 border-[var(--sec-accent)]/60';
              if (mins < 120) return 'bg-[var(--sec-accent)]/75 border-[var(--sec-accent)]/85';
              return 'bg-[var(--sec-accent)] border-[var(--sec-accent)]';
            };
            return (
              <Card className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="text-base font-semibold text-[var(--text)]">Focus Activity Heatmap</h2>
                    <p className="text-xs font-time tabular text-[var(--text-dim)]">
                      {activeDays} active day{activeDays === 1 ? '' : 's'} · {focus?.total_hours ?? 0}h logged (rolling 6 months)
                    </p>
                  </div>
                  <div className="flex items-center gap-1.5 text-[11px] text-[var(--text-dim)]">
                    <span>Less</span>
                    {[0, 15, 45, 90, 150].map((sample) => (
                      <span
                        key={sample}
                        className={`h-3 w-3 rounded-[3px] border ${cellColor(sample)}`}
                      />
                    ))}
                    <span>More</span>
                  </div>
                </div>
                <div className="overflow-x-auto pb-1">
                  <div className="inline-flex gap-1">
                    {weeks.map((wk, wIdx) => (
                      <div key={wIdx} className="flex flex-col gap-1">
                        {wk.map((cell) => (
                          <div
                            key={cell.date}
                            title={`${cell.date}: ${cell.minutes}m (${cell.sessions} session${cell.sessions === 1 ? '' : 's'})`}
                            className={`h-3.5 w-3.5 rounded-[3px] border transition-colors ${cellColor(cell.minutes)}`}
                          />
                        ))}
                      </div>
                    ))}
                  </div>
                </div>
              </Card>
            );
          })()}

          {/* Distributions */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <Card className="space-y-4">
              <h2 className="text-base font-semibold text-[var(--text)]">
                Codeforces Rating Distribution
              </h2>
              {ratingBars.length === 0 ? (
                <p className="text-xs text-[var(--text-dim)]">No rating breakdown cached yet. Click Sync.</p>
              ) : (
                <div className="space-y-2.5">
                  {ratingBars.map((b) => (
                    <div key={b.label} className="grid grid-cols-[52px_1fr_40px] items-center gap-3 text-xs">
                      <span className="font-time tabular text-[var(--text-muted)]">{b.label}</span>
                      <div className="h-2.5 rounded-full bg-[var(--surface-2)] overflow-hidden">
                        <div
                          className="h-full rounded-full bg-[var(--sec-accent)]"
                          style={{ width: `${(b.count / maxRatingBar) * 100}%` }}
                        />
                      </div>
                      <span className="text-right font-time tabular text-[var(--text-dim)]">
                        {b.count}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </Card>

            <Card className="space-y-4">
              <h2 className="text-base font-semibold text-[var(--text)]">Top Problem Tags</h2>
              {tagBars.length === 0 ? (
                <p className="text-xs text-[var(--text-dim)]">No tag breakdown cached yet. Click Sync.</p>
              ) : (
                <div className="space-y-2.5">
                  {tagBars.map((b) => (
                    <div key={b.label} className="grid grid-cols-[minmax(140px,180px)_1fr_40px] items-center gap-3 text-xs">
                      <span className="truncate text-[var(--text-muted)]" title={b.label}>{b.label}</span>
                      <div className="h-2.5 rounded-full bg-[var(--surface-2)] overflow-hidden">
                        <div
                          className="h-full rounded-full bg-[var(--ok)]"
                          style={{ width: `${(b.count / maxTagBar) * 100}%` }}
                        />
                      </div>
                      <span className="text-right font-time tabular text-[var(--text-dim)]">
                        {b.count}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          </div>

          {/* Weekly Sunday Review */}
          <Card className="space-y-4">
            <h2 className="text-base font-semibold text-[var(--text)]">
              Weekly Review & Task Rollover
            </h2>
            <ReviewPanel onRefreshDashboard={loadProfile} />
          </Card>

          {/* GitHub Recent Repos */}
          {gh?.recent_repos && gh.recent_repos.length > 0 && (
            <Card className="space-y-4">
              <h2 className="text-base font-semibold text-[var(--text)]">Recent Repositories</h2>
              <div
                className={`grid gap-3 ${
                  gh.recent_repos.slice(0, 6).length === 4
                    ? 'grid-cols-1 md:grid-cols-2'
                    : 'grid-cols-1 md:grid-cols-2 xl:grid-cols-3'
                }`}
              >
                {gh.recent_repos.slice(0, 6).map((repo) => (
                  <div
                    key={repo.name}
                    className="rounded-xl bg-[var(--surface-2)] border border-[var(--line)] shadow-[var(--shadow-tile)] p-3.5 flex flex-col justify-between gap-2"
                  >
                    <div>
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-medium text-sm text-[var(--text)] truncate">
                          {repo.name}
                        </span>
                        {isSafeHttpUrl(repo.url) && (
                          <a
                            href={repo.url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="text-[var(--text-dim)] hover:text-[var(--sec-text-accent)]"
                          >
                            <ExternalLink className="h-3.5 w-3.5" />
                          </a>
                        )}
                      </div>
                      {repo.description && (
                        <p className="mt-1 text-xs text-[var(--text-dim)] line-clamp-2">
                          {repo.description}
                        </p>
                      )}
                    </div>
                    <div className="flex items-center gap-3 text-xs text-[var(--text-muted)]">
                      {repo.language && <span>{repo.language}</span>}
                      <span className="inline-flex items-center gap-1 text-[var(--warn)]">
                        <Star className="h-3 w-3" /> {repo.stars ?? 0}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            </Card>
          )}
        </div>
      )}

      {/* Edit Profile Modal */}
      <Modal
        isOpen={editOpen}
        onClose={() => setEditOpen(false)}
        title="Edit Profile & Handles"
        maxWidthClass="max-w-md"
        footer={
          <>
            <Button variant="ghost" size="sm" onClick={() => setEditOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" onClick={handleSaveProfile} disabled={saving}>
              {saving ? 'Saving…' : 'Save'}
            </Button>
          </>
        }
      >
        <form onSubmit={handleSaveProfile} className="space-y-3.5">
          <div>
            <label className="mb-1 block text-xs font-medium text-[var(--text-muted)]">Display Name</label>
            <Input value={displayName} onChange={(e) => setDisplayName(e.target.value)} required />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--text-muted)]">Batch</label>
              <Input value={batch} onChange={(e) => setBatch(e.target.value)} />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--text-muted)]">Codeforces</label>
              <Input value={cfHandle} onChange={(e) => setCfHandle(e.target.value)} />
            </div>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-[var(--text-muted)]">Target Role</label>
            <Input value={targetRole} onChange={(e) => setTargetRole(e.target.value)} />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--text-muted)]">LeetCode</label>
              <Input value={lcHandle} onChange={(e) => setLcHandle(e.target.value)} />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--text-muted)]">GitHub</label>
              <Input value={ghHandle} onChange={(e) => setGhHandle(e.target.value)} />
            </div>
          </div>
        </form>
      </Modal>
    </div>
  );
};
