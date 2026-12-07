import React, { useMemo, useState } from 'react';
import {
  Check,
  Edit3,
  Play,
  Plus,
  Send,
  StickyNote,
  Trash2,
} from 'lucide-react';
import { globalTimer } from '../../core/timer_lock';
import { apiFetch } from '../../lib/api';
import { formatDueDate } from '../../lib/date';
import { CourseMap, DeadlineItem, QuickNote } from '../../lib/types';
import { Modal } from '../../components/ui/Modal';
import { Badge, Button, EmptyState, Input, Select } from '../../components/ui/Primitives';
import { useToast } from '../../components/ui/Toast';

function getUrgencyBadge(dueRaw: string, completed: boolean) {
  if (completed) return <Badge tone="success">Done</Badge>;
  const trimmed = (dueRaw || '').trim();
  const normalized = /^\d{4}-\d{2}-\d{2}$/.test(trimmed)
    ? `${trimmed}T23:59:59+05:30`
    : trimmed.includes(' ') && !trimmed.includes('T')
      ? `${trimmed.replace(' ', 'T')}+05:30`
      : trimmed;
  const ms = new Date(normalized).getTime();
  if (Number.isNaN(ms)) return <Badge tone="neutral">{trimmed || 'Scheduled'}</Badge>;

  const diff = ms - Date.now();
  if (diff < 0) return <Badge tone="danger">Overdue</Badge>;
  const hours = Math.floor(diff / 3600000);
  if (hours < 24) return <Badge tone="danger" className="font-time tabular">{Math.max(1, hours)}h left</Badge>;
  const days = Math.floor(hours / 24);
  if (days <= 3) return <Badge tone="warning" className="font-time tabular">{days}d left</Badge>;
  return <Badge tone="neutral" className="font-time tabular">{days}d left</Badge>;
}

interface DeadlinesNotesCardProps {
  deadlines: DeadlineItem[];
  quickNotes: QuickNote[];
  courses: CourseMap;
  onRefresh: () => Promise<void>;
}

export const DeadlinesNotesCard: React.FC<DeadlinesNotesCardProps> = ({
  deadlines,
  quickNotes,
  courses,
  onRefresh,
}) => {
  const { showToast } = useToast();
  const [filter, setFilter] = useState<'pending' | 'all' | 'completed'>('pending');
  const [captureText, setCaptureText] = useState('');
  const [capturing, setCapturing] = useState(false);

  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<DeadlineItem | null>(null);
  const [title, setTitle] = useState('');
  const [course, setCourse] = useState('');
  const [dueDate, setDueDate] = useState('');
  const [addToCalendar, setAddToCalendar] = useState(false);
  const [saving, setSaving] = useState(false);

  const visibleDeadlines = useMemo(() => {
    if (filter === 'pending') return deadlines.filter((d) => !d.completed);
    if (filter === 'completed') return deadlines.filter((d) => d.completed);
    return deadlines;
  }, [deadlines, filter]);

  const handleQuickCapture = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = captureText.trim();
    if (!cleaned) return;
    setCapturing(true);
    try {
      const res = await apiFetch<{ message?: string }>('/api/v2/quick-capture', {
        method: 'POST',
        body: JSON.stringify({ text: cleaned }),
      });
      setCaptureText('');
      showToast(res.message || 'Captured', 'success');
      await onRefresh();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Capture failed', 'error');
    } finally {
      setCapturing(false);
    }
  };

  const handleToggle = async (dlId: string) => {
    try {
      await apiFetch(`/api/v2/deadlines/${encodeURIComponent(dlId)}/toggle`, {
        method: 'POST',
      });
      await onRefresh();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to update task', 'error');
    }
  };

  const handleDelete = async (dlId: string) => {
    try {
      await apiFetch(`/api/v2/deadlines/${encodeURIComponent(dlId)}`, {
        method: 'DELETE',
      });
      showToast('Deadline removed', 'info');
      await onRefresh();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Delete failed', 'error');
    }
  };

  const handleDeleteNote = async (noteId: string) => {
    try {
      await apiFetch(`/api/v2/quick-notes/${encodeURIComponent(noteId)}`, {
        method: 'DELETE',
      });
      await onRefresh();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to delete note', 'error');
    }
  };

  const openCreate = () => {
    setEditing(null);
    setTitle('');
    setCourse(Object.keys(courses)[0] || '');
    setDueDate('');
    setAddToCalendar(false);
    setModalOpen(true);
  };

  const openEdit = (item: DeadlineItem) => {
    setEditing(item);
    setTitle(item.title);
    setCourse(item.course || '');
    setDueDate(item.due_date || '');
    setModalOpen(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim()) return;
    setSaving(true);
    try {
      if (editing) {
        await apiFetch(`/api/v2/deadlines/${encodeURIComponent(editing.id)}`, {
          method: 'PATCH',
          body: JSON.stringify({
            title: title.trim(),
            course: course.trim(),
            due_date: dueDate.trim(),
          }),
        });
        showToast('Deadline updated', 'success');
      } else {
        await apiFetch('/api/v2/deadlines', {
          method: 'POST',
          body: JSON.stringify({
            title: title.trim(),
            course: course.trim(),
            due_date: dueDate.trim(),
            add_to_calendar: addToCalendar,
          }),
        });
        showToast(
          addToCalendar ? 'Added to tasks & calendar' : 'Deadline added',
          'success'
        );
      }
      setModalOpen(false);
      await onRefresh();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Save failed', 'error');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-4">
      {/* Quick Capture Bar */}
      <form onSubmit={handleQuickCapture} className="flex items-center gap-2">
        <span className="font-mono text-xs text-[var(--sec-text-accent)] select-none" aria-hidden="true">
          &gt;
        </span>
        <Input
          value={captureText}
          onChange={(e) => setCaptureText(e.target.value)}
          placeholder=""
          aria-label="Quick capture deadline or note"
          disabled={capturing}
        />
        <Button type="submit" variant="tonal" size="md" disabled={capturing || !captureText.trim()}>
          <Send className="h-3.5 w-3.5" />
        </Button>
      </form>

      {/* Deadlines Section */}
      <div>
        <div className="mb-3 flex items-center justify-between gap-2">
          <div className="flex items-center gap-1 rounded-full bg-[var(--bg)] p-0.5 border border-[var(--line)]">
            {(['pending', 'all', 'completed'] as const).map((f) => (
              <button
                key={f}
                type="button"
                onClick={() => setFilter(f)}
                className={`rounded-full px-3 py-1 text-xs font-medium capitalize cursor-pointer transition-colors ${
                  filter === f
                    ? 'bg-[var(--sec-soft)] text-[var(--sec-text-accent)]'
                    : 'text-[var(--text-dim)] hover:text-[var(--text)]'
                }`}
              >
                {f}
              </button>
            ))}
          </div>
          <Button variant="primary" size="sm" onClick={openCreate}>
            <Plus className="h-3.5 w-3.5" />
            Add task
          </Button>
        </div>

        {visibleDeadlines.length === 0 ? (
          <EmptyState
            title="All caught up"
            description="No deadlines in this filter. Add a task above or triage items from your inbox."
          />
        ) : (
          <div className="space-y-2 max-h-[380px] overflow-y-auto pr-1">
            {visibleDeadlines.map((dl) => (
              <div
                key={dl.id}
                className="group flex items-start gap-3 rounded-xl bg-[var(--bg)] border border-[var(--line)] px-3.5 py-2.5 hover:border-[var(--line-hi)] transition-colors"
              >
                <button
                  type="button"
                  onClick={() => handleToggle(dl.id)}
                  className={`mt-0.5 flex h-4.5 w-4.5 shrink-0 items-center justify-center rounded border cursor-pointer transition-colors ${
                    dl.completed
                      ? 'bg-[var(--ok)] border-[var(--ok)] text-[#0b0c0e]'
                      : 'border-[var(--text-dim)] hover:border-[var(--sec-border)]'
                  }`}
                  aria-label="Toggle completion"
                >
                  {dl.completed && <Check className="h-3 w-3 stroke-[3]" />}
                </button>

                <div className="min-w-0 flex-1">
                  <div
                    className={`text-sm font-medium leading-snug ${
                      dl.completed ? 'line-through text-[var(--text-dim)]' : 'text-[var(--text)]'
                    }`}
                  >
                    {dl.title}
                  </div>
                  <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-[var(--text-dim)]">
                    {dl.course && (
                      <span className="rounded bg-[var(--surface-2)] px-1.5 py-0.5 font-mono text-[11px] text-[var(--text-muted)]">
                        {dl.course}
                      </span>
                    )}
                    {getUrgencyBadge(dl.due_date, dl.completed)}
                    <span className="truncate font-time tabular">{formatDueDate(dl.due_date)}</span>
                  </div>
                </div>

                <div className="flex items-center gap-1 opacity-100 sm:opacity-0 sm:group-hover:opacity-100 transition-opacity">
                  {!dl.completed && (
                    <button
                      type="button"
                      onClick={() => {
                        globalTimer.startTaskFocus({
                          taskId: dl.id,
                          title: dl.title,
                          courseCode: dl.course || null,
                          durationSeconds: 25 * 60,
                        });
                        showToast(`Started 25m focus: ${dl.title}`, 'success');
                      }}
                      className="rounded-full p-1.5 text-[var(--text-dim)] hover:bg-[var(--sec-soft)] hover:text-[var(--sec-text-accent)] cursor-pointer"
                      aria-label={`Start focus timer for ${dl.title}`}
                      title="Start 25m focus session"
                    >
                      <Play className="h-3.5 w-3.5" />
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => openEdit(dl)}
                    className="rounded-full p-1.5 text-[var(--text-dim)] hover:bg-[var(--surface-2)] hover:text-[var(--text)] cursor-pointer"
                    aria-label="Edit deadline"
                  >
                    <Edit3 className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDelete(dl.id)}
                    className="rounded-full p-1.5 text-[var(--text-dim)] hover:bg-[var(--danger-soft)] hover:text-[var(--danger)] cursor-pointer"
                    aria-label="Delete deadline"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Quick Notes */}
      {quickNotes.length > 0 && (
        <div className="pt-3 border-t border-[var(--line)]">
          <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[var(--text-dim)]">
            <StickyNote className="h-3.5 w-3.5" />
            Scratchpad Notes ({quickNotes.length})
          </div>
          <div className="space-y-1.5 max-h-40 overflow-y-auto pr-1">
            {quickNotes.map((note) => (
              <div
                key={note.id}
                className="flex items-start justify-between gap-2 rounded-xl bg-[var(--bg)] border border-[var(--line)] px-3 py-2 text-xs text-[var(--text-muted)]"
              >
                <span className="leading-relaxed break-words">{note.content}</span>
                <button
                  type="button"
                  onClick={() => handleDeleteNote(note.id)}
                  className="rounded-full p-1 text-[var(--text-dim)] hover:text-[var(--danger)] shrink-0 cursor-pointer"
                  aria-label="Delete note"
                >
                  <Trash2 className="h-3 w-3" />
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Create / Edit Deadline Modal */}
      <Modal
        isOpen={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editing ? 'Edit Deadline' : 'New Deadline'}
        maxWidthClass="max-w-md"
        footer={
          <>
            <Button variant="ghost" size="sm" onClick={() => setModalOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" onClick={handleSave} disabled={saving}>
              {saving ? 'Saving…' : editing ? 'Save' : 'Create'}
            </Button>
          </>
        }
      >
        <form onSubmit={handleSave} className="space-y-4">
          <div>
            <label className="mb-1.5 block text-xs font-medium text-[var(--text-muted)]">Title</label>
            <Input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g., Lab 4 Submission"
              required
              autoFocus
            />
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-medium text-[var(--text-muted)]">Course</label>
            <Select value={course} onChange={(e) => setCourse(e.target.value)}>
              <option value="">General</option>
              {Object.entries(courses).map(([code, info]) => (
                <option key={code} value={code}>
                  {code} — {info.name}
                </option>
              ))}
            </Select>
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-medium text-[var(--text-muted)]">Due Date</label>
            <Input
              value={dueDate}
              onChange={(e) => setDueDate(e.target.value)}
              placeholder="YYYY-MM-DD or YYYY-MM-DDTHH:MM"
            />
          </div>
          {!editing && (
            <label className="flex items-center gap-2.5 text-xs text-[var(--text-muted)] cursor-pointer pt-1">
              <input
                type="checkbox"
                checked={addToCalendar}
                onChange={(e) => setAddToCalendar(e.target.checked)}
                className="accent-[var(--sec-accent)]"
              />
              <span>Also add to Weekly Schedule calendar</span>
            </label>
          )}
        </form>
      </Modal>
    </div>
  );
};
