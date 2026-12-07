/**
 * Format an ISO or YYYY-MM-DD HH:MM date string in Asia/Kolkata (IST).
 */
export function formatDueDate(dueRaw: string): string {
  const trimmed = (dueRaw || '').trim();
  if (!trimmed) return '';
  if (/^\d{4}-\d{2}-\d{2}$/.test(trimmed)) {
    const dt = new Date(`${trimmed}T00:00:00+05:30`);
    if (!Number.isNaN(dt.getTime())) {
      return dt.toLocaleDateString('en-US', {
        month: 'short',
        day: 'numeric',
        timeZone: 'Asia/Kolkata',
      });
    }
  }
  const normalized =
    trimmed.includes(' ') && !trimmed.includes('T')
      ? `${trimmed.replace(' ', 'T')}+05:30`
      : trimmed;
  const dt = new Date(normalized);
  if (Number.isNaN(dt.getTime())) return trimmed;
  return dt.toLocaleString('en-US', {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
    timeZone: 'Asia/Kolkata',
  });
}
