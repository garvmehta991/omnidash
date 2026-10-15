/**
 * OmniDash Global Background Timer Service
 * Fully persistent across all pages using localStorage and Date.now()
 * Automatic session logging, global floating window, and shortcuts.
 */

(function () {
  'use strict';

  const STORAGE_KEY = 'kiosk_global_timer_state';
  const SESSIONS_API = '/api/timer/sessions';

  class GlobalTimerService {
    constructor() {
      // Default state
      this.state = {
        mode: 'countdown', // 'stopwatch' | 'countdown' | 'dual'
        status: 'idle', // 'idle' | 'running' | 'paused' | 'finished'
        label: '45m Deep Work',
        totalSecs: 2700, // 45 minutes default
        dualPhase: 1, // 1: Think, 2: Code
        dualPhase1Secs: 900, // 15m
        dualPhase2Secs: 1200, // 20m
        startTimestamp: 0,
        accumulatedMs: 0,
        presetId: '45m',
        volume: 0.8,
        muted: false
      };

      this.sessions = [];
      this.audioCtx = null;
      this.loadState();
      this.initLoop();
      this.bindGlobalShortcuts();
      this.bindStorageSync();

      // Ensure floating widget is injected when DOM is ready
      if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', () => this.initDOM());
      } else {
        this.initDOM();
      }
    }

    initDOM() {
      this.bindNavTimer();
      this.bindNavLinks();
      this.initRitualTray();
      this.injectMobileBottomDock();
      this.updateNavTimer();
      this.emit('ready');
    }

    bindNavLinks() {
      const links = document.querySelectorAll('.od-nav__link');
      links.forEach(link => {
        link.addEventListener('click', function () {
          links.forEach(l => l.classList.remove('active'));
          this.classList.add('active');
        });
      });
    }

    getRitualStorageKey() {
      const now = new Date();
      const utc = now.getTime() + now.getTimezoneOffset() * 60000;
      const ist = new Date(utc + 5.5 * 3600000);
      const pad = (n) => String(n).padStart(2, '0');
      return `commitments_${ist.getFullYear()}-${pad(ist.getMonth() + 1)}-${pad(ist.getDate())}`;
    }

    loadRitualCommitments() {
      try {
        const raw = localStorage.getItem(this.getRitualStorageKey());
        return raw ? JSON.parse(raw) : { math: false, prob: false, cp: false, course: false, os: false };
      } catch (e) {
        return { math: false, prob: false, cp: false, course: false, os: false };
      }
    }

    saveRitualCommitments(data) {
      try {
        localStorage.setItem(this.getRitualStorageKey(), JSON.stringify(data));
      } catch (e) {}
    }

    syncRitualTrayUI() {
      // 1. Inject custom checkbox SVGs if needed
      const checkSvg = `<svg class="custom-check-svg" viewBox="0 0 16 16" fill="none"><path class="custom-check-path" d="M3.5 8L6.2 10.8L12.5 4.5"/></svg>`;
      document.querySelectorAll('.custom-check-box').forEach(box => {
        if (!box.querySelector('svg')) {
          box.innerHTML = checkSvg;
        }
      });

      const data = this.loadRitualCommitments();
      const checkMath = document.getElementById('checkMath');
      const checkProb = document.getElementById('checkProb');
      const checkCp = document.getElementById('checkCp');
      const checkCourse = document.getElementById('checkCourse');
      const checkOs = document.getElementById('checkOs');

      const itemMath = document.getElementById('commitItemMath');
      const itemProb = document.getElementById('commitItemProb');
      const itemCp = document.getElementById('commitItemCp');
      const itemCourse = document.getElementById('commitItemCourse');
      const itemOs = document.getElementById('commitItemOs');

      if (checkMath) checkMath.checked = !!data.math;
      if (checkProb) checkProb.checked = !!data.prob;
      if (checkCp) checkCp.checked = !!data.cp;
      if (checkCourse) checkCourse.checked = !!(data.course || data.os);
      if (checkOs) checkOs.checked = !!(data.course || data.os);

      if (itemMath) itemMath.classList.toggle('completed', !!data.math);
      if (itemProb) itemProb.classList.toggle('completed', !!data.prob);
      if (itemCp) itemCp.classList.toggle('completed', !!data.cp);
      if (itemCourse) itemCourse.classList.toggle('completed', !!(data.course || data.os));
      if (itemOs) itemOs.classList.toggle('completed', !!(data.course || data.os));

      const count = (data.math ? 1 : 0) + (data.prob ? 1 : 0) + (data.cp ? 1 : 0) + ((data.course || data.os) ? 1 : 0);

      const navCountEl = document.getElementById('navRitualCount');
      if (navCountEl) {
        navCountEl.textContent = `${count}/4`;
      }

      const counterEl = document.getElementById('commitmentsCounter');
      if (counterEl) {
        counterEl.textContent = count === 4 ? '4/4 Locked' : `${count}/4 Done`;
      }

      const trayCounterEl = document.getElementById('ritualTrayCounter');
      if (trayCounterEl) {
        trayCounterEl.textContent = count === 4 ? '4/4 Locked' : `${count}/4 Done`;
      }

      const progressFill = document.getElementById('ritualProgressFill');
      if (progressFill) {
        progressFill.style.width = `${(count / 4) * 100}%`;
      }

      const banner = document.getElementById('ritualCompletionBanner');
      if (banner) {
        banner.style.display = count === 4 ? 'flex' : 'none';
      }

      try {
        const hist = JSON.parse(localStorage.getItem('commitments_history') || '{}');
        const today = this.getRitualStorageKey().replace('commitments_', '');
        if (count === 4) {
          hist[today] = true;
        } else {
          delete hist[today];
        }
        localStorage.setItem('commitments_history', JSON.stringify(hist));

        let streak = 0;
        let d = new Date(today + 'T12:00:00');
        if (hist[today]) {
          streak++;
          d.setDate(d.getDate() - 1);
        } else {
          d.setDate(d.getDate() - 1);
        }
        while (true) {
          const yyyy = d.getFullYear();
          const mm = String(d.getMonth() + 1).padStart(2, '0');
          const dd = String(d.getDate()).padStart(2, '0');
          const k = `${yyyy}-${mm}-${dd}`;
          if (hist[k]) {
            streak++;
            d.setDate(d.getDate() - 1);
          } else {
            break;
          }
        }
        // If server cached a higher streak or history contains consecutive days, maintain it
        const cachedStreak = parseInt(localStorage.getItem('commitments_streak') || '0', 10);
        if (cachedStreak > streak && !hist[today]) {
          streak = cachedStreak;
        }
        localStorage.setItem('commitments_streak', String(streak));
        const streakDaysEl = document.getElementById('commitmentsStreakDays');
        const trayStreakEl = document.getElementById('ritualTrayStreak');
        if (streakDaysEl) streakDaysEl.textContent = `${streak}d streak`;
        if (trayStreakEl) trayStreakEl.textContent = `${streak}d streak`;
      } catch (e) {}
    }

    fetchServerRitualStatus() {
      const self = this;
      fetch('/api/v1/ritual')
        .then(res => res.json())
        .then(data => {
          if (data && data.status === 'success') {
            if (data.commitments) {
              const local = self.loadRitualCommitments();
              const merged = {
                math: !!(data.commitments.math || local.math),
                prob: !!(data.commitments.prob || local.prob),
                cp: !!(data.commitments.cp || local.cp),
                course: !!(data.commitments.course || local.course),
                os: !!(data.commitments.course || local.course)
              };
              self.saveRitualCommitments(merged);
            }
            if (data.history) {
              localStorage.setItem('commitments_history', JSON.stringify(data.history));
            }
            if (typeof data.streak === 'number') {
              localStorage.setItem('commitments_streak', String(data.streak));
            }
            self.syncRitualTrayUI();
          }
        })
        .catch(err => {
          console.warn('Ritual server sync error:', err);
        });
    }

    initRitualTray() {
      const self = this;
      this.syncRitualTrayUI();
      this.fetchServerRitualStatus();

      // Cross-device sync when tab gains focus or visibility
      document.addEventListener('visibilitychange', () => {
        if (!document.hidden) self.fetchServerRitualStatus();
      });
      window.addEventListener('focus', () => self.fetchServerRitualStatus());

      // Expose globally accessible toggle and action functions across all pages
      window.openDailyRitualTray = function () {
        const tray = document.getElementById('dailyRitualTray');
        if (tray) {
          self.syncRitualTrayUI();
          tray.classList.add('open');
        }
      };

      window.closeDailyRitualTray = function () {
        const tray = document.getElementById('dailyRitualTray');
        if (tray) tray.classList.remove('open');
      };

      window.toggleDailyRitualTray = function () {
        const tray = document.getElementById('dailyRitualTray');
        if (tray) {
          if (tray.classList.contains('open')) {
            window.closeDailyRitualTray();
          } else {
            window.openDailyRitualTray();
          }
        }
      };

      window.handleCommitmentChange = function (type) {
        const data = self.loadRitualCommitments();
        if (type === 'math') {
          const check = document.getElementById('checkMath');
          data.math = check ? check.checked : false;
        } else if (type === 'prob') {
          const check = document.getElementById('checkProb');
          data.prob = check ? check.checked : false;
        } else if (type === 'cp') {
          const check = document.getElementById('checkCp');
          data.cp = check ? check.checked : false;
        } else if (type === 'course' || type === 'os') {
          const check = document.getElementById('checkCourse') || document.getElementById('checkOs');
          const isChecked = check ? check.checked : false;
          data.course = isChecked;
          data.os = isChecked;
        }
        self.saveRitualCommitments(data);
        self.syncRitualTrayUI();

        // Push to server for persistent storage and cross-device sync
        fetch('/api/v1/ritual', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            math: data.math,
            prob: data.prob,
            cp: data.cp,
            course: data.course
          })
        })
        .then(res => res.json())
        .then(resData => {
          if (resData && resData.status === 'success') {
            if (resData.history) {
              localStorage.setItem('commitments_history', JSON.stringify(resData.history));
            }
            if (typeof resData.streak === 'number') {
              localStorage.setItem('commitments_streak', String(resData.streak));
            }
            self.syncRitualTrayUI();
          }
        })
        .catch(e => console.warn('Ritual server push error:', e));
      };

      window.openRitualSidebar = window.openDailyRitualTray;
      window.closeRitualSidebar = window.closeDailyRitualTray;
      window.toggleDailyRitualSidebar = window.toggleDailyRitualTray;
      window.toggleDailyRitual = window.toggleDailyRitualTray;

      // Close tray when clicking outside
      document.addEventListener('click', (e) => {
        const tray = document.getElementById('dailyRitualTray');
        if (!tray || !tray.classList.contains('open')) return;
        const isTrigger = e.target.closest('#ritualToggleBtn') || e.target.closest('#navRitualBtn');
        if (!isTrigger && !tray.contains(e.target)) {
          window.closeDailyRitualTray();
        }
      });

      // Handle in-place ?ritual=1 deep links without redirection
      try {
        const urlParams = new URLSearchParams(window.location.search);
        if (urlParams.get('ritual') === '1') {
          window.openDailyRitualTray();
          const cleanUrl = new URL(window.location);
          cleanUrl.searchParams.delete('ritual');
          window.history.replaceState({}, '', cleanUrl);
        }
      } catch (e) {}
    }

    saveState() {
      try {
        if (window.storage) {
          window.storage.set(STORAGE_KEY, this.state);
        } else {
          localStorage.setItem(STORAGE_KEY, JSON.stringify(this.state));
        }
      } catch (e) {
        console.warn('Could not save timer state to localStorage', e);
      }
      this.emit('state-change');
    }

    loadState() {
      try {
        const parsed = window.storage
          ? window.storage.get(STORAGE_KEY)
          : JSON.parse(localStorage.getItem(STORAGE_KEY) || 'null');
        if (parsed) {
          // Safety guard: if status was marked running from a previous session that was long ago
          // (e.g. computer was shut down or laptop lid was closed), don't auto-save a phantom session.
          if (parsed && parsed.status === 'running' && parsed.startTimestamp) {
            const ageMs = Date.now() - parsed.startTimestamp;
            const maxExpectedMs = (parsed.totalSecs || 2700) * 1000 + 30000;
            if (ageMs > maxExpectedMs) {
              parsed.status = 'idle';
              parsed.accumulatedMs = 0;
            }
          }
          this.state = Object.assign({}, this.state, parsed);
        }
      } catch (e) {
        console.warn('Could not load timer state from localStorage', e);
      }
    }

    // Audio Chime via Web Audio API
    playBeep(freq, duration, type = 'sine', volume = 0.15) {
      if (this.state.muted) return;
      try {
        const AudioCtx = window.AudioContext || window.webkitAudioContext;
        if (!AudioCtx) return;
        if (!this.audioCtx) {
          this.audioCtx = new AudioCtx();
        }
        if (this.audioCtx.state === 'suspended') {
          this.audioCtx.resume();
        }
        const ctx = this.audioCtx;
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();

        const masterVol = typeof this.state.volume === 'number' ? this.state.volume : 0.8;
        const actualVol = volume * masterVol;

        osc.type = type;
        osc.frequency.setValueAtTime(freq, ctx.currentTime);
        gain.gain.setValueAtTime(actualVol, ctx.currentTime);
        gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + duration);

        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start();
        osc.stop(ctx.currentTime + duration);
      } catch (e) {}
    }

    playAlertChime() {
      this.playBeep(880, 0.3, 'sine', 0.25);
      setTimeout(() => this.playBeep(1100, 0.45, 'sine', 0.3), 160);
      setTimeout(() => this.playBeep(1320, 0.6, 'sine', 0.35), 340);
    }

    // Timer Calculations
    getCalculatedTime() {
      const now = Date.now();
      let elapsedMs = this.state.accumulatedMs;
      if (this.state.status === 'running') {
        elapsedMs += (now - this.state.startTimestamp);
      }

      if (this.state.mode === 'stopwatch') {
        return {
          ms: elapsedMs,
          formatted: this.formatStopwatch(elapsedMs),
          pct: 0,
          isFinished: false,
          elapsedMs: elapsedMs
        };
      }

      // Countdown Mode
      let targetSecs = this.state.totalSecs;
      if (this.state.mode === 'dual') {
        targetSecs = this.state.dualPhase === 1 ? this.state.dualPhase1Secs : this.state.dualPhase2Secs;
      }

      const targetMs = targetSecs * 1000;
      let remainingMs = targetMs - elapsedMs;

      if (remainingMs <= 0 && this.state.status === 'running') {
        // Time reached zero
        if (this.state.mode === 'dual' && this.state.dualPhase === 1) {
          // Transition from Phase 1 (Think) to Phase 2 (Code)
          this.playAlertChime();
          this.state.dualPhase = 2;
          this.state.accumulatedMs = 0;
          this.state.startTimestamp = Date.now();
          this.saveState();
          return this.getCalculatedTime();
        } else {
          // Finished
          remainingMs = 0;
          this.state.status = 'finished';
          this.state.accumulatedMs = targetMs;
          this.playAlertChime();
          this.saveState();
          // Auto save session
          this.saveSession(this.state.label, targetMs);
        }
      }

      if (remainingMs < 0) remainingMs = 0;

      const pct = targetMs > 0 ? Math.max(0, Math.min(100, (remainingMs / targetMs) * 100)) : 0;
      return {
        ms: remainingMs,
        formatted: this.formatDigital(remainingMs),
        pct: pct,
        isFinished: this.state.status === 'finished',
        elapsedMs: elapsedMs
      };
    }

    formatDigital(ms) {
      const totalSecs = Math.max(0, Math.floor(ms / 1000));
      const hours = Math.floor(totalSecs / 3600);
      const mins = Math.floor((totalSecs % 3600) / 60);
      const secs = totalSecs % 60;

      const mStr = mins.toString().padStart(2, '0');
      const sStr = secs.toString().padStart(2, '0');

      if (hours > 0) {
        return `${hours.toString().padStart(2, '0')}:${mStr}:${sStr}`;
      }
      return `${mStr}:${sStr}`;
    }

    formatStopwatch(ms) {
      const totalSecs = Math.floor(ms / 1000);
      const hours = Math.floor(totalSecs / 3600);
      const mins = Math.floor((totalSecs % 3600) / 60);
      const secs = totalSecs % 60;
      const centis = Math.floor((ms % 1000) / 10);

      const mStr = mins.toString().padStart(2, '0');
      const sStr = secs.toString().padStart(2, '0');
      const cStr = centis.toString().padStart(2, '0');

      if (hours > 0) {
        return `${hours.toString().padStart(2, '0')}:${mStr}:${sStr}`;
      }
      return `${mStr}:${sStr}.${cStr}`;
    }

    // Actions
    start() {
      if (this.state.status === 'finished') {
        this.reset();
      }
      this.state.startTimestamp = Date.now();
      this.state.status = 'running';
      this.playBeep(660, 0.08, 'sine', 0.12);
      this.saveState();
      this.updateFloatingWidget();
      this.emit('tick');
    }

    pause() {
      if (this.state.status === 'running') {
        this.state.accumulatedMs += (Date.now() - this.state.startTimestamp);
        this.state.status = 'paused';
        this.playBeep(440, 0.08, 'sine', 0.1);
        this.saveState();
        this.updateFloatingWidget();
        this.emit('tick');
      }
    }

    toggle() {
      if (this.state.status === 'running') {
        this.pause();
      } else {
        this.start();
      }
    }

    reset() {
      this.state.status = 'idle';
      this.state.accumulatedMs = 0;
      this.state.startTimestamp = 0;
      this.state.dualPhase = 1;
      this.saveState();
      this.updateFloatingWidget();
      this.emit('tick');
    }

    stopAndSave() {
      const calc = this.getCalculatedTime();
      const elapsed = calc.elapsedMs;

      // Save if session ran for at least 1 second (1000ms) and wasn't already auto-saved on natural finish
      if (elapsed >= 1000 && this.state.status !== 'finished') {
        this.saveSession(this.state.label, elapsed);
      }
      this.reset();
    }

    skipPhase() {
      if (this.state.mode === 'dual' && this.state.dualPhase === 1) {
        this.playBeep(587, 0.1, 'triangle', 0.12);
        this.state.dualPhase = 2;
        this.state.accumulatedMs = 0;
        this.state.startTimestamp = Date.now();
        this.saveState();
        this.emit('tick');
      }
    }

    setPreset(preset) {
      if (this.state.status === 'running') {
        this.pause();
      }
      this.state.mode = preset.mode;
      this.state.label = preset.label;
      this.state.presetId = preset.id || preset.label;
      this.state.accumulatedMs = 0;
      this.state.startTimestamp = 0;
      this.state.status = 'idle';
      this.state.dualPhase = 1;

      if (preset.mode === 'countdown') {
        this.state.totalSecs = preset.secs || 300;
      } else if (preset.mode === 'dual') {
        this.state.dualPhase1Secs = preset.secs1 || 900;
        this.state.dualPhase2Secs = preset.secs2 || 1200;
      }

      this.saveState();
      this.updateFloatingWidget();
      this.emit('tick');
    }

    setCustomMinutes(mins) {
      if (mins < 1 || mins > 600) return;
      this.setPreset({
        id: `custom_${mins}m`,
        mode: 'countdown',
        label: `${mins}m Custom`,
        secs: mins * 60
      });
    }

    // Backend + LocalStorage Mirror Session Storage APIs
    _loadLocalSessionsBackup() {
      if (window.storage) {
        return window.storage.get('kiosk_timer_sessions_backup_v1', []);
      }
      try {
        const raw = localStorage.getItem('kiosk_timer_sessions_backup_v1');
        if (raw) {
          const parsed = JSON.parse(raw);
          if (Array.isArray(parsed)) return parsed;
        }
      } catch (e) {}
      return [];
    }

    _saveLocalSessionsBackup(list) {
      if (window.storage) {
        window.storage.set('kiosk_timer_sessions_backup_v1', list || []);
        return;
      }
      try {
        localStorage.setItem('kiosk_timer_sessions_backup_v1', JSON.stringify(list || []));
      } catch (e) {}
    }

    async saveSession(label, durationMs) {
      const nowMs = Date.now();
      const localEntry = {
        id: `${nowMs}_${Math.floor(Math.random() * 1000000)}`,
        label: label || 'Focus Session',
        duration_ms: Math.round(durationMs),
        timestamp: nowMs
      };
      const backup = this._loadLocalSessionsBackup();
      backup.unshift(localEntry);
      this._saveLocalSessionsBackup(backup.slice(0, 1000));

      try {
        const res = await fetch(SESSIONS_API, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(localEntry)
        });
        if (res.ok) {
          const data = await res.json();
          if (data && data.session) {
            // Update local backup ID if server assigned one
            const updated = this._loadLocalSessionsBackup().map(s => s.id === localEntry.id ? data.session : s);
            this._saveLocalSessionsBackup(updated);
          }
          this.emit('session-saved');
        }
      } catch (e) {
        console.error('Failed to save timer session to backend', e);
        this.emit('session-saved');
      }
    }

    async fetchSessions() {
      const localBackup = this._loadLocalSessionsBackup();
      try {
        const res = await fetch(SESSIONS_API);
        if (res.ok) {
          const data = await res.json();
          let serverSessions = data.sessions || [];
          const serverIds = new Set(serverSessions.map(s => String(s.id)));

          // If local backup has sessions not on the server, re-sync them to SQLite
          const missingOnServer = localBackup.filter(s => s && s.id && !serverIds.has(String(s.id)));
          if (missingOnServer.length > 0) {
            for (const item of [...missingOnServer].reverse()) {
              try {
                await fetch(SESSIONS_API, {
                  method: 'POST',
                  headers: { 'Content-Type': 'application/json' },
                  body: JSON.stringify(item)
                });
              } catch (err) {}
            }
            const res2 = await fetch(SESSIONS_API);
            if (res2.ok) {
              const data2 = await res2.json();
              serverSessions = data2.sessions || serverSessions;
            }
          }

          this.sessions = serverSessions;
          this._saveLocalSessionsBackup(this.sessions);
          this.emit('sessions-loaded', this.sessions);
          return this.sessions;
        }
      } catch (e) {
        console.error('Failed to fetch timer sessions', e);
      }
      this.sessions = localBackup;
      this.emit('sessions-loaded', this.sessions);
      return this.sessions;
    }

    async deleteSession(id) {
      const filtered = this._loadLocalSessionsBackup().filter(s => String(s.id) !== String(id));
      this._saveLocalSessionsBackup(filtered);
      try {
        const res = await fetch(SESSIONS_API, {
          method: 'DELETE',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ id })
        });
        if (res.ok) {
          this.sessions = this.sessions.filter(s => String(s.id) !== String(id));
          this.emit('session-deleted', id);
          return true;
        }
      } catch (e) {
        console.error('Failed to delete timer session', e);
      }
      this.sessions = filtered;
      this.emit('session-deleted', id);
      return true;
    }

    async clearAllSessions() {
      this._saveLocalSessionsBackup([]);
      try {
        const res = await fetch(SESSIONS_API, {
          method: 'DELETE',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ id: 'all' })
        });
        if (res.ok) {
          this.sessions = [];
          this.emit('sessions-loaded', []);
          return true;
        }
      } catch (e) {
        console.error('Failed to clear timer sessions', e);
      }
      return false;
    }

    // Event Dispatcher
    emit(eventName, data) {
      if (window.bus) {
        window.bus.emit(`kiosk-timer-${eventName}`, { timer: this, data });
      } else {
        document.dispatchEvent(new CustomEvent(`kiosk-timer-${eventName}`, {
          detail: { timer: this, data }
        }));
      }
    }

    // Bind Top Nav Integrated Global Timer
    bindNavTimer() {
      // Remove any legacy floating widget if it exists in DOM
      const legacyWidget = document.getElementById('globalTimerWidget');
      if (legacyWidget) legacyWidget.remove();

      const toggleBtn = document.getElementById('navTimerToggleBtn');
      if (toggleBtn && !toggleBtn._bound) {
        toggleBtn._bound = true;
        toggleBtn.addEventListener('click', (e) => {
          e.preventDefault();
          e.stopPropagation();
          this.toggle();
        });
      }

      const stopBtn = document.getElementById('navTimerStopBtn');
      if (stopBtn && !stopBtn._bound) {
        stopBtn._bound = true;
        stopBtn.addEventListener('click', (e) => {
          e.preventDefault();
          e.stopPropagation();
          this.stopAndSave();
        });
      }

      const displayEl = document.getElementById('navTimerDisplay');
      if (displayEl && !displayEl._bound) {
        displayEl._bound = true;
        displayEl.addEventListener('click', (e) => {
          if (window.location.pathname.startsWith('/arena')) {
            e.preventDefault();
            const tabTimer = document.getElementById('tabBtnTimer');
            if (tabTimer) tabTimer.click();
          }
        });
      }
    }

    injectMobileBottomDock() {
      if (document.getElementById('globalMobileDock')) return;

      const dock = document.createElement('nav');
      dock.id = 'globalMobileDock';
      dock.className = 'global-mobile-dock';
      dock.setAttribute('aria-label', 'Mobile Navigation');

      const currentPath = window.location.pathname;
      const navItems = [
        {
          name: 'Dashboard',
          href: '/',
          active: currentPath === '/' || currentPath === '',
          icon: '<svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"></path><polyline points="9 22 9 12 15 12 15 22"></polyline></svg>'
        },
        {
          name: 'Profile',
          href: '/analytics',
          active: currentPath.startsWith('/analytics'),
          icon: '<svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"></path><circle cx="12" cy="7" r="4"></circle></svg>'
        },
        {
          name: 'Arena',
          href: '/arena',
          active: currentPath.startsWith('/arena'),
          icon: '<svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"></polygon></svg>'
        },
        {
          name: 'Drive',
          href: '/drive',
          active: currentPath.startsWith('/drive') || currentPath.startsWith('/doc'),
          icon: '<svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"></path></svg>'
        }
      ];

      dock.innerHTML = navItems.map(item => `
        <a href="${item.href}" class="dock-item dock-item--${item.name.toLowerCase()} ${item.active ? 'active' : ''}">
          <span class="dock-icon">${item.icon}</span>
          <span class="dock-label">${item.name}</span>
        </a>
      `).join('');

      document.body.appendChild(dock);
    }

    updateNavTimer() {
      this.bindNavTimer();

      const navTimer = document.getElementById('navGlobalTimer');
      const navSep = document.getElementById('navTimerSep');
      if (!navTimer) return;

      // Only show if running, paused, or finished
      if (this.state.status === 'idle') {
        navTimer.style.display = 'none';
        if (navSep) navSep.style.display = 'none';
        return;
      }

      // Visible in top bar across all pages and Arena tabs (Timer, Mental Math, Typing, Puzzles)
      navTimer.style.display = 'inline-flex';
      if (navSep) navSep.style.display = 'inline';

      // Update state classes
      navTimer.classList.toggle('running', this.state.status === 'running');
      navTimer.classList.toggle('paused', this.state.status === 'paused');
      navTimer.classList.toggle('finished', this.state.status === 'finished');

      const displayEl = document.getElementById('navTimerDisplay');
      const toggleBtn = document.getElementById('navTimerToggleBtn');

      const calc = this.getCalculatedTime();

      if (displayEl) {
        displayEl.textContent = calc.formatted;
        let tooltip = `${this.state.label} (${calc.formatted})`;
        if (this.state.mode === 'dual') {
          tooltip += ` — ${this.state.dualPhase === 1 ? 'Phase 1: Think' : 'Phase 2: Code'}`;
        }
        displayEl.title = tooltip;
      }

      if (toggleBtn) {
        if (this.state.status === 'running') {
          toggleBtn.textContent = '⏸';
          toggleBtn.title = 'Pause Timer (Alt+P)';
        } else if (this.state.status === 'paused') {
          toggleBtn.textContent = '▶';
          toggleBtn.title = 'Resume Timer (Alt+P)';
        } else if (this.state.status === 'finished') {
          toggleBtn.textContent = '↺';
          toggleBtn.title = 'Restart Timer (Alt+P)';
        }
      }
    }

    updateFloatingWidget() {
      this.updateNavTimer();
    }

    initLoop() {
      let lastHeartbeat = Date.now();
      // High-frequency tick loop
      setInterval(() => {
        const now = Date.now();
        const delta = now - lastHeartbeat;
        lastHeartbeat = now;

        // If delta > 5000ms, the system went to sleep or was suspended
        if (delta > 5000 && this.state.status === 'running') {
          console.warn('System sleep/suspension detected. Pausing timer to prevent ghost completion.');
          this.pause();
        }

        // Always listen to localStorage changes across tabs
        this.loadState();

        this.emit('tick');
        this.updateFloatingWidget();
      }, 100);
    }

    toggleHelpModal() {
      let modal = document.getElementById('globalHelpModal');
      if (modal) {
        if (modal.style.display === 'none') {
          modal.style.display = 'flex';
        } else {
          modal.style.display = 'none';
        }
        return;
      }

      if (!document.body) {
        document.addEventListener('DOMContentLoaded', () => this.toggleHelpModal());
        return;
      }

      modal = document.createElement('div');
      modal.id = 'globalHelpModal';
      modal.className = 'global-help-overlay';
      modal.setAttribute('role', 'dialog');
      modal.setAttribute('aria-modal', 'true');
      modal.setAttribute('aria-label', 'Keyboard Shortcuts Help');

      modal.innerHTML = `
        <div class="global-help-card" onclick="event.stopPropagation()">
          <div class="global-help-header">
            <span class="global-help-title">OMNIDASH • KEYBOARD SHORTCUTS</span>
            <button type="button" class="global-help-close-btn" id="globalHelpCloseBtn" title="Close (Esc)">✕</button>
          </div>

          <div class="global-help-section-title">GLOBAL NAVIGATION</div>
          <div class="global-help-list">
            <div class="global-help-row">
              <span class="global-help-action">Dashboard</span>
              <kbd class="global-help-key">1</kbd>
            </div>
            <div class="global-help-row">
              <span class="global-help-action">Profile &amp; Analytics</span>
              <kbd class="global-help-key">2</kbd>
            </div>
            <div class="global-help-row">
              <span class="global-help-action">Arena &amp; Practice</span>
              <kbd class="global-help-key">3</kbd>
            </div>
            <div class="global-help-row">
              <span class="global-help-action">Drive &amp; Storage</span>
              <kbd class="global-help-key">4</kbd>
            </div>
            <div class="global-help-row">
              <span class="global-help-action">Quick Jump Sequence</span>
              <span class="global-help-keys"><kbd class="global-help-key">g</kbd> then <kbd class="global-help-key">d</kbd> / <kbd class="global-help-key">p</kbd> / <kbd class="global-help-key">a</kbd> / <kbd class="global-help-key">v</kbd> / <kbd class="global-help-key">r</kbd></span>
            </div>
            <div class="global-help-row">
              <span class="global-help-action">Toggle Ritual</span>
              <span class="global-help-keys"><kbd class="global-help-key">r</kbd> or <kbd class="global-help-key">g r</kbd></span>
            </div>
            <div class="global-help-row">
              <span class="global-help-action">Cycle Tabs (Prev / Next)</span>
              <span class="global-help-keys"><kbd class="global-help-key">[</kbd> / <kbd class="global-help-key">]</kbd></span>
            </div>
            <div class="global-help-row">
              <span class="global-help-action">Toggle Help Window</span>
              <span class="global-help-keys"><kbd class="global-help-key">?</kbd> or <kbd class="global-help-key">F1</kbd> or <kbd class="global-help-key">Alt+H</kbd></span>
            </div>
          </div>

          <div class="global-help-section-title">ARENA SUB-TABS (ON ARENA PAGE)</div>
          <div class="global-help-list">
            <div class="global-help-row">
              <span class="global-help-action">Focus Timer</span>
              <kbd class="global-help-key">t</kbd>
            </div>
            <div class="global-help-row">
              <span class="global-help-action">Mental Math (Zetamac)</span>
              <kbd class="global-help-key">m</kbd>
            </div>
            <div class="global-help-row">
              <span class="global-help-action">Typing Practice</span>
              <kbd class="global-help-key">c</kbd>
            </div>
            <div class="global-help-row">
              <span class="global-help-action">Quant Puzzles</span>
              <kbd class="global-help-key">p</kbd>
            </div>
          </div>

          <div class="global-help-section-title">FOCUS TIMER &amp; UTILITIES</div>
          <div class="global-help-list">
            <div class="global-help-row">
              <span class="global-help-action">Start / Pause Focus Clock</span>
              <kbd class="global-help-key">Space</kbd>
            </div>
            <div class="global-help-row">
              <span class="global-help-action">End Session &amp; Save</span>
              <kbd class="global-help-key">Alt+S</kbd>
            </div>
            <div class="global-help-row">
              <span class="global-help-action">Reset Focus Timer</span>
              <kbd class="global-help-key">Alt+R</kbd>
            </div>
            <div class="global-help-row">
              <span class="global-help-action">Toggle Minimalist Zen Mode</span>
              <kbd class="global-help-key">Z</kbd>
            </div>
          </div>

          <div class="global-help-footer">
            <span>Press <kbd class="global-help-key" style="padding: 0 4px; font-size: 10px;">Esc</kbd> or <kbd class="global-help-key" style="padding: 0 4px; font-size: 10px;">?</kbd> to dismiss</span>
            <a href="/reference" title="Open complete technical documentation">Full Specs →</a>
          </div>
        </div>
      `;

      modal.addEventListener('click', () => {
        modal.style.display = 'none';
      });

      document.body.appendChild(modal);

      const closeBtn = document.getElementById('globalHelpCloseBtn');
      if (closeBtn) {
        closeBtn.addEventListener('click', () => {
          modal.style.display = 'none';
        });
      }
    }

    bindGlobalShortcuts() {
      let leaderKey = null;
      let leaderTimeout = null;

      const pageList = [
        { path: '/', match: p => p === '' || p === '/' },
        { path: '/analytics', match: p => p.startsWith('/analytics') || p.startsWith('/profile') },
        { path: '/arena', match: p => p.startsWith('/arena') || p.startsWith('/puzzles') || p.startsWith('/quant') },
        { path: '/drive', match: p => p.startsWith('/drive') || p.startsWith('/docs') || p.startsWith('/storage') || p.startsWith('/vault') }
      ];

      function navigateTo(targetPath) {
        if (targetPath === '/') {
          if (window.location.pathname !== '/') window.location.href = '/';
        } else if (targetPath === '/analytics') {
          if (!window.location.pathname.startsWith('/analytics')) window.location.href = '/analytics';
        } else if (targetPath === '/arena') {
          if (!window.location.pathname.startsWith('/arena')) window.location.href = '/arena';
        } else if (targetPath === '/drive') {
          if (!window.location.pathname.startsWith('/drive')) window.location.href = '/drive';
        } else {
          window.location.href = targetPath;
        }
      }

      function cyclePage(direction) {
        const cur = window.location.pathname;
        let idx = pageList.findIndex(r => r.match(cur));
        if (idx === -1) idx = 0;
        let nextIdx = (idx + direction + pageList.length) % pageList.length;
        navigateTo(pageList[nextIdx].path);
      }

      window.addEventListener('keydown', (e) => {
        const active = document.activeElement;
        const tag = (active && active.tagName) || '';
        const isRealInput = (
          ['INPUT', 'SELECT', 'TEXTAREA'].includes(tag) ||
          (active && active.isContentEditable)
        );

        // Help Modal and Ritual Tray dismissal on Esc
        const helpModal = document.getElementById('globalHelpModal');
        const isHelpOpen = helpModal && helpModal.style.display !== 'none';
        const ritualTray = document.getElementById('dailyRitualTray');
        const isRitualOpen = ritualTray && ritualTray.classList.contains('open');

        if (e.key === 'Escape') {
          if (isHelpOpen) {
            e.preventDefault();
            helpModal.style.display = 'none';
            return;
          }
          if (isRitualOpen) {
            e.preventDefault();
            window.closeDailyRitualTray();
            return;
          }
          if (active && typeof active.blur === 'function') {
            active.blur();
          }
          return;
        }

        // Help Window shortcut: '?' (Shift+/), 'F1', or 'Alt+H'
        const isHelpKey = (e.key === '?' || (e.shiftKey && (e.key === '/' || e.code === 'Slash')) || e.key === 'F1' || (e.altKey && (e.key === 'h' || e.key === 'H')));
        if (isHelpKey) {
          // In real text fields, allow typing '?' unless Alt+H or F1 is pressed
          if (isRealInput && e.key !== 'F1' && !e.altKey) {
            return;
          }
          e.preventDefault();
          this.toggleHelpModal();
          return;
        }

        if (isHelpOpen) {
          if (e.key === '?' || (e.shiftKey && (e.key === '/' || e.code === 'Slash'))) {
            e.preventDefault();
            helpModal.style.display = 'none';
            return;
          }
          return;
        }

        // Focus Timer controls: Alt+P, Alt+S, Alt+R
        if (e.altKey && (e.key === 'p' || e.key === 'P')) {
          e.preventDefault();
          this.toggle();
          return;
        }
        if (e.altKey && (e.key === 's' || e.key === 'S')) {
          e.preventDefault();
          this.stopAndSave();
          return;
        }
        if (e.altKey && !e.shiftKey && (e.key === 'r' || e.key === 'R')) {
          e.preventDefault();
          this.reset();
          return;
        }
        // Ritual shortcut: Alt+Shift+R
        if (e.altKey && e.shiftKey && (e.key === 'r' || e.key === 'R')) {
          e.preventDefault();
          window.toggleDailyRitualTray();
          return;
        }

        // Alt-based tab navigation & cycling (works everywhere)
        if (e.altKey && !e.ctrlKey && !e.metaKey) {
          if (e.key === '1' || e.code === 'Digit1') { e.preventDefault(); navigateTo('/'); return; }
          if (e.key === '2' || e.code === 'Digit2') { e.preventDefault(); navigateTo('/analytics'); return; }
          if (e.key === '3' || e.code === 'Digit3') { e.preventDefault(); navigateTo('/arena'); return; }
          if (e.key === '4' || e.code === 'Digit4') { e.preventDefault(); navigateTo('/drive'); return; }
          if (e.key === '[' || e.code === 'BracketLeft') { e.preventDefault(); cyclePage(-1); return; }
          if (e.key === ']' || e.code === 'BracketRight') { e.preventDefault(); cyclePage(1); return; }
        }

        // If user is actively typing in a REAL text field, textarea, or search bar, don't trigger single-key actions
        if (isRealInput) return;

        // Bracket Page Cycling: '[' (prev page) and ']' (next page)
        if (!e.ctrlKey && !e.altKey && !e.metaKey) {
          if (e.key === '[' || e.code === 'BracketLeft') {
            e.preventDefault();
            cyclePage(-1);
            return;
          }
          if (e.key === ']' || e.code === 'BracketRight') {
            e.preventDefault();
            cyclePage(1);
            return;
          }
        }

        // Two-key Leader sequence: 'g' then destination key
        if (leaderKey === 'g') {
          clearTimeout(leaderTimeout);
          leaderKey = null;
          const k = e.key.toLowerCase();
          if (k === 'd') { e.preventDefault(); navigateTo('/'); return; }
          if (k === 'p') { e.preventDefault(); navigateTo('/analytics'); return; }
          if (k === 'a') { e.preventDefault(); navigateTo('/arena'); return; }
          if (k === 'v' || k === 's' || k === 'f') { e.preventDefault(); navigateTo('/drive'); return; }
          if (k === 'r') { e.preventDefault(); window.toggleDailyRitualTray(); return; }
          if (k === 'h' || k === '?') { e.preventDefault(); this.toggleHelpModal(); return; }
        }

        if (e.key === 'g' && !e.ctrlKey && !e.altKey && !e.metaKey) {
          leaderKey = 'g';
          leaderTimeout = setTimeout(() => { leaderKey = null; }, 1200);
          return;
        }

        // Direct single-digit navigation: 1, 2, 3, 4
        if (!e.ctrlKey && !e.altKey && !e.metaKey) {
          if (e.key === '1') { e.preventDefault(); navigateTo('/'); return; }
          if (e.key === '2') { e.preventDefault(); navigateTo('/analytics'); return; }
          if (e.key === '3') { e.preventDefault(); navigateTo('/arena'); return; }
          if (e.key === '4') { e.preventDefault(); navigateTo('/drive'); return; }
        }

        // Single-key shortcut: 'r' toggles Ritual
        if (!e.ctrlKey && !e.altKey && !e.metaKey && (e.key === 'r' || e.key === 'R')) {
          e.preventDefault();
          window.toggleDailyRitualTray();
          return;
        }

        // Arena sub-tab switching (when viewing Arena)
        if (window.location.pathname.startsWith('/arena') && !e.ctrlKey && !e.altKey && !e.metaKey) {
          const k = e.key.toLowerCase();
          const arenaTabs = {
            't': 'timer-view',
            'm': 'zetamac-view',
            'c': 'typing-view',
            'p': 'puzzles-view'
          };
          if (arenaTabs[k]) {
            e.preventDefault();
            const btn = document.querySelector(`.arena-tab-btn[data-target="${arenaTabs[k]}"]`);
            if (btn) btn.click();
            return;
          }
        }
      });
    }

    bindStorageSync() {
      window.addEventListener('storage', (e) => {
        if (e.key === STORAGE_KEY) {
          this.loadState();
          this.updateFloatingWidget();
          this.emit('tick');
        } else if (e.key && e.key.startsWith('commitments_')) {
          this.syncRitualTrayUI();
        }
      });
    }
  }

  // Initialize and attach to window
  window.GlobalTimer = new GlobalTimerService();
})();
