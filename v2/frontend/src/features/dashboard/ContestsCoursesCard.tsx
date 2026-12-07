import React, { useMemo, useState } from 'react';
import {
  BookOpen,
  CalendarPlus,
  ExternalLink,
  FolderOpen,
  GraduationCap,
  Plus,
  RefreshCw,
  Trash2,
  Trophy,
} from 'lucide-react';
import { apiFetch, isSafeHttpUrl, isSafeLinkUrl } from '../../lib/api';
import { ContestItem, CourseMap } from '../../lib/types';
import { Modal } from '../../components/ui/Modal';
import { Badge, Button, EmptyState, Input } from '../../components/ui/Primitives';
import { useToast } from '../../components/ui/Toast';
import { WorkspacePreviewModal } from '../vault/WorkspacePreviewModal';

type PlatformFilter = 'all' | 'codeforces' | 'codechef' | 'atcoder';

interface ContestsCoursesCardProps {
  contests: ContestItem[];
  courses: CourseMap;
  onRefresh: () => Promise<void>;
}

function resolveContestDurationMinutes(c: ContestItem): number {
  if (typeof c.duration_seconds === 'number' && c.duration_seconds > 0) {
    return Math.max(15, Math.round(c.duration_seconds / 60));
  }
  const raw = String(c.duration_str || c.duration || '').trim().toLowerCase();
  if (raw) {
    const colon = /^(\d{1,2}):(\d{2})$/.exec(raw);
    if (colon) {
      return Math.max(15, Number(colon[1]) * 60 + Number(colon[2]));
    }
    let total = 0;
    const hMatch = /(\d+(?:\.\d+)?)\s*h/.exec(raw);
    const mMatch = /(\d+)\s*m/.exec(raw);
    if (hMatch) total += Math.round(Number(hMatch[1]) * 60);
    if (mMatch) total += Number(mMatch[1]);
    if (total > 0) return Math.max(15, total);
  }
  return 120;
}

export const ContestsCoursesCard: React.FC<ContestsCoursesCardProps> = ({
  contests,
  courses,
  onRefresh,
}) => {
  const { showToast } = useToast();
  const [filter, setFilter] = useState<PlatformFilter>('all');
  const [refreshing, setRefreshing] = useState(false);
  const [coursesModalOpen, setCoursesModalOpen] = useState(false);

  const [newCode, setNewCode] = useState('');
  const [newName, setNewName] = useState('');
  const [newUrl, setNewUrl] = useState('');
  const [newVaultPath, setNewVaultPath] = useState('');
  const [savingCourse, setSavingCourse] = useState(false);
  const [importingSem22, setImportingSem22] = useState(false);
  const [workspaceCourse, setWorkspaceCourse] = useState<{
    code: string;
    name: string;
    url: string;
    vaultPath: string;
  } | null>(null);

  const filteredContests = useMemo(() => {
    if (filter === 'all') return contests;
    return contests.filter((c) => (c.platform || '').toLowerCase().includes(filter));
  }, [contests, filter]);

  const handleRefreshContests = async () => {
    setRefreshing(true);
    try {
      await apiFetch('/api/v2/contests/refresh', { method: 'POST' });
      showToast('Contests refreshed', 'success');
      await onRefresh();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Refresh failed', 'error');
    } finally {
      setRefreshing(false);
    }
  };

  const handleAddContestToDeadlines = async (c: ContestItem) => {
    try {
      const due = c.start_epoch
        ? new Date(c.start_epoch * 1000).toISOString()
        : c.start_time_ist || c.start_time || '';
      const durationMins = resolveContestDurationMinutes(c);
      await apiFetch('/api/v2/deadlines', {
        method: 'POST',
        body: JSON.stringify({
          title: c.name,
          course: (c.platform || 'Contest').toUpperCase(),
          due_date: due,
          type: 'contest',
          add_to_calendar: true,
          duration_minutes: durationMins,
          event_url: c.url || undefined,
        }),
      });
      showToast(`Added "${c.name}" to tasks & calendar`, 'success');
      await onRefresh();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Could not add contest', 'error');
    }
  };

  const handleAddCourse = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newCode.trim() || !newName.trim()) return;
    setSavingCourse(true);
    try {
      await apiFetch('/api/v2/courses', {
        method: 'POST',
        body: JSON.stringify({
          code: newCode.trim().toUpperCase(),
          name: newName.trim(),
          url: newUrl.trim(),
          vault_path: newVaultPath.trim() || undefined,
        }),
      });
      setNewCode('');
      setNewName('');
      setNewUrl('');
      setNewVaultPath('');
      showToast('Course saved', 'success');
      await onRefresh();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to save course', 'error');
    } finally {
      setSavingCourse(false);
    }
  };

  const handleImportSemester22 = async () => {
    setImportingSem22(true);
    try {
      const res = await apiFetch<{ added?: string[]; count?: number }>(
        '/api/v2/courses/import-semester-2-2',
        { method: 'POST' }
      );
      showToast(
        `Semester 2.2 synced (${res.count ?? 6} courses, ${(res.added || []).length} newly added)`,
        'success'
      );
      await onRefresh();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Semester 2.2 import failed', 'error');
    } finally {
      setImportingSem22(false);
    }
  };

  const handleDeleteCourse = async (code: string) => {
    try {
      await apiFetch(`/api/v2/courses/${encodeURIComponent(code)}`, {
        method: 'DELETE',
      });
      showToast(`Removed ${code}`, 'info');
      await onRefresh();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Delete failed', 'error');
    }
  };

  return (
    <div className="space-y-5">
      {/* Contests Header */}
      <div>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-1 rounded-full bg-[var(--bg)] p-0.5 border border-[var(--line)]">
            {([
              { id: 'all', label: 'All' },
              { id: 'codeforces', label: 'Codeforces' },
              { id: 'codechef', label: 'CodeChef' },
              { id: 'atcoder', label: 'AtCoder' },
            ] as const).map((p) => (
              <button
                key={p.id}
                type="button"
                onClick={() => setFilter(p.id)}
                className={`rounded-full px-2.5 py-1 text-xs font-medium cursor-pointer transition-colors ${
                  filter === p.id
                    ? 'bg-[var(--sec-soft)] text-[var(--sec-text-accent)]'
                    : 'text-[var(--text-dim)] hover:text-[var(--text)]'
                }`}
              >
                {p.label}
              </button>
            ))}
          </div>
          <Button variant="tonal" size="sm" onClick={handleRefreshContests} disabled={refreshing}>
            <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? 'animate-spin' : ''}`} />
          </Button>
        </div>

        {filteredContests.length === 0 ? (
          <EmptyState
            icon={<Trophy className="h-5 w-5" />}
            title="No upcoming contests"
            description="Try refreshing or switching platform filter."
          />
        ) : (
          <div className="space-y-2 max-h-[300px] overflow-y-auto pr-1">
            {filteredContests.slice(0, 12).map((c, idx) => (
              <div
                key={c.id || `${c.platform}-${c.name}-${idx}`}
                className="flex items-start justify-between gap-2 rounded-xl bg-[var(--bg)] border border-[var(--line)] px-3.5 py-2.5"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <Badge tone={c.is_ongoing ? 'success' : 'primary'}>
                      {c.is_ongoing ? 'Live' : c.platform}
                    </Badge>
                    <span className="text-xs font-time tabular text-[var(--text-dim)]">
                      {c.duration_str || c.duration || ''}
                    </span>
                  </div>
                  <div className="mt-1 text-sm font-medium text-[var(--text)] line-clamp-1">
                    {c.name}
                  </div>
                  <div className="mt-0.5 text-xs font-time tabular text-[var(--text-dim)]">
                    {c.start_time_ist || c.start_time || 'Scheduled'}
                  </div>
                </div>

                <div className="flex items-center gap-1 shrink-0">
                  <button
                    type="button"
                    onClick={() => handleAddContestToDeadlines(c)}
                    className="rounded-full p-1.5 text-[var(--text-dim)] hover:bg-[var(--surface-2)] hover:text-[var(--sec-text-accent)] cursor-pointer"
                    title="Add to Tasks & Calendar"
                  >
                    <CalendarPlus className="h-4 w-4" />
                  </button>
                  {isSafeHttpUrl(c.url) && (
                    <a
                      href={c.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="rounded-full p-1.5 text-[var(--text-dim)] hover:bg-[var(--surface-2)] hover:text-[var(--text)]"
                      title="Open contest"
                    >
                      <ExternalLink className="h-4 w-4" />
                    </a>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Courses Section */}
      <div className="pt-4 border-t border-[var(--line)]">
        <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[var(--text-dim)]">
            <BookOpen className="h-3.5 w-3.5" />
            Courses ({Object.keys(courses).length})
          </div>
          <div className="flex items-center gap-1">
            <Button
              variant="tonal"
              size="sm"
              onClick={handleImportSemester22}
              disabled={importingSem22}
              title="Import Class Work/2.2 Semester Courses (Jan 7)"
            >
              <GraduationCap className="h-3.5 w-3.5" />
              {importingSem22 ? 'Loading…' : 'Sem 2.2'}
            </Button>
            <Button variant="ghost" size="sm" onClick={() => setCoursesModalOpen(true)}>
              Manage
            </Button>
          </div>
        </div>

        <div className="flex flex-wrap gap-2">
          {Object.entries(courses).map(([code, info]) => (
            <div
              key={code}
              className="inline-flex items-center gap-1 rounded-full bg-[var(--surface-2)] border border-[var(--line)] hover:border-[var(--sec-border)] pl-3 pr-1.5 py-1 text-xs text-[var(--text)] transition-colors shadow-[var(--shadow-tile)]"
            >
              <button
                type="button"
                onClick={() =>
                  setWorkspaceCourse({
                    code,
                    name: info.name,
                    url: info.url || '',
                    vaultPath: info.vault_path || '',
                  })
                }
                title={`Open ${code} notes & TODOs${info.vault_path ? ` (${info.vault_path})` : ''}`}
                className="inline-flex items-center gap-1.5 text-left cursor-pointer"
              >
                <FolderOpen
                  className={`h-3 w-3 shrink-0 ${
                    info.vault_path ? 'text-[var(--ok)]' : 'text-[var(--text-dim)]'
                  }`}
                />
                <span className="font-semibold text-[var(--sec-text-accent)]">{code}</span>
                <span className="max-w-[130px] truncate text-[var(--text-muted)]">{info.name}</span>
              </button>
              {isSafeLinkUrl(info.url) && (
                <a
                  href={info.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="rounded-full p-1 text-[var(--text-dim)] hover:bg-[var(--surface-2)] hover:text-[var(--text)]"
                  title="Open external link"
                >
                  <ExternalLink className="h-3 w-3" />
                </a>
              )}
            </div>
          ))}
        </div>
      </div>

      {/* Workspace Modal for Course */}
      <WorkspacePreviewModal
        isOpen={Boolean(workspaceCourse)}
        onClose={() => setWorkspaceCourse(null)}
        title={workspaceCourse ? `${workspaceCourse.code} · ${workspaceCourse.name}` : 'Course Workspace'}
        subtitle="Linked Vault / Drive Sync folder notes, TODO checkboxes & course files"
        courseCode={workspaceCourse?.code}
        initialVaultPath={workspaceCourse?.vaultPath || ''}
        externalUrl={workspaceCourse?.url}
        onSaveVaultPath={async (nextPath) => {
          if (!workspaceCourse) return;
          await apiFetch(`/api/v2/courses/${encodeURIComponent(workspaceCourse.code)}`, {
            method: 'PATCH',
            body: JSON.stringify({ vault_path: nextPath }),
          });
          setWorkspaceCourse((prev) => (prev ? { ...prev, vaultPath: nextPath } : prev));
          await onRefresh();
        }}
        onTasksUpdated={onRefresh}
      />

      {/* Course Manager Modal */}
      <Modal
        isOpen={coursesModalOpen}
        onClose={() => setCoursesModalOpen(false)}
        title="Manage Courses"
        subtitle="Quick links and course codes across your timetable and tasks"
        maxWidthClass="max-w-lg"
      >
        <div className="space-y-4">
          <form onSubmit={handleAddCourse} className="space-y-2.5 rounded-2xl bg-[var(--surface)] border border-[var(--line-hi)] p-3.5">
            <div className="grid grid-cols-3 gap-2">
              <Input
                value={newCode}
                onChange={(e) => setNewCode(e.target.value)}
                placeholder="CSC-203"
                required
              />
              <Input
                className="col-span-2"
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder="Course name"
                required
              />
            </div>
            <Input
              value={newVaultPath}
              onChange={(e) => setNewVaultPath(e.target.value)}
              placeholder="Vault / Local Folder (optional, e.g. Class Work/2.2/CSC-204)"
            />
            <div className="flex gap-2">
              <Input
                value={newUrl}
                onChange={(e) => setNewUrl(e.target.value)}
                placeholder="https://drive.google.com/..."
              />
              <Button type="submit" variant="primary" size="md" disabled={savingCourse}>
                <Plus className="h-4 w-4" />
                Add
              </Button>
            </div>
          </form>

          <div className="space-y-2 max-h-64 overflow-y-auto">
            {Object.entries(courses).map(([code, info]) => (
              <div
                key={code}
                className="flex items-center justify-between gap-2 rounded-xl bg-[var(--surface)] border border-[var(--line)] px-3.5 py-2.5"
              >
                <div className="min-w-0">
                  <div className="text-sm font-medium text-[var(--text)] truncate">
                    <span className="font-mono text-[var(--sec-text-accent)] mr-2">{code}</span>
                    {info.name}
                  </div>
                  {info.url && (
                    <div className="text-xs text-[var(--text-dim)] truncate">{info.url}</div>
                  )}
                </div>
                <button
                  type="button"
                  onClick={() => handleDeleteCourse(code)}
                  className="rounded-full p-1.5 text-[var(--text-dim)] hover:bg-[var(--danger-soft)] hover:text-[var(--danger)] cursor-pointer"
                  aria-label={`Delete ${code}`}
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            ))}
          </div>
        </div>
      </Modal>
    </div>
  );
};
