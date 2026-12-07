export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function apiFetch<T = Record<string, unknown>>(
  url: string,
  options?: RequestInit
): Promise<T> {
  const headers = new Headers(options?.headers || {});
  if (
    options?.body &&
    typeof options.body === 'string' &&
    !headers.has('Content-Type')
  ) {
    headers.set('Content-Type', 'application/json');
  }

  const res = await fetch(url, {
    credentials: 'same-origin',
    ...options,
    headers,
  });

  const text = await res.text();
  let json: Record<string, unknown> = {};
  if (text) {
    try {
      json = JSON.parse(text) as Record<string, unknown>;
    } catch {
      if (!res.ok) {
        throw new ApiError(res.status, text.slice(0, 200) || `HTTP ${res.status}`);
      }
      return {} as T;
    }
  }

  if (!res.ok) {
    if (res.status === 401 && url !== '/api/v2/auth/login') {
      window.dispatchEvent(new CustomEvent('omnidash:auth-required'));
    }
    const detail =
      typeof json.detail === 'string'
        ? json.detail
        : typeof json.message === 'string'
          ? json.message
          : `Request failed (${res.status})`;
    throw new ApiError(res.status, detail);
  }

  return json as T;
}

export function isSafeHttpUrl(raw?: string | null): boolean {
  if (!raw) return false;
  const trimmed = raw.trim();
  return /^https?:\/\//i.test(trimmed);
}

export function isSafeLinkUrl(raw?: string | null): boolean {
  if (!raw) return false;
  const trimmed = raw.trim();
  if (trimmed.startsWith('//') || trimmed.startsWith('/\\')) return false;
  return /^https?:\/\//i.test(trimmed) || trimmed.startsWith('/');
}

export function getIstTodayIso(): string {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Kolkata',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).formatToParts(new Date());
  const y = parts.find((p) => p.type === 'year')?.value || '2026';
  const m = parts.find((p) => p.type === 'month')?.value || '01';
  const d = parts.find((p) => p.type === 'day')?.value || '01';
  return `${y}-${m}-${d}`;
}

export function getIstGreeting(now = new Date()): string {
  const hourStr = now.toLocaleString('en-GB', {
    hour: '2-digit',
    hour12: false,
    timeZone: 'Asia/Kolkata',
  });
  const hour = Number.parseInt(hourStr, 10);
  if (hour >= 5 && hour < 12) return 'Good morning';
  if (hour >= 12 && hour < 17) return 'Good afternoon';
  if (hour >= 17 && hour < 22) return 'Good evening';
  return 'Late night';
}

export function emitRitualUpdated(detail?: unknown) {
  window.dispatchEvent(new CustomEvent('omnidash:ritual-updated', { detail }));
}

export function emitSessionSaved(detail?: unknown) {
  window.dispatchEvent(new CustomEvent('omnidash:session-saved', { detail }));
}

const loadedVendorScripts = new Map<string, Promise<void>>();

export function loadLocalVendorScript(
  src: string,
  isReady: () => boolean
): Promise<void> {
  if (typeof window === 'undefined') return Promise.resolve();
  if (isReady()) return Promise.resolve();
  const cached = loadedVendorScripts.get(src);
  if (cached) return cached;

  const p = new Promise<void>((resolve, reject) => {
    const existing = document.querySelector<HTMLScriptElement>(`script[src="${src}"]`);
    if (existing) {
      if (isReady()) {
        resolve();
        return;
      }
      existing.addEventListener('load', () => resolve(), { once: true });
      existing.addEventListener('error', () => reject(new Error(`Failed to load ${src}`)), {
        once: true,
      });
      return;
    }

    const script = document.createElement('script');
    script.src = src;
    script.async = true;
    script.onload = () => resolve();
    script.onerror = () => reject(new Error(`Failed to load ${src}`));
    document.head.appendChild(script);
  });

  loadedVendorScripts.set(src, p);
  return p;
}
