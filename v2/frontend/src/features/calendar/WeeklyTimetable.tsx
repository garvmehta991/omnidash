import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  Calendar,
  ChevronLeft,
  ChevronRight,
  Copy,
  MapPin,
  Plus,
  Repeat,
  Trash2,
} from 'lucide-react';
import { apiFetch, getIstTodayIso } from '../../lib/api';
import {
  CourseMap,
  TimetableConflict,
  TimetableEventItem,
} from '../../lib/types';
import { Modal } from '../../components/ui/Modal';
import { Button, Input, Select, Textarea } from '../../components/ui/Primitives';
import { useToast } from '../../components/ui/Toast';

const DAY_NAMES = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const START_HOUR = 6;
const END_HOUR = 23;
const TOTAL_MINUTES = (END_HOUR - START_HOUR) * 60;
const PX_PER_HOUR = 52;
const PX_PER_MINUTE = PX_PER_HOUR / 60;

const CATEGORY_COLORS: Record<string, string> = {
  lecture: '#58a6ff',
  tutorial: '#9d4edd',
  lab: '#00ff88',
  practical: '#00ff88',
  study: '#6ea8fe',
  contest: '#eab308',
  exam: '#f85149',
  deadline: '#f85149',
  focus: '#3fb950',
  personal: '#a8dab5',
  ritual: '#c77dff',
  other: '#9aa1ab',
};

const CATEGORIES = [
  'lecture',
  'tutorial',
  'lab',
  'study',
  'contest',
  'exam',
  'deadline',
  'focus',
  'personal',
  'other',
];

function getMondayOfIsoDate(isoDate: string): string {
  const dt = new Date(`${isoDate}T00:00:00+05:30`);
  const day = dt.getUTCDay();
  const offset = (day + 6) % 7;
  dt.setUTCDate(dt.getUTCDate() - offset);
  return dt.toISOString().slice(0, 10);
}

function addDaysIso(isoDate: string, days: number): string {
  const dt = new Date(`${isoDate}T00:00:00Z`);
  dt.setUTCDate(dt.getUTCDate() + days);
  return dt.toISOString().slice(0, 10);
}

function formatDayNumber(isoDate: string): string {
  const dt = new Date(`${isoDate}T00:00:00Z`);
  return String(dt.getUTCDate());
}

function formatWeekRange(weekStart: string): string {
  const s = new Date(`${weekStart}T00:00:00Z`);
  const e = new Date(`${addDaysIso(weekStart, 6)}T00:00:00Z`);
  const fmt = (d: Date) =>
    d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' });
  return `${fmt(s)} – ${fmt(e)}, ${e.getUTCFullYear()}`;
}

function minutesToTimeStr(mins: number): string {
  const clamped = Math.max(0, Math.min(1439, Math.round(mins)));
  const h = Math.floor(clamped / 60);
  const m = clamped % 60;
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`;
}

function timeStrToMinutes(val: string): number | null {
  const m = /^(\d{1,2}):(\d{2})$/.exec(val.trim());
  if (!m) return null;
  const hh = Number(m[1]);
  const mm = Number(m[2]);
  if (hh < 0 || hh > 23 || mm < 0 || mm > 59) return null;
  return hh * 60 + mm;
}

interface PositionedEvent {
  event: TimetableEventItem;
  col: number;
  cols: number;
}

function layoutDayEvents(dayEvents: TimetableEventItem[]): PositionedEvent[] {
  const sorted = [...dayEvents].sort(
    (a, b) => a.start_minutes - b.start_minutes || a.end_minutes - b.end_minutes
  );
  const result: PositionedEvent[] = [];
  let cluster: TimetableEventItem[] = [];
  let clusterEnd = -1;

  const flush = (items: TimetableEventItem[]) => {
    if (!items.length) return;
    const colEnds: number[] = [];
    const assigned: Array<{ event: TimetableEventItem; col: number }> = [];
    for (const ev of items) {
      let col = colEnds.findIndex((end) => end <= ev.start_minutes);
      if (col === -1) {
        col = colEnds.length;
        colEnds.push(ev.end_minutes);
      } else {
        colEnds[col] = ev.end_minutes;
      }
      assigned.push({ event: ev, col });
    }
    const cols = Math.max(1, colEnds.length);
    for (const item of assigned) {
      result.push({ event: item.event, col: item.col, cols });
    }
  };

  for (const ev of sorted) {
    if (cluster.length > 0 && ev.start_minutes >= clusterEnd) {
      flush(cluster);
      cluster = [];
      clusterEnd = -1;
    }
    cluster.push(ev);
    clusterEnd = Math.max(clusterEnd, ev.end_minutes);
  }
  flush(cluster);
  return result;
}

interface WeeklyTimetableProps {
  courses: CourseMap;
}

export const WeeklyTimetable: React.FC<WeeklyTimetableProps> = ({ courses }) => {
  const { showToast } = useToast();
  const todayIso = useMemo(() => getIstTodayIso(), []);
  const [weekStart, setWeekStart] = useState<string>(() => getMondayOfIsoDate(todayIso));
  const [events, setEvents] = useState<TimetableEventItem[]>([]);
  const [conflicts, setConflicts] = useState<TimetableConflict[]>([]);
  const [loading, setLoading] = useState(true);

  const [modalOpen, setModalOpen] = useState(false);
  const [editingEvent, setEditingEvent] = useState<TimetableEventItem | null>(null);
  const [title, setTitle] = useState('');
  const [courseCode, setCourseCode] = useState('');
  const [category, setCategory] = useState('study');
  const [color, setColor] = useState(CATEGORY_COLORS.study);
  const [dayOfWeek, setDayOfWeek] = useState(0);
  const [eventDate, setEventDate] = useState('');
  const [startTime, setStartTime] = useState('09:00');
  const [endTime, setEndTime] = useState('10:00');
  const [isRecurring, setIsRecurring] = useState(false);
  const [location, setLocation] = useState('');
  const [instructor, setInstructor] = useState('');
  const [notes, setNotes] = useState('');
  const [saving, setSaving] = useState(false);
  const [conflictHint, setConflictHint] = useState<string | null>(null);

  const dragRef = useRef<{
    ev: TimetableEventItem;
    mode: 'move' | 'resize';
    startY: number;
    startX: number;
    origStart: number;
    origEnd: number;
    origDay: number;
    colWidth: number;
  } | null>(null);
  const [dragPreview, setDragPreview] = useState<{
    id: string;
    day: number;
    start: number;
    end: number;
  } | null>(null);

  const fetchTimetable = useCallback(async (ws: string) => {
    try {
      const data = await apiFetch<{
        events?: TimetableEventItem[];
        conflicts?: TimetableConflict[];
      }>(`/api/v2/timetable?week_start=${encodeURIComponent(ws)}`);
      setEvents(Array.isArray(data.events) ? data.events : []);
      setConflicts(Array.isArray(data.conflicts) ? data.conflicts : []);
    } catch {
      showToast('Could not load weekly timetable', 'error');
    } finally {
      setLoading(false);
    }
  }, [showToast]);

  useEffect(() => {
    fetchTimetable(weekStart);
  }, [weekStart, fetchTimetable]);

  const checkLiveConflict = useCallback(
    async (
      day: number,
      dateVal: string,
      sMins: number,
      eMins: number,
      recurring: boolean,
      excludeId?: string
    ) => {
      if (sMins >= eMins) {
        setConflictHint(null);
        return;
      }
      try {
        const res = await apiFetch<{
          has_conflict?: boolean;
          conflicts?: Array<{ title: string }>;
        }>('/api/v2/timetable/check-conflict', {
          method: 'POST',
          body: JSON.stringify({
            day_of_week: day,
            event_date: dateVal || null,
            start_minutes: sMins,
            end_minutes: eMins,
            is_recurring: recurring,
            exclude_id: excludeId || null,
          }),
        });
        if (res.has_conflict && res.conflicts?.length) {
          setConflictHint(
            `Overlaps with ${res.conflicts.map((c) => c.title).join(', ')}`
          );
        } else {
          setConflictHint(null);
        }
      } catch {
        setConflictHint(null);
      }
    },
    []
  );

  const openCreateModal = (dayIdx: number, startMins = 540) => {
    const dateStr = addDaysIso(weekStart, dayIdx);
    const endMins = Math.min(1440, startMins + 60);
    setEditingEvent(null);
    setTitle('');
    setCourseCode('');
    setCategory('study');
    setColor(CATEGORY_COLORS.study);
    setDayOfWeek(dayIdx);
    setEventDate(dateStr);
    setStartTime(minutesToTimeStr(startMins));
    setEndTime(minutesToTimeStr(endMins));
    setIsRecurring(false);
    setLocation('');
    setInstructor('');
    setNotes('');
    setConflictHint(null);
    setModalOpen(true);
    checkLiveConflict(dayIdx, dateStr, startMins, endMins, false);
  };

  const openEditModal = (ev: TimetableEventItem) => {
    setEditingEvent(ev);
    setTitle(ev.title);
    setCourseCode(ev.course_code || '');
    const cat = (ev.category || 'study').toLowerCase();
    setCategory(cat);
    setColor(ev.color || CATEGORY_COLORS[cat] || CATEGORY_COLORS.study);
    setDayOfWeek(ev.day_of_week);
    setEventDate(ev.event_date || addDaysIso(weekStart, ev.day_of_week));
    setStartTime(minutesToTimeStr(ev.start_minutes));
    setEndTime(minutesToTimeStr(ev.end_minutes));
    setIsRecurring(Boolean(ev.is_recurring));
    setLocation(ev.location || '');
    setInstructor(ev.instructor || '');
    setNotes(ev.notes || '');
    setConflictHint(null);
    setModalOpen(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    const sMins = timeStrToMinutes(startTime);
    const eMins = timeStrToMinutes(endTime);
    if (!title.trim() || sMins === null || eMins === null || sMins >= eMins) {
      showToast('Provide a valid title and start/end time range', 'error');
      return;
    }

    setSaving(true);
    try {
      const payload = {
        title: title.trim(),
        course_code: courseCode.trim() || null,
        category,
        color,
        day_of_week: dayOfWeek,
        event_date: isRecurring ? null : eventDate || addDaysIso(weekStart, dayOfWeek),
        start_minutes: sMins,
        end_minutes: eMins,
        is_recurring: isRecurring,
        location: location.trim() || null,
        instructor: instructor.trim() || null,
        notes: notes.trim() || null,
      };
      if (editingEvent) {
        await apiFetch(`/api/v2/timetable/events/${encodeURIComponent(editingEvent.id)}`, {
          method: 'PATCH',
          body: JSON.stringify(payload),
        });
        showToast('Event updated', 'success');
      } else {
        await apiFetch('/api/v2/timetable/events', {
          method: 'POST',
          body: JSON.stringify(payload),
        });
        showToast('Event added to timetable', 'success');
      }
      setModalOpen(false);
      await fetchTimetable(weekStart);
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to save event', 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!editingEvent) return;
    setSaving(true);
    try {
      await apiFetch(`/api/v2/timetable/events/${encodeURIComponent(editingEvent.id)}`, {
        method: 'DELETE',
      });
      showToast('Event deleted', 'info');
      setModalOpen(false);
      await fetchTimetable(weekStart);
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to delete event', 'error');
    } finally {
      setSaving(false);
    }
  };

  // Drag / Resize handlers
  useEffect(() => {
    const onMove = (e: PointerEvent) => {
      const d = dragRef.current;
      if (!d) return;
      const dy = e.clientY - d.startY;
      const deltaMins = Math.round(dy / PX_PER_MINUTE / 15) * 15;
      if (d.mode === 'resize') {
        const nextEnd = Math.max(d.origStart + 15, Math.min(1440, d.origEnd + deltaMins));
        setDragPreview({ id: d.ev.id, day: d.origDay, start: d.origStart, end: nextEnd });
      } else {
        const dx = e.clientX - d.startX;
        const dayShift = d.colWidth > 0 ? Math.round(dx / d.colWidth) : 0;
        const nextDay = Math.max(0, Math.min(6, d.origDay + dayShift));
        const dur = d.origEnd - d.origStart;
        const nextStart = Math.max(0, Math.min(1440 - dur, d.origStart + deltaMins));
        setDragPreview({ id: d.ev.id, day: nextDay, start: nextStart, end: nextStart + dur });
      }
    };

    const onUp = async () => {
      const d = dragRef.current;
      if (!d) return;
      dragRef.current = null;
      setDragPreview((current) => {
        if (
          current &&
          (current.day !== d.origDay ||
            current.start !== d.origStart ||
            current.end !== d.origEnd)
        ) {
          const nextDate = d.ev.is_recurring ? null : addDaysIso(weekStart, current.day);
          apiFetch(`/api/v2/timetable/events/${encodeURIComponent(d.ev.id)}`, {
            method: 'PATCH',
            body: JSON.stringify({
              day_of_week: current.day,
              event_date: nextDate,
              start_minutes: current.start,
              end_minutes: current.end,
            }),
          })
            .then(() => fetchTimetable(weekStart))
            .catch(() => showToast('Failed to update event timing', 'error'));
        }
        return null;
      });
    };

    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', onUp);
    return () => {
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onUp);
    };
  }, [fetchTimetable, showToast, weekStart]);

  const startDrag = (
    e: React.PointerEvent,
    ev: TimetableEventItem,
    mode: 'move' | 'resize'
  ) => {
    if (e.button !== 0) return;
    e.stopPropagation();
    const gridEl = (e.currentTarget as HTMLElement).closest('[data-day-col]') as HTMLElement | null;
    dragRef.current = {
      ev,
      mode,
      startX: e.clientX,
      startY: e.clientY,
      origStart: ev.start_minutes,
      origEnd: ev.end_minutes,
      origDay: ev.day_of_week,
      colWidth: gridEl ? gridEl.getBoundingClientRect().width : 120,
    };
  };

  const hours = useMemo(
    () => Array.from({ length: END_HOUR - START_HOUR + 1 }, (_, i) => START_HOUR + i),
    []
  );

  const eventsByDay = useMemo(() => {
    const map: Record<number, TimetableEventItem[]> = {
      0: [],
      1: [],
      2: [],
      3: [],
      4: [],
      5: [],
      6: [],
    };
    for (const ev of events) {
      const preview = dragPreview && dragPreview.id === ev.id ? dragPreview : null;
      const day = preview ? preview.day : ev.day_of_week;
      const normalized = preview
        ? { ...ev, day_of_week: preview.day, start_minutes: preview.start, end_minutes: preview.end }
        : ev;
      if (map[day]) map[day].push(normalized);
    }
    return map;
  }, [dragPreview, events]);

  const now = new Date();
  const istParts = new Intl.DateTimeFormat('en-GB', {
    timeZone: 'Asia/Kolkata',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).formatToParts(now);
  const nowMins =
    Number(istParts.find((p) => p.type === 'hour')?.value || 0) * 60 +
    Number(istParts.find((p) => p.type === 'minute')?.value || 0);
  const nowLineTop = (nowMins - START_HOUR * 60) * PX_PER_MINUTE;

  const copyIcsUrl = async () => {
    const url = `${window.location.origin}/calendar.ics`;
    try {
      await navigator.clipboard.writeText(url);
      showToast('Calendar .ics URL copied to clipboard', 'success');
    } catch {
      showToast(url, 'info');
    }
  };

  return (
    <div className="rounded-2xl bg-[var(--surface)] border border-[var(--line)] overflow-hidden flex flex-col">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-4 border-b border-[var(--line)]">
        <div className="flex items-center gap-3">
          <div className="rounded-xl bg-[var(--sec-soft)] p-2 text-[var(--sec-text-accent)]">
            <Calendar className="h-4 w-4" />
          </div>
          <div>
            <h2 className="text-base font-semibold text-[var(--text)]">Weekly Schedule</h2>
            <p className="text-xs text-[var(--text-dim)]">{formatWeekRange(weekStart)}</p>
          </div>
          {conflicts.length > 0 && (
            <span className="inline-flex items-center gap-1 rounded-full bg-[var(--warn-soft)] px-2.5 py-0.5 text-xs font-medium text-[var(--warn)]">
              <AlertTriangle className="h-3 w-3" />
              {conflicts.length} overlap{conflicts.length > 1 ? 's' : ''}
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex items-center rounded-full border border-[var(--line-hi)] bg-[var(--bg)] p-0.5">
            <button
              type="button"
              onClick={() => setWeekStart((w) => addDaysIso(w, -7))}
              className="rounded-full p-1.5 text-[var(--text-muted)] hover:bg-[var(--surface-2)] hover:text-[var(--text)] cursor-pointer"
              aria-label="Previous week"
            >
              <ChevronLeft className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={() => setWeekStart(getMondayOfIsoDate(getIstTodayIso()))}
              className="px-3 py-1 text-xs font-medium text-[var(--text)] hover:text-[var(--sec-text-accent)] cursor-pointer"
            >
              Today
            </button>
            <button
              type="button"
              onClick={() => setWeekStart((w) => addDaysIso(w, 7))}
              className="rounded-full p-1.5 text-[var(--text-muted)] hover:bg-[var(--surface-2)] hover:text-[var(--text)] cursor-pointer"
              aria-label="Next week"
            >
              <ChevronRight className="h-4 w-4" />
            </button>
          </div>

          <Button variant="ghost" size="sm" onClick={copyIcsUrl} title="Copy ICS calendar feed URL">
            <Copy className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">.ics</span>
          </Button>
          <Button variant="primary" size="sm" onClick={() => openCreateModal(0, 540)}>
            <Plus className="h-3.5 w-3.5" />
            <span>New event</span>
          </Button>
        </div>
      </div>

      {/* Calendar Grid */}
      <div className="overflow-x-auto">
        <div className="min-w-[700px]">
          {/* Day Headers */}
          <div className="grid grid-cols-[56px_repeat(7,minmax(0,1fr))] border-b border-[var(--line)] bg-[var(--surface-2)]">
            <div className="py-2.5 text-center text-[11px] font-mono text-[var(--text-dim)]">IST</div>
            {DAY_NAMES.map((dayName, idx) => {
              const dateIso = addDaysIso(weekStart, idx);
              const isToday = dateIso === todayIso;
              return (
                <div
                  key={dayName}
                  className="py-2.5 text-center border-l border-[var(--line)]"
                >
                  <div className={`text-[11px] font-medium ${isToday ? 'text-[var(--sec-text-accent)]' : 'text-[var(--text-dim)]'}`}>
                    {dayName}
                  </div>
                  <div
                    className={`mx-auto mt-0.5 flex h-7 w-7 items-center justify-center rounded-full text-xs font-semibold tabular ${
                      isToday ? 'bg-[var(--sec-accent)] text-[var(--sec-on-accent)]' : 'text-[var(--text)]'
                    }`}
                  >
                    {formatDayNumber(dateIso)}
                  </div>
                </div>
              );
            })}
          </div>

          {/* Time Grid Body */}
          <div
            className="relative grid grid-cols-[56px_repeat(7,minmax(0,1fr))] select-none overflow-y-auto max-h-[600px]"
          >
            {/* Time Axis */}
            <div
              className="relative border-r border-[var(--line)] bg-[var(--surface-2)]/50"
              style={{ height: TOTAL_MINUTES * PX_PER_MINUTE }}
            >
              {hours.slice(0, -1).map((hr) => (
                <div
                  key={hr}
                  className="absolute right-2 -translate-y-2 text-[11px] font-mono text-[var(--text-dim)]"
                  style={{ top: (hr - START_HOUR) * PX_PER_HOUR }}
                >
                  {String(hr).padStart(2, '0')}:00
                </div>
              ))}
            </div>

            {/* Day Columns */}
            {DAY_NAMES.map((dayName, dayIdx) => {
              const dateIso = addDaysIso(weekStart, dayIdx);
              const isToday = dateIso === todayIso;
              const positioned = layoutDayEvents(eventsByDay[dayIdx] || []);

              return (
                <div
                  key={dayName}
                  data-day-col={dayIdx}
                  className={`relative border-l border-[var(--line)] ${
                    isToday ? 'bg-[var(--sec-soft)]/30' : ''
                  }`}
                  style={{ height: TOTAL_MINUTES * PX_PER_MINUTE }}
                >
                  {/* Hour Clickable Slots */}
                  {hours.slice(0, -1).map((hr) => (
                    <div
                      key={hr}
                      onClick={() => openCreateModal(dayIdx, hr * 60)}
                      className="border-b border-[var(--line)]/60 hover:bg-[var(--surface-2)]/45 transition-colors cursor-pointer"
                      style={{ height: PX_PER_HOUR }}
                      title={`Add event on ${dayName} at ${String(hr).padStart(2, '0')}:00`}
                    />
                  ))}

                  {/* Current Time Indicator */}
                  {isToday && nowLineTop >= 0 && nowLineTop <= TOTAL_MINUTES * PX_PER_MINUTE && (
                    <div
                      className="pointer-events-none absolute left-0 right-0 z-20 flex items-center"
                      style={{ top: nowLineTop }}
                    >
                      <span className="h-2.5 w-2.5 -ml-1.5 rounded-full bg-[var(--danger)]" />
                      <div className="h-[2px] flex-1 bg-[var(--danger)]" />
                    </div>
                  )}

                  {/* Event Cards */}
                  {positioned.map(({ event: ev, col, cols }) => {
                    const top = Math.max(0, (ev.start_minutes - START_HOUR * 60) * PX_PER_MINUTE);
                    const rawH = (ev.end_minutes - ev.start_minutes) * PX_PER_MINUTE;
                    const height = Math.max(22, rawH - 2);
                    const evColor = ev.color || CATEGORY_COLORS[ev.category] || '#00ff88';
                    const widthPct = 100 / cols;
                    const leftPct = col * widthPct;

                    return (
                      <div
                        key={ev.id}
                        onPointerDown={(e) => startDrag(e, ev, 'move')}
                        onClick={(e) => {
                          e.stopPropagation();
                          openEditModal(ev);
                        }}
                        style={{
                          top,
                          height,
                          left: `calc(${leftPct}% + 2px)`,
                          width: `calc(${widthPct}% - 4px)`,
                          backgroundColor: `${evColor}22`,
                          borderLeft: `3px solid ${evColor}`,
                        }}
                        className="absolute z-10 rounded-lg px-2 py-1 text-left overflow-hidden cursor-grab active:cursor-grabbing hover:brightness-110 transition-all shadow-sm"
                      >
                        <div className="flex items-center justify-between gap-1">
                          <span className="text-xs font-semibold text-[var(--text)] truncate">
                            {ev.title}
                          </span>
                          {ev.is_recurring && (
                            <Repeat className="h-3 w-3 shrink-0 text-[var(--text-muted)]" />
                          )}
                        </div>
                        {height >= 36 && (
                          <div className="text-[11px] font-mono text-[var(--text-muted)] truncate">
                            {minutesToTimeStr(ev.start_minutes)}–{minutesToTimeStr(ev.end_minutes)}
                            {ev.course_code ? ` · ${ev.course_code}` : ''}
                          </div>
                        )}
                        {height >= 54 && ev.location && (
                          <div className="mt-0.5 flex items-center gap-1 text-[10px] text-[var(--text-dim)] truncate">
                            <MapPin className="h-2.5 w-2.5 shrink-0" />
                            <span className="truncate">{ev.location}</span>
                          </div>
                        )}
                        {/* Resize Handle */}
                        <div
                          onPointerDown={(e) => startDrag(e, ev, 'resize')}
                          className="absolute bottom-0 left-0 right-0 h-2 cursor-ns-resize"
                        />
                      </div>
                    );
                  })}
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {loading && (
        <div className="px-5 py-2 text-xs text-[var(--text-dim)] border-t border-[var(--line)]">
          Loading timetable…
        </div>
      )}

      {/* Event Modal */}
      <Modal
        isOpen={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editingEvent ? 'Edit Event' : 'New Timetable Event'}
        subtitle="Changes sync directly with your weekly calendar"
        maxWidthClass="max-w-lg"
        footer={
          <div className="w-full flex items-center justify-between gap-2">
            <div>
              {editingEvent && (
                <Button variant="danger" size="sm" onClick={handleDelete} disabled={saving}>
                  <Trash2 className="h-3.5 w-3.5" />
                  Delete
                </Button>
              )}
            </div>
            <div className="flex items-center gap-2">
              <Button variant="ghost" size="sm" onClick={() => setModalOpen(false)}>
                Cancel
              </Button>
              <Button
                variant="primary"
                size="sm"
                onClick={handleSave}
                disabled={saving}
              >
                {saving ? 'Saving…' : editingEvent ? 'Save changes' : 'Create event'}
              </Button>
            </div>
          </div>
        }
      >
        <form onSubmit={handleSave} className="space-y-4">
          {conflictHint && (
            <div className="flex items-center gap-2 rounded-xl bg-[var(--warn-soft)] border border-[var(--warn)]/40 px-3.5 py-2 text-xs text-[var(--warn)]">
              <AlertTriangle className="h-4 w-4 shrink-0" />
              <span>{conflictHint}</span>
            </div>
          )}

          <div>
            <label className="mb-1.5 block text-xs font-medium text-[var(--text-muted)]">Title</label>
            <Input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g., Algorithms Lecture"
              required
              autoFocus
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-[var(--text-muted)]">Category</label>
              <Select
                value={category}
                onChange={(e) => {
                  const next = e.target.value;
                  setCategory(next);
                  setColor(CATEGORY_COLORS[next] || '#00ff88');
                }}
              >
                {CATEGORIES.map((c) => (
                  <option key={c} value={c}>
                    {c.charAt(0).toUpperCase() + c.slice(1)}
                  </option>
                ))}
              </Select>
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-medium text-[var(--text-muted)]">Course</label>
              <Select value={courseCode} onChange={(e) => setCourseCode(e.target.value)}>
                <option value="">None</option>
                {Object.entries(courses).map(([code, info]) => (
                  <option key={code} value={code}>
                    {code} — {info.name}
                  </option>
                ))}
              </Select>
            </div>
          </div>

          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-[var(--text-muted)]">Day</label>
              <Select
                value={dayOfWeek}
                onChange={(e) => {
                  const d = Number(e.target.value);
                  setDayOfWeek(d);
                  const nextDate = addDaysIso(weekStart, d);
                  setEventDate(nextDate);
                  const sM = timeStrToMinutes(startTime) ?? 540;
                  const eM = timeStrToMinutes(endTime) ?? 600;
                  checkLiveConflict(d, nextDate, sM, eM, isRecurring, editingEvent?.id);
                }}
              >
                {DAY_NAMES.map((d, idx) => (
                  <option key={d} value={idx}>
                    {d}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-[var(--text-muted)]">Start</label>
              <Input
                type="time"
                value={startTime}
                onChange={(e) => setStartTime(e.target.value)}
              />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-[var(--text-muted)]">End</label>
              <Input
                type="time"
                value={endTime}
                onChange={(e) => setEndTime(e.target.value)}
              />
            </div>
          </div>

          <div className="flex items-center justify-between gap-3 rounded-xl bg-[var(--surface)] border border-[var(--line-hi)] px-3.5 py-2.5">
            <label className="flex items-center gap-2.5 text-sm text-[var(--text)] cursor-pointer">
              <input
                type="checkbox"
                checked={isRecurring}
                onChange={(e) => setIsRecurring(e.target.checked)}
                className="accent-[var(--sec-accent)]"
              />
              <span>Repeat weekly</span>
            </label>
            <div className="flex items-center gap-2">
              <span className="text-xs text-[var(--text-dim)]">Color</span>
              <input
                type="color"
                value={color}
                onChange={(e) => setColor(e.target.value)}
                className="h-6 w-8 cursor-pointer rounded border-0 bg-transparent p-0"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-[var(--text-muted)]">Location</label>
              <Input
                value={location}
                onChange={(e) => setLocation(e.target.value)}
                placeholder="Room / Link"
              />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-[var(--text-muted)]">Instructor</label>
              <Input
                value={instructor}
                onChange={(e) => setInstructor(e.target.value)}
                placeholder="Optional"
              />
            </div>
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium text-[var(--text-muted)]">Notes</label>
            <Textarea
              rows={2}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Optional details..."
            />
          </div>
        </form>
      </Modal>
    </div>
  );
};
