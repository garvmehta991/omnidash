import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  Calendar,
  ChevronLeft,
  ChevronRight,
  Clock,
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
import { Button, Input, Select, Textarea, WorkspaceSkeleton } from '../../components/ui/Primitives';
import { useToast } from '../../components/ui/Toast';

type CalendarViewMode = 'default' | 'day' | 'week' | 'month' | 'schedule';

interface LegacySlotInfo {
  slot_id: string;
  time: string;
  full_time: string;
  start_minutes: number;
  end_minutes: number;
  is_lunch?: boolean;
}

interface LegacyCell {
  type: string;
  type_label: string;
  raw: string;
  course: string;
  room?: string;
  badge_color: string;
}

interface LegacyGridRow {
  slot: LegacySlotInfo;
  cells: Record<string, LegacyCell>;
}

const DAY_NAMES = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const START_HOUR = 0;
const END_HOUR = 24;
const TOTAL_MINUTES = (END_HOUR - START_HOUR) * 60;
const PX_PER_HOUR = 52;
const PX_PER_MINUTE = PX_PER_HOUR / 60;
const INITIAL_SCROLL_HOUR = 7.5;

const VIEW_MODES: Array<{ id: CalendarViewMode; label: string }> = [
  { id: 'default', label: 'Default' },
  { id: 'day', label: 'Day' },
  { id: 'week', label: 'Week' },
  { id: 'month', label: 'Month' },
  { id: 'schedule', label: 'Schedule' },
];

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
  const dt = new Date(`${isoDate}T00:00:00Z`);
  const day = dt.getUTCDay();
  const offset = (day + 6) % 7;
  dt.setUTCDate(dt.getUTCDate() - offset);
  return dt.toISOString().slice(0, 10);
}

function getWeekdayIndex(isoDate: string): number {
  const dt = new Date(`${isoDate}T00:00:00Z`);
  return (dt.getUTCDay() + 6) % 7;
}

function addDaysIso(isoDate: string, days: number): string {
  const dt = new Date(`${isoDate}T00:00:00Z`);
  dt.setUTCDate(dt.getUTCDate() + days);
  return dt.toISOString().slice(0, 10);
}

function addMonthsIso(isoDate: string, deltaMonths: number): string {
  const dt = new Date(`${isoDate.slice(0, 7)}-01T00:00:00Z`);
  dt.setUTCMonth(dt.getUTCMonth() + deltaMonths);
  return dt.toISOString().slice(0, 10);
}

function getMonthGridBounds(anchorIso: string): {
  monthStart: string;
  monthIndex: number;
  year: number;
  gridStart: string;
  gridEnd: string;
  days: string[];
} {
  const base = new Date(`${anchorIso.slice(0, 7)}-01T00:00:00Z`);
  const year = base.getUTCFullYear();
  const monthIndex = base.getUTCMonth();
  const monthStart = base.toISOString().slice(0, 10);
  const gridStart = getMondayOfIsoDate(monthStart);
  const days = Array.from({ length: 42 }, (_, idx) => addDaysIso(gridStart, idx));
  const gridEnd = days[days.length - 1];
  return { monthStart, monthIndex, year, gridStart, gridEnd, days };
}

function formatDayNumber(isoDate: string): string {
  const dt = new Date(`${isoDate}T00:00:00Z`);
  return String(dt.getUTCDate());
}

function formatSingleDayLabel(isoDate: string): string {
  const dt = new Date(`${isoDate}T00:00:00Z`);
  return dt.toLocaleDateString('en-US', {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    timeZone: 'UTC',
  });
}

function formatMonthLabel(isoDate: string): string {
  const dt = new Date(`${isoDate.slice(0, 7)}-01T00:00:00Z`);
  return dt.toLocaleDateString('en-US', {
    month: 'long',
    year: 'numeric',
    timeZone: 'UTC',
  });
}

function formatWeekRange(weekStart: string): string {
  const s = new Date(`${weekStart}T00:00:00Z`);
  const e = new Date(`${addDaysIso(weekStart, 6)}T00:00:00Z`);
  const fmt = (d: Date) =>
    d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' });
  return `${fmt(s)} – ${fmt(e)}, ${e.getUTCFullYear()}`;
}

function formatAgendaRange(startIso: string, endIso: string): string {
  const s = new Date(`${startIso}T00:00:00Z`);
  const e = new Date(`${endIso}T00:00:00Z`);
  const fmt = (d: Date) =>
    d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' });
  return `${fmt(s)} – ${fmt(e)}`;
}

function minutesToTimeStr(mins: number): string {
  const clamped = Math.max(0, Math.min(1440, Math.round(mins)));
  if (clamped === 1440) return '24:00';
  const h = Math.floor(clamped / 60);
  const m = clamped % 60;
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`;
}

function timeStrToMinutes(val: string): number | null {
  const m = /^(\d{1,2}):(\d{2})$/.exec(val.trim());
  if (!m) return null;
  const hh = Number(m[1]);
  const mm = Number(m[2]);
  if (hh === 24 && mm === 0) return 1440;
  if (hh < 0 || hh > 23 || mm < 0 || mm > 59) return null;
  return hh * 60 + mm;
}

function eventOccursOnDate(ev: TimetableEventItem, dateIso: string): boolean {
  if (ev.is_recurring) {
    if (ev.event_date && dateIso < ev.event_date) return false;
    return ev.day_of_week === getWeekdayIndex(dateIso);
  }
  if (ev.event_date) return ev.event_date === dateIso;
  return ev.day_of_week === getWeekdayIndex(dateIso);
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
  refreshToken?: number;
}

export const WeeklyTimetable: React.FC<WeeklyTimetableProps> = ({
  courses,
  refreshToken = 0,
}) => {
  const { showToast } = useToast();
  const todayIso = useMemo(() => getIstTodayIso(), []);
  const [viewMode, setViewMode] = useState<CalendarViewMode>(() => {
    try {
      const saved = localStorage.getItem('omnidash_calendar_view');
      if (
        saved === 'default' ||
        saved === 'day' ||
        saved === 'week' ||
        saved === 'month' ||
        saved === 'schedule'
      ) {
        return saved;
      }
    } catch {
      // ignore
    }
    return 'week';
  });
  const [anchorDate, setAnchorDate] = useState<string>(todayIso);
  const weekStart = useMemo(() => getMondayOfIsoDate(anchorDate), [anchorDate]);

  const [events, setEvents] = useState<TimetableEventItem[]>([]);
  const [conflicts, setConflicts] = useState<TimetableConflict[]>([]);
  const [legacyDays, setLegacyDays] = useState<string[]>([]);
  const [legacyGrid, setLegacyGrid] = useState<LegacyGridRow[]>([]);
  const [activeDayName, setActiveDayName] = useState<string | null>(null);
  const [activeSlotId, setActiveSlotId] = useState<string | null>(null);
  const [nextSlotId, setNextSlotId] = useState<string | null>(null);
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

  const scrollBodyRef = useRef<HTMLDivElement | null>(null);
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

  const monthMeta = useMemo(() => getMonthGridBounds(anchorDate), [anchorDate]);
  const agendaEnd = useMemo(() => addDaysIso(anchorDate, 29), [anchorDate]);

  const changeViewMode = (next: CalendarViewMode) => {
    setViewMode(next);
    try {
      localStorage.setItem('omnidash_calendar_view', next);
    } catch {
      // ignore
    }
  };

  const fetchTimetable = useCallback(async () => {
    try {
      if (viewMode === 'month') {
        const data = await apiFetch<{
          events?: TimetableEventItem[];
          conflicts?: TimetableConflict[];
        }>(
          `/api/v2/timetable/events?start_date=${encodeURIComponent(
            monthMeta.gridStart
          )}&end_date=${encodeURIComponent(monthMeta.gridEnd)}`
        );
        setEvents(Array.isArray(data.events) ? data.events : []);
        setConflicts(Array.isArray(data.conflicts) ? data.conflicts : []);
      } else if (viewMode === 'schedule') {
        const data = await apiFetch<{
          events?: TimetableEventItem[];
          conflicts?: TimetableConflict[];
        }>(
          `/api/v2/timetable/events?start_date=${encodeURIComponent(
            anchorDate
          )}&end_date=${encodeURIComponent(agendaEnd)}`
        );
        setEvents(Array.isArray(data.events) ? data.events : []);
        setConflicts(Array.isArray(data.conflicts) ? data.conflicts : []);
      } else {
        const data = await apiFetch<{
          events?: TimetableEventItem[];
          conflicts?: TimetableConflict[];
          days?: string[];
          grid?: LegacyGridRow[];
          active_day?: string;
          active_slot_id?: string | null;
          next_slot_id?: string | null;
        }>(`/api/v2/timetable?week_start=${encodeURIComponent(weekStart)}`);
        setEvents(Array.isArray(data.events) ? data.events : []);
        setConflicts(Array.isArray(data.conflicts) ? data.conflicts : []);
        if (Array.isArray(data.days)) setLegacyDays(data.days);
        if (Array.isArray(data.grid)) setLegacyGrid(data.grid);
        setActiveDayName(data.active_day ?? null);
        setActiveSlotId(data.active_slot_id ?? null);
        setNextSlotId(data.next_slot_id ?? null);
      }
    } catch {
      showToast('Could not load calendar schedule', 'error');
    } finally {
      setLoading(false);
    }
  }, [agendaEnd, anchorDate, monthMeta.gridEnd, monthMeta.gridStart, showToast, viewMode, weekStart]);

  useEffect(() => {
    fetchTimetable();
  }, [fetchTimetable, refreshToken]);

  useEffect(() => {
    if ((viewMode === 'week' || viewMode === 'day') && scrollBodyRef.current) {
      scrollBodyRef.current.scrollTop = INITIAL_SCROLL_HOUR * PX_PER_HOUR;
    }
  }, [viewMode]);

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

  const openCreateModal = (dayIdx: number, startMins = 540, explicitDate?: string) => {
    const dateStr = explicitDate || addDaysIso(weekStart, dayIdx);
    const resolvedDayIdx = explicitDate ? getWeekdayIndex(explicitDate) : dayIdx;
    const endMins = Math.min(1440, startMins + 60);
    setEditingEvent(null);
    setTitle('');
    setCourseCode('');
    setCategory('study');
    setColor(CATEGORY_COLORS.study);
    setDayOfWeek(resolvedDayIdx);
    setEventDate(dateStr);
    setStartTime(minutesToTimeStr(startMins));
    setEndTime(minutesToTimeStr(endMins));
    setIsRecurring(false);
    setLocation('');
    setInstructor('');
    setNotes('');
    setConflictHint(null);
    setModalOpen(true);
    checkLiveConflict(resolvedDayIdx, dateStr, startMins, endMins, false);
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
      await fetchTimetable();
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
      await fetchTimetable();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to delete event', 'error');
    } finally {
      setSaving(false);
    }
  };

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
        const dayShift = d.colWidth > 0 && viewMode === 'week' ? Math.round(dx / d.colWidth) : 0;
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
            .then(() => fetchTimetable())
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
  }, [fetchTimetable, showToast, viewMode, weekStart]);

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

  const stepPeriod = (dir: -1 | 1) => {
    if (viewMode === 'day') setAnchorDate((d) => addDaysIso(d, dir));
    else if (viewMode === 'week') setAnchorDate((d) => addDaysIso(d, dir * 7));
    else if (viewMode === 'month') setAnchorDate((d) => addMonthsIso(d, dir));
    else if (viewMode === 'schedule') setAnchorDate((d) => addDaysIso(d, dir * 14));
  };

  const headerSubtitle = useMemo(() => {
    if (viewMode === 'default') return 'Academic Class Schedule · Mon–Fri';
    if (viewMode === 'day') return formatSingleDayLabel(anchorDate);
    if (viewMode === 'month') return formatMonthLabel(anchorDate);
    if (viewMode === 'schedule') return formatAgendaRange(anchorDate, agendaEnd);
    return formatWeekRange(weekStart);
  }, [agendaEnd, anchorDate, viewMode, weekStart]);

  const agendaDays = useMemo(() => {
    if (viewMode !== 'schedule') return [];
    const list: Array<{ dateIso: string; items: TimetableEventItem[] }> = [];
    for (let i = 0; i < 30; i++) {
      const dateIso = addDaysIso(anchorDate, i);
      const dayItems = events
        .filter((ev) => eventOccursOnDate(ev, dateIso))
        .sort((a, b) => a.start_minutes - b.start_minutes);
      if (dayItems.length > 0) {
        list.push({ dateIso, items: dayItems });
      }
    }
    return list;
  }, [anchorDate, events, viewMode]);

  const visibleColumns = useMemo(() => {
    if (viewMode === 'day') {
      const idx = getWeekdayIndex(anchorDate);
      return [{ dayIdx: idx, dayName: DAY_NAMES[idx], dateIso: anchorDate }];
    }
    return DAY_NAMES.map((dayName, dayIdx) => ({
      dayIdx,
      dayName,
      dateIso: addDaysIso(weekStart, dayIdx),
    }));
  }, [anchorDate, viewMode, weekStart]);

  return (
    <div className="rounded-xl bg-[var(--surface-1)] border border-[var(--line)] shadow-[var(--shadow-card)] overflow-hidden flex flex-col">
      {/* Terminal Calendar Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3.5 border-b border-[var(--line)]">
        <div className="flex items-center gap-3 min-w-0">
          <div className="rounded-md bg-[var(--sec-soft)] border border-[var(--sec-border)] p-2 text-[var(--sec-text-accent)] shrink-0">
            <Calendar className="h-4 w-4" />
          </div>
          <div className="min-w-0">
            <h2 className="text-base font-semibold text-[var(--text)] leading-tight">Schedule</h2>
            <p className="font-time tabular text-xs text-[var(--text-dim)] truncate">
              {headerSubtitle}
            </p>
          </div>
          {viewMode !== 'default' && conflicts.length > 0 && (
            <span className="inline-flex items-center gap-1 rounded-md bg-[var(--warn-soft)] border border-[var(--warn)]/30 px-2 py-0.5 text-xs font-medium text-[var(--warn)]">
              <AlertTriangle className="h-3 w-3" />
              <span className="font-time tabular">
                {conflicts.length} overlap{conflicts.length > 1 ? 's' : ''}
              </span>
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2 max-w-full">
          {/* Google Calendar-inspired View Mode Switcher */}
          <div
            role="tablist"
            aria-label="Calendar view mode"
            className="inline-flex max-w-full overflow-x-auto items-center rounded-lg border border-[var(--line)] bg-[var(--surface-2)] shadow-[var(--shadow-tile)] p-0.5"
          >
            {VIEW_MODES.map((m) => {
              const active = viewMode === m.id;
              return (
                <button
                  key={m.id}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  onClick={() => changeViewMode(m.id)}
                  className={`rounded px-2.5 py-1 text-xs font-medium transition-colors cursor-pointer ${
                    active
                      ? 'bg-[var(--sec-soft)] text-[var(--sec-text-accent)]'
                      : 'text-[var(--text-dim)] hover:text-[var(--text)]'
                  }`}
                >
                  {m.label}
                </button>
              );
            })}
          </div>

          {viewMode !== 'default' && (
            <div className="inline-flex items-center rounded-lg border border-[var(--line-hi)] bg-[var(--surface-2)] p-0.5">
              <button
                type="button"
                onClick={() => stepPeriod(-1)}
                className="rounded p-1.5 text-[var(--text-muted)] hover:bg-[var(--surface-2)] hover:text-[var(--text)] cursor-pointer"
                aria-label="Previous period"
              >
                <ChevronLeft className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                onClick={() => setAnchorDate(getIstTodayIso())}
                className="px-2.5 py-1 text-xs font-medium text-[var(--text)] hover:text-[var(--sec-text-accent)] cursor-pointer"
              >
                Today
              </button>
              <button
                type="button"
                onClick={() => stepPeriod(1)}
                className="rounded p-1.5 text-[var(--text-muted)] hover:bg-[var(--surface-2)] hover:text-[var(--text)] cursor-pointer"
                aria-label="Next period"
              >
                <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>
          )}

          <Button
            variant="primary"
            size="sm"
            onClick={() =>
              openCreateModal(
                getWeekdayIndex(anchorDate),
                540,
                viewMode === 'day' ? anchorDate : undefined
              )
            }
          >
            <Plus className="h-3.5 w-3.5" />
            <span>New event</span>
          </Button>
        </div>
      </div>

      {/* VIEW 1: DEFAULT ACADEMIC TIMETABLE MATRIX */}
      {viewMode === 'default' && (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[680px] border-collapse text-left">
            <thead>
              <tr className="border-b border-[var(--line)] bg-[var(--surface-2)]/70">
                <th className="w-28 px-3 py-2.5 text-[11px] font-mono uppercase tracking-wider text-[var(--text-dim)]">
                  Slot (IST)
                </th>
                {(legacyDays.length ? legacyDays : ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday']).map(
                  (d) => {
                    const isTodayDay = activeDayName === d;
                    return (
                      <th
                        key={d}
                        className={`px-3 py-2.5 text-xs font-semibold border-l border-[var(--line)] ${
                          isTodayDay ? 'text-[var(--sec-text-accent)] bg-[var(--sec-soft)]/35' : 'text-[var(--text)]'
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span>{d}</span>
                          {isTodayDay && (
                            <span className="h-1.5 w-1.5 rounded-full bg-[var(--sec-accent)]" />
                          )}
                        </div>
                      </th>
                    );
                  }
                )}
              </tr>
            </thead>
            <tbody>
              {legacyGrid.map((row) => {
                const isLive = activeSlotId === row.slot.slot_id;
                const isNext = nextSlotId === row.slot.slot_id;
                if (row.slot.is_lunch) {
                  return (
                    <tr
                      key={row.slot.slot_id}
                      className="border-b border-[var(--line)] bg-[var(--surface-2)]/40"
                    >
                      <td className="px-3 py-2 font-time tabular text-xs text-[var(--text-dim)] whitespace-nowrap">
                        {row.slot.full_time}
                      </td>
                      <td
                        colSpan={legacyDays.length || 5}
                        className="px-3 py-2 text-center font-mono text-[11px] uppercase tracking-widest text-[var(--text-dim)] border-l border-[var(--line)]"
                      >
                        Lunch Break
                      </td>
                    </tr>
                  );
                }

                return (
                  <tr
                    key={row.slot.slot_id}
                    className={`border-b border-[var(--line)] transition-colors ${
                      isLive ? 'bg-[var(--sec-soft)]/25' : ''
                    }`}
                  >
                    <td className="px-3 py-2.5 align-top whitespace-nowrap">
                      <div className="font-time tabular text-xs font-medium text-[var(--text)]">
                        {row.slot.full_time}
                      </div>
                      {isLive && (
                        <span className="mt-1 inline-block rounded px-1.5 py-0.5 text-[10px] font-mono uppercase bg-[var(--sec-soft)] text-[var(--sec-text-accent)]">
                          Now
                        </span>
                      )}
                      {!isLive && isNext && (
                        <span className="mt-1 inline-block rounded px-1.5 py-0.5 text-[10px] font-mono uppercase bg-[var(--surface-2)] text-[var(--text-dim)]">
                          Next
                        </span>
                      )}
                    </td>

                    {(legacyDays.length ? legacyDays : ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday']).map(
                      (dayName) => {
                        const cell = row.cells[dayName];
                        const isFree = !cell || cell.course === '—' || cell.raw === '—';
                        const toneColor =
                          CATEGORY_COLORS[cell?.badge_color || 'other'] || CATEGORY_COLORS.other;
                        const isTodayCol = activeDayName === dayName;

                        return (
                          <td
                            key={dayName}
                            className={`px-2.5 py-2 align-top border-l border-[var(--line)] ${
                              isTodayCol ? 'bg-[var(--sec-soft)]/15' : ''
                            }`}
                          >
                            {isFree ? (
                              <span className="font-mono text-xs text-[var(--text-faint)]">—</span>
                            ) : (
                              <div
                                className="rounded px-2.5 py-1.5 border border-[var(--line)]"
                                style={{
                                  borderLeftWidth: 3,
                                  borderLeftColor: toneColor,
                                  backgroundColor: `${toneColor}14`,
                                }}
                              >
                                <div className="flex items-center justify-between gap-1.5">
                                  <span className="font-mono text-xs font-semibold text-[var(--text)]">
                                    {cell.course}
                                  </span>
                                  {cell.type_label && cell.type_label !== 'OTHER' && (
                                    <span
                                      className="rounded px-1 text-[10px] font-mono font-semibold"
                                      style={{ color: toneColor }}
                                    >
                                      {cell.type_label}
                                    </span>
                                  )}
                                </div>
                                {cell.room && (
                                  <div className="mt-0.5 flex items-center gap-1 text-[11px] text-[var(--text-dim)] truncate">
                                    <MapPin className="h-2.5 w-2.5 shrink-0" />
                                    <span className="truncate">{cell.room}</span>
                                  </div>
                                )}
                              </div>
                            )}
                          </td>
                        );
                      }
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {/* VIEW 2 & 3: GOOGLE CALENDAR-STYLE DAY & WEEK GRIDS (FULL 24H) */}
      {(viewMode === 'week' || viewMode === 'day') && (
        <div className="overflow-x-auto">
          <div className={viewMode === 'week' ? 'min-w-[700px]' : 'w-full'}>
            {/* Column Headers */}
            <div
              className={`grid border-b border-[var(--line)] bg-[var(--surface-2)]/70 ${
                viewMode === 'day'
                  ? 'grid-cols-[56px_minmax(0,1fr)]'
                  : 'grid-cols-[56px_repeat(7,minmax(0,1fr))]'
              }`}
            >
              <div className="py-2.5 text-center text-[11px] font-time text-[var(--text-dim)]">
                IST
              </div>
              {visibleColumns.map((col) => {
                const isToday = col.dateIso === todayIso;
                return (
                  <button
                    key={col.dateIso}
                    type="button"
                    onClick={() => {
                      if (viewMode === 'week') {
                        setAnchorDate(col.dateIso);
                        changeViewMode('day');
                      }
                    }}
                    className="py-2 text-center border-l border-[var(--line)] hover:bg-[var(--surface-2)] transition-colors cursor-pointer"
                    title={viewMode === 'week' ? `Switch to ${col.dayName} Day view` : undefined}
                  >
                    <div
                      className={`text-[11px] font-medium ${
                        isToday ? 'text-[var(--sec-text-accent)]' : 'text-[var(--text-dim)]'
                      }`}
                    >
                      {col.dayName}
                    </div>
                    <div
                      className={`mx-auto mt-0.5 flex h-7 w-7 items-center justify-center rounded-full text-xs font-semibold font-time tabular ${
                        isToday
                          ? 'bg-[var(--sec-accent)] text-[var(--sec-on-accent)]'
                          : 'text-[var(--text)]'
                      }`}
                    >
                      {formatDayNumber(col.dateIso)}
                    </div>
                  </button>
                );
              })}
            </div>

            {/* 24h Time Grid Body */}
            <div
              ref={scrollBodyRef}
              className={`relative grid select-none overflow-y-auto overscroll-contain max-h-[600px] [scrollbar-gutter:stable] ${
                viewMode === 'day'
                  ? 'grid-cols-[56px_minmax(0,1fr)]'
                  : 'grid-cols-[56px_repeat(7,minmax(0,1fr))]'
              }`}
            >
              {/* Time Axis */}
              <div
                className="relative border-r border-[var(--line)] bg-[var(--bg)]"
                style={{ height: TOTAL_MINUTES * PX_PER_MINUTE }}
              >
                {hours.slice(0, -1).map((hr) => (
                  <div
                    key={hr}
                    className={`absolute right-2 text-[11px] font-time tabular text-[var(--text-dim)] ${
                      hr === START_HOUR ? 'top-0.5' : '-translate-y-2'
                    }`}
                    style={
                      hr === START_HOUR
                        ? undefined
                        : { top: (hr - START_HOUR) * PX_PER_HOUR }
                    }
                  >
                    {String(hr).padStart(2, '0')}:00
                  </div>
                ))}
              </div>

              {/* Day Columns */}
              {visibleColumns.map((col) => {
                const isToday = col.dateIso === todayIso;
                const dayEvents =
                  viewMode === 'day'
                    ? (eventsByDay[col.dayIdx] || []).filter((ev) =>
                        eventOccursOnDate(ev, col.dateIso)
                      )
                    : eventsByDay[col.dayIdx] || [];
                const positioned = layoutDayEvents(dayEvents);

                return (
                  <div
                    key={col.dateIso}
                    data-day-col={col.dayIdx}
                    className={`relative border-l border-[var(--line)] ${
                      isToday ? 'bg-[var(--sec-soft)]/15' : ''
                    }`}
                    style={{ height: TOTAL_MINUTES * PX_PER_MINUTE }}
                  >
                    {hours.slice(0, -1).map((hr) => (
                      <div
                        key={hr}
                        onClick={() => openCreateModal(col.dayIdx, hr * 60, col.dateIso)}
                        className="border-b border-[var(--line)]/55 hover:bg-[var(--surface-2)]/45 transition-colors cursor-pointer"
                        style={{ height: PX_PER_HOUR }}
                        title={`Add event on ${col.dateIso} at ${String(hr).padStart(2, '0')}:00`}
                      />
                    ))}

                    {isToday && nowLineTop >= 0 && nowLineTop <= TOTAL_MINUTES * PX_PER_MINUTE && (
                      <div
                        className="pointer-events-none absolute left-0 right-0 z-20 flex items-center"
                        style={{ top: nowLineTop }}
                      >
                        <span className="h-2.5 w-2.5 -ml-1.5 rounded-full bg-[var(--danger)]" />
                        <div className="h-[2px] flex-1 bg-[var(--danger)]" />
                      </div>
                    )}

                    {positioned.map(({ event: ev, col: cIdx, cols }) => {
                      const top = Math.max(0, (ev.start_minutes - START_HOUR * 60) * PX_PER_MINUTE);
                      const rawH = (ev.end_minutes - ev.start_minutes) * PX_PER_MINUTE;
                      const height = Math.max(22, rawH - 2);
                      const evColor = ev.color || CATEGORY_COLORS[ev.category] || '#00ff88';
                      const widthPct = 100 / cols;
                      const leftPct = cIdx * widthPct;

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
                          className="absolute z-10 rounded-md px-2 py-1 text-left overflow-hidden cursor-grab active:cursor-grabbing hover:brightness-110 transition-all"
                        >
                          <div className="flex items-center justify-between gap-1">
                            <span className="text-xs font-semibold text-[var(--text)] truncate">
                              {ev.title}
                            </span>
                            {ev.is_recurring && (
                              <Repeat className="h-3 w-3 shrink-0 text-[var(--text-muted)]" />
                            )}
                          </div>
                          {height >= 34 && (
                            <div className="text-[11px] font-time tabular text-[var(--text-muted)] truncate">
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
      )}

      {/* VIEW 4: MONTH MATRIX */}
      {viewMode === 'month' && (
        <div className="overflow-x-auto">
          <div className="min-w-[680px]">
            <div className="grid grid-cols-7 border-b border-[var(--line)] bg-[var(--surface-2)]/70">
              {DAY_NAMES.map((d) => (
                <div
                  key={d}
                  className="px-2.5 py-2 text-center font-mono text-[11px] uppercase tracking-wider text-[var(--text-dim)] border-l first:border-l-0 border-[var(--line)]"
                >
                  {d}
                </div>
              ))}
            </div>
            <div className="grid grid-cols-7">
              {monthMeta.days.map((dateIso) => {
                const dt = new Date(`${dateIso}T00:00:00Z`);
                const inMonth = dt.getUTCMonth() === monthMeta.monthIndex;
                const isToday = dateIso === todayIso;
                const dayEvents = events
                  .filter((ev) => eventOccursOnDate(ev, dateIso))
                  .sort((a, b) => a.start_minutes - b.start_minutes);
                const visible = dayEvents.slice(0, 3);
                const hiddenCount = dayEvents.length - visible.length;

                return (
                  <div
                    key={dateIso}
                    onClick={() => openCreateModal(getWeekdayIndex(dateIso), 540, dateIso)}
                    className={`min-h-[108px] border-b border-l first:border-l-0 border-[var(--line)] p-2 flex flex-col gap-1 cursor-pointer transition-colors hover:bg-[var(--surface-2)]/40 ${
                      inMonth ? 'bg-[var(--bg)]' : 'bg-[var(--surface-2)]/25 opacity-55'
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          setAnchorDate(dateIso);
                          changeViewMode('day');
                        }}
                        className={`inline-flex h-6 w-6 items-center justify-center rounded-full font-time tabular text-xs font-semibold cursor-pointer ${
                          isToday
                            ? 'bg-[var(--sec-accent)] text-[var(--sec-on-accent)]'
                            : 'text-[var(--text)] hover:bg-[var(--surface-2)]'
                        }`}
                        title={`Open ${dateIso} in Day view`}
                      >
                        {formatDayNumber(dateIso)}
                      </button>
                      {dayEvents.length > 0 && (
                        <span className="font-time tabular text-[10px] text-[var(--text-faint)]">
                          {dayEvents.length}
                        </span>
                      )}
                    </div>

                    <div className="space-y-1">
                      {visible.map((ev) => {
                        const evColor = ev.color || CATEGORY_COLORS[ev.category] || '#00ff88';
                        return (
                          <button
                            key={`${dateIso}-${ev.id}`}
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              openEditModal(ev);
                            }}
                            style={{
                              borderLeftColor: evColor,
                              backgroundColor: `${evColor}20`,
                            }}
                            className="w-full rounded px-1.5 py-0.5 border-l-2 text-left text-[11px] text-[var(--text)] truncate hover:brightness-110 cursor-pointer flex items-center gap-1"
                          >
                            <span className="font-time tabular text-[10px] text-[var(--text-muted)] shrink-0">
                              {minutesToTimeStr(ev.start_minutes)}
                            </span>
                            <span className="truncate font-medium">{ev.title}</span>
                          </button>
                        );
                      })}
                      {hiddenCount > 0 && (
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            setAnchorDate(dateIso);
                            changeViewMode('day');
                          }}
                          className="font-time tabular text-[10px] font-medium text-[var(--sec-text-accent)] hover:underline cursor-pointer pl-1"
                        >
                          +{hiddenCount} more
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      )}

      {/* VIEW 5: SCHEDULE (CHRONOLOGICAL AGENDA) */}
      {viewMode === 'schedule' && (
        <div className="divide-y divide-[var(--line)] max-h-[640px] overflow-y-auto overscroll-contain [scrollbar-gutter:stable]">
          {agendaDays.length === 0 ? (
            <div className="px-5 py-12 text-center text-sm text-[var(--text-dim)]">
              No scheduled events between {anchorDate} and {agendaEnd}.
            </div>
          ) : (
            agendaDays.map(({ dateIso, items }) => {
              const isToday = dateIso === todayIso;
              return (
                <div
                  key={dateIso}
                  className="grid grid-cols-1 sm:grid-cols-[170px_minmax(0,1fr)] gap-3 px-4 py-3.5"
                >
                  <div className="flex sm:flex-col items-baseline sm:items-start gap-2 sm:gap-0.5">
                    <span
                      className={`font-time tabular text-sm font-semibold ${
                        isToday ? 'text-[var(--sec-text-accent)]' : 'text-[var(--text)]'
                      }`}
                    >
                      {formatSingleDayLabel(dateIso)}
                    </span>
                    {isToday && (
                      <span className="rounded px-1.5 py-0.5 font-mono text-[10px] uppercase bg-[var(--sec-soft)] text-[var(--sec-text-accent)]">
                        Today
                      </span>
                    )}
                  </div>

                  <div className="space-y-1.5">
                    {items.map((ev) => {
                      const evColor = ev.color || CATEGORY_COLORS[ev.category] || '#00ff88';
                      return (
                        <button
                          key={`${dateIso}-${ev.id}`}
                          type="button"
                          onClick={() => openEditModal(ev)}
                          className="w-full flex flex-wrap items-center justify-between gap-3 rounded-md border border-[var(--line)] bg-[var(--bg)] hover:border-[var(--line-hi)] px-3 py-2 text-left transition-colors cursor-pointer"
                          style={{ borderLeftWidth: 3, borderLeftColor: evColor }}
                        >
                          <div className="flex items-center gap-3 min-w-0">
                            <span className="inline-flex items-center gap-1 font-time tabular text-xs text-[var(--text-dim)] shrink-0">
                              <Clock className="h-3 w-3" />
                              {minutesToTimeStr(ev.start_minutes)}–{minutesToTimeStr(ev.end_minutes)}
                            </span>
                            <span className="text-sm font-medium text-[var(--text)] truncate">
                              {ev.title}
                            </span>
                          </div>
                          <div className="flex items-center gap-2 shrink-0 text-[11px] text-[var(--text-dim)]">
                            {ev.course_code && (
                              <span className="rounded bg-[var(--surface-2)] px-1.5 py-0.5 font-mono text-[var(--text-muted)]">
                                {ev.course_code}
                              </span>
                            )}
                            {ev.location && (
                              <span className="inline-flex items-center gap-1 truncate max-w-[140px]">
                                <MapPin className="h-3 w-3" />
                                {ev.location}
                              </span>
                            )}
                            <span className="font-mono uppercase text-[10px]" style={{ color: evColor }}>
                              {ev.category}
                            </span>
                          </div>
                        </button>
                      );
                    })}
                  </div>
                </div>
              );
            })
          )}
        </div>
      )}

      {loading && (
        <div className="px-4 py-3 border-t border-[var(--line)]">
          <WorkspaceSkeleton label="Loading schedule…" rows={2} compact />
        </div>
      )}

      {/* Event Modal */}
      <Modal
        isOpen={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editingEvent ? 'Edit Event' : 'New Timetable Event'}
        subtitle="Changes sync directly with your schedule"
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
            <div className="flex items-center gap-2 rounded-md bg-[var(--warn-soft)] border border-[var(--warn)]/40 px-3.5 py-2 text-xs text-[var(--warn)]">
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

          <div className="flex items-center justify-between gap-3 rounded-md bg-[var(--bg)] border border-[var(--line-hi)] px-3.5 py-2.5">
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
