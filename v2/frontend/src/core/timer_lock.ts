/**
 * OmniDash v2 Multi-Tab Focus Timer Engine.
 * Features:
 * - Supports both 'countdown' (Pomodoro / Custom) and 'stopwatch' (count-up) modes.
 * - Persistent wall-clock calculation (Date.now()) with 0 clock drift during backgrounding/suspension.
 * - Web Worker fallback ticker immune to browser background tab throttling.
 * - WebLocks leader election & BroadcastChannel for multi-tab synchronization.
 * - Dynamic tab document.title display & live label updates.
 * - HTML5 Desktop Notification & Web Audio Chime on countdown completion.
 */

export type TimerMode = 'countdown' | 'stopwatch';

export interface TimerState {
  mode: TimerMode;
  secondsRemaining: number;
  elapsedSeconds: number;
  totalSeconds: number;
  isRunning: boolean;
  label: string;
  taskId?: string | null;
  courseCode?: string | null;
  isLeader: boolean;
  startTimestamp?: number;
  accumulatedSeconds?: number;
}

type TimerListener = (state: TimerState) => void;

const STORAGE_KEY = 'v2_focus_timer_state';
const DEFAULT_DURATION_SECONDS = 25 * 60;

class GlobalFocusTimer {
  private channel: BroadcastChannel | null = null;
  private listeners: Set<TimerListener> = new Set();
  private state: TimerState = {
    mode: 'countdown',
    secondsRemaining: DEFAULT_DURATION_SECONDS,
    elapsedSeconds: 0,
    totalSeconds: DEFAULT_DURATION_SECONDS,
    isRunning: false,
    label: 'Focus Session',
    taskId: null,
    courseCode: null,
    isLeader: false,
    startTimestamp: 0,
    accumulatedSeconds: 0,
  };
  private intervalId: number | null = null;
  private worker: Worker | null = null;
  private originalTitle: string = '';

  constructor() {
    this.init();
  }

  private init() {
    if (typeof window === 'undefined') return;

    this.originalTitle = document.title;
    this.loadState();

    if ('BroadcastChannel' in window) {
      this.channel = new BroadcastChannel('omnidash_timer_bus');
      this.channel.onmessage = (event) => {
        const { type, payload } = event.data || {};
        if (type === 'STATE_SYNC') {
          if (!this.state.isLeader) {
            this.state = { ...this.state, ...payload, isLeader: false };
            this.saveState();
            this.updateTitle();
            this.notifyListenersOnly();
          }
        } else if (type === 'ACTION_START') {
          if (this.state.isLeader) this.startInternal();
        } else if (type === 'ACTION_PAUSE') {
          if (this.state.isLeader) this.pauseInternal();
        } else if (type === 'ACTION_RESET') {
          if (this.state.isLeader) this.resetInternal(payload?.duration, payload?.mode);
        } else if (type === 'ACTION_SET_LABEL') {
          if (this.state.isLeader && typeof payload?.label === 'string') {
            this.setLabelInternal(payload.label);
          }
        } else if (type === 'ACTION_START_TASK') {
          if (this.state.isLeader && payload) {
            this.startTaskFocusInternal(payload);
          }
        } else if (type === 'ACTION_CLEAR_TASK') {
          if (this.state.isLeader) {
            this.clearTaskContextInternal();
          }
        }
      };
    }

    this.initWorker();
    this.acquireLeaderLock();

    document.addEventListener('visibilitychange', () => {
      if (this.state.isRunning && this.state.isLeader) {
        this.tick();
      }
    });
    window.addEventListener('focus', () => {
      if (this.state.isRunning && this.state.isLeader) {
        this.tick();
      }
    });

    if (this.state.isRunning) {
      this.startInternal();
    }
  }

  private initWorker() {
    if (typeof Worker === 'undefined') return;
    try {
      const blob = new Blob(
        [
          `let id = null;
           self.onmessage = function(e) {
             if (e.data === 'start') {
               if (!id) id = setInterval(function() { self.postMessage('tick'); }, 500);
             } else if (e.data === 'stop') {
               if (id) { clearInterval(id); id = null; }
             }
           };`,
        ],
        { type: 'application/javascript' }
      );
      this.worker = new Worker(URL.createObjectURL(blob));
      this.worker.onmessage = () => {
        if (this.state.isRunning && this.state.isLeader) {
          this.tick();
        }
      };
    } catch (e) {
      console.warn('Web Worker background timer not available in v2:', e);
    }
  }

  private loadState() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) return;
      const parsed = JSON.parse(raw);
      if (!parsed || typeof parsed !== 'object') return;

      const mode: TimerMode = parsed.mode === 'stopwatch' ? 'stopwatch' : 'countdown';
      parsed.mode = mode;

      if (parsed.isRunning && parsed.startTimestamp) {
        const elapsed =
          (Number(parsed.accumulatedSeconds) || 0) +
          Math.max(0, Math.floor((Date.now() - Number(parsed.startTimestamp)) / 1000));
        parsed.accumulatedSeconds = elapsed;
        parsed.startTimestamp = Date.now();
        if (mode === 'stopwatch') {
          parsed.elapsedSeconds = elapsed;
          parsed.secondsRemaining = elapsed;
        } else {
          const total = Number(parsed.totalSeconds) || DEFAULT_DURATION_SECONDS;
          const remaining = Math.max(0, total - elapsed);
          parsed.elapsedSeconds = Math.min(total, elapsed);
          parsed.secondsRemaining = remaining;
          if (remaining <= 0) {
            parsed.isRunning = false;
          }
        }
      } else if (mode === 'stopwatch') {
        const elapsed = Number(parsed.elapsedSeconds ?? parsed.accumulatedSeconds ?? 0);
        parsed.elapsedSeconds = elapsed;
        parsed.secondsRemaining = elapsed;
      } else {
        const total = Number(parsed.totalSeconds) || DEFAULT_DURATION_SECONDS;
        const remaining = Number(parsed.secondsRemaining ?? total);
        parsed.totalSeconds = total;
        parsed.secondsRemaining = remaining;
        parsed.elapsedSeconds = Number(parsed.elapsedSeconds ?? Math.max(0, total - remaining));
      }

      this.state = { ...this.state, ...parsed };
    } catch {
      // ignore corrupted localStorage state
    }
  }

  private saveState() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(this.state));
    } catch {
      // ignore storage quota errors
    }
  }

  private acquireLeaderLock() {
    if ('locks' in navigator) {
      navigator.locks
        .request('omnidash_timer_leader', async () => {
          this.state.isLeader = true;
          this.notify();

          if (this.state.isRunning) {
            this.startInternal();
          }

          await new Promise((resolve) => {
            window.addEventListener('beforeunload', () => resolve(true), { once: true });
          });
        })
        .catch(() => {
          this.state.isLeader = false;
        });
    } else {
      this.state.isLeader = true;
    }
  }

  public subscribe(cb: TimerListener) {
    this.listeners.add(cb);
    cb({ ...this.state });
    return () => {
      this.listeners.delete(cb);
    };
  }

  private updateTitle() {
    if (typeof document === 'undefined') return;
    if (
      !this.originalTitle &&
      document.title &&
      !document.title.startsWith('(') &&
      !document.title.startsWith('[')
    ) {
      this.originalTitle = document.title;
    }

    if (this.state.isRunning) {
      const displaySec =
        this.state.mode === 'stopwatch'
          ? this.state.elapsedSeconds
          : this.state.secondsRemaining;
      const mins = Math.floor(displaySec / 60);
      const secs = displaySec % 60;
      const fmt = `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
      document.title = `(${fmt}) ${this.state.label} • OmniDash`;
    } else if (this.state.mode === 'countdown' && this.state.secondsRemaining === 0) {
      document.title = `(00:00) ⏰ Time's Up! • OmniDash`;
    } else if (this.originalTitle) {
      document.title = this.originalTitle;
    }
  }

  private notifyListenersOnly() {
    this.listeners.forEach((cb) => cb({ ...this.state }));
  }

  private notify() {
    this.saveState();
    this.updateTitle();
    this.notifyListenersOnly();
    if (this.state.isLeader && this.channel) {
      this.channel.postMessage({
        type: 'STATE_SYNC',
        payload: {
          mode: this.state.mode,
          secondsRemaining: this.state.secondsRemaining,
          elapsedSeconds: this.state.elapsedSeconds,
          totalSeconds: this.state.totalSeconds,
          isRunning: this.state.isRunning,
          label: this.state.label,
          taskId: this.state.taskId ?? null,
          courseCode: this.state.courseCode ?? null,
          startTimestamp: this.state.startTimestamp,
          accumulatedSeconds: this.state.accumulatedSeconds,
        },
      });
    }
  }

  public start() {
    if (
      typeof window !== 'undefined' &&
      'Notification' in window &&
      Notification.permission === 'default'
    ) {
      Notification.requestPermission().catch(() => {});
    }

    if (this.state.isLeader) {
      this.startInternal();
    } else if (this.channel) {
      this.channel.postMessage({ type: 'ACTION_START' });
    }
  }

  public pause() {
    if (this.state.isLeader) {
      this.pauseInternal();
    } else if (this.channel) {
      this.channel.postMessage({ type: 'ACTION_PAUSE' });
    }
  }

  public reset(durationSeconds?: number, mode?: TimerMode) {
    if (this.state.isLeader) {
      this.resetInternal(durationSeconds, mode);
    } else if (this.channel) {
      this.channel.postMessage({
        type: 'ACTION_RESET',
        payload: { duration: durationSeconds, mode },
      });
    }
  }

  public resetStopwatch() {
    this.clearTaskContext();
    this.reset(0, 'stopwatch');
  }

  public startTaskFocus(opts: {
    taskId: string;
    title: string;
    courseCode?: string | null;
    durationSeconds?: number;
  }) {
    if (
      typeof window !== 'undefined' &&
      'Notification' in window &&
      Notification.permission === 'default'
    ) {
      Notification.requestPermission().catch(() => {});
    }
    if (this.state.isLeader) {
      this.startTaskFocusInternal(opts);
    } else if (this.channel) {
      this.channel.postMessage({ type: 'ACTION_START_TASK', payload: opts });
    }
  }

  public clearTaskContext() {
    if (this.state.isLeader) {
      this.clearTaskContextInternal();
    } else {
      this.clearTaskContextInternal();
      this.channel?.postMessage({ type: 'ACTION_CLEAR_TASK' });
    }
  }

  private clearTaskContextInternal() {
    if (!this.state.taskId && !this.state.courseCode) return;
    this.state.taskId = null;
    this.state.courseCode = null;
    this.notify();
  }

  private startTaskFocusInternal(opts: {
    taskId: string;
    title: string;
    courseCode?: string | null;
    durationSeconds?: number;
  }) {
    const dur =
      opts.durationSeconds && opts.durationSeconds > 0
        ? opts.durationSeconds
        : DEFAULT_DURATION_SECONDS;
    this.pauseInternal();
    this.state.mode = 'countdown';
    this.state.totalSeconds = dur;
    this.state.secondsRemaining = dur;
    this.state.elapsedSeconds = 0;
    this.state.accumulatedSeconds = 0;
    this.state.taskId = opts.taskId;
    this.state.courseCode = opts.courseCode || null;
    this.state.label = opts.title.trim() || 'Focus Session';
    this.startInternal();
  }

  public setLabel(label: string) {
    if (this.state.isLeader) {
      this.setLabelInternal(label);
    } else {
      this.setLabelInternal(label);
      this.channel?.postMessage({ type: 'ACTION_SET_LABEL', payload: { label } });
    }
  }

  private setLabelInternal(label: string) {
    const clean = label.trim() || (this.state.mode === 'stopwatch' ? 'Stopwatch' : 'Focus Session');
    if (this.state.label === clean) return;
    this.state.label = clean;
    this.notify();
  }

  private tick() {
    if (!this.state.isRunning) return;

    const start = this.state.startTimestamp || Date.now();
    const acc = this.state.accumulatedSeconds || 0;
    const elapsed = acc + Math.max(0, Math.floor((Date.now() - start) / 1000));

    if (this.state.mode === 'stopwatch') {
      this.state.elapsedSeconds = elapsed;
      this.state.secondsRemaining = elapsed;
      this.notify();
      return;
    }

    const remaining = Math.max(0, this.state.totalSeconds - elapsed);
    this.state.elapsedSeconds = Math.min(this.state.totalSeconds, elapsed);
    this.state.secondsRemaining = remaining;

    if (remaining <= 0) {
      this.pauseInternal();
      this.onTimerComplete();
    } else {
      this.notify();
    }
  }

  private startInternal() {
    if (this.state.mode === 'countdown' && this.state.secondsRemaining <= 0) {
      this.resetInternal(this.state.totalSeconds, 'countdown');
    }

    this.state.isRunning = true;
    this.state.startTimestamp = Date.now();

    if (this.intervalId) clearInterval(this.intervalId);
    this.intervalId = window.setInterval(() => this.tick(), 250);

    if (this.worker) {
      this.worker.postMessage('start');
    }

    this.notify();
  }

  private pauseInternal() {
    if (this.state.isRunning && this.state.startTimestamp) {
      const elapsed =
        (this.state.accumulatedSeconds || 0) +
        Math.max(0, Math.floor((Date.now() - this.state.startTimestamp) / 1000));
      this.state.accumulatedSeconds = elapsed;
      if (this.state.mode === 'stopwatch') {
        this.state.elapsedSeconds = elapsed;
        this.state.secondsRemaining = elapsed;
      } else {
        this.state.elapsedSeconds = Math.min(this.state.totalSeconds, elapsed);
        this.state.secondsRemaining = Math.max(0, this.state.totalSeconds - elapsed);
      }
    }
    if (this.intervalId) {
      clearInterval(this.intervalId);
      this.intervalId = null;
    }
    if (this.worker) {
      this.worker.postMessage('stop');
    }
    this.state.isRunning = false;
    this.state.startTimestamp = 0;
    this.notify();
  }

  private resetInternal(durationSeconds?: number, mode?: TimerMode) {
    this.pauseInternal();
    const targetMode: TimerMode =
      mode ??
      (durationSeconds === 0
        ? 'stopwatch'
        : durationSeconds !== undefined
          ? 'countdown'
          : this.state.mode);

    if (targetMode === 'stopwatch') {
      this.state.mode = 'stopwatch';
      this.state.totalSeconds = 0;
      this.state.secondsRemaining = 0;
      this.state.elapsedSeconds = 0;
      this.state.accumulatedSeconds = 0;
      this.state.startTimestamp = 0;
      this.state.label = 'Stopwatch';
    } else {
      const dur =
        durationSeconds && durationSeconds > 0
          ? durationSeconds
          : this.state.totalSeconds > 0
            ? this.state.totalSeconds
            : DEFAULT_DURATION_SECONDS;
      this.state.mode = 'countdown';
      this.state.totalSeconds = dur;
      this.state.secondsRemaining = dur;
      this.state.elapsedSeconds = 0;
      this.state.accumulatedSeconds = 0;
      this.state.startTimestamp = 0;
      if (this.state.label === 'Stopwatch') {
        this.state.label = 'Focus Session';
      }
    }
    this.notify();
  }

  private onTimerComplete() {
    try {
      const AudioCtx =
        window.AudioContext ||
        (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
      if (AudioCtx) {
        const audioCtx = new AudioCtx();
        if (audioCtx.state === 'suspended') {
          audioCtx.resume();
        }
        const now = audioCtx.currentTime;
        const playTone = (freq: number, delay: number, duration: number) => {
          const osc = audioCtx.createOscillator();
          const gain = audioCtx.createGain();
          osc.type = 'sine';
          osc.frequency.setValueAtTime(freq, now + delay);
          gain.gain.setValueAtTime(0.0001, now + delay);
          gain.gain.linearRampToValueAtTime(0.18, now + delay + 0.02);
          gain.gain.exponentialRampToValueAtTime(0.00001, now + delay + duration);
          osc.connect(gain);
          gain.connect(audioCtx.destination);
          osc.start(now + delay);
          osc.stop(now + delay + duration);
        };
        playTone(523.25, 0.0, 0.15);
        playTone(659.25, 0.16, 0.18);
        playTone(783.99, 0.34, 0.3);
      }
    } catch {
      // ignore AudioContext restriction
    }

    if (
      typeof window !== 'undefined' &&
      'Notification' in window &&
      Notification.permission === 'granted' &&
      document.hidden
    ) {
      try {
        new Notification('⏰ Focus Session Complete!', {
          body: `${this.state.label} has finished. Great work!`,
          icon: '/logo.svg',
        });
      } catch {
        // ignore Notification error
      }
    }
  }

  public getState(): TimerState {
    return { ...this.state };
  }
}

export const globalTimer = new GlobalFocusTimer();
