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

      // Handle back-forward cache restores (swipe back / history navigation)
      window.addEventListener('pageshow', () => {
        this.syncNavLinksActive();
        this.updateNavTimer();
      });
      window.addEventListener('popstate', () => {
        this.syncNavLinksActive();
      });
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
      this.syncNavLinksActive();
    }

    syncNavLinksActive() {
      const path = window.location.pathname;
      const links = document.querySelectorAll('.od-nav__link');
      const isDash = path === '/' || path === '';
      const isProfile = path.startsWith('/profile') || path.startsWith('/analytics');
      const isArena = path.startsWith('/arena') || path.startsWith('/puzzles') || path.startsWith('/quant');
      const isDrive = path.startsWith('/drive') || path.startsWith('/storage') || path.startsWith('/docs') || path.startsWith('/vault');

      if (links.length) {
        links.forEach(link => {
          let active = false;
          if (link.classList.contains('od-nav__link--dash') && isDash) active = true;
          else if (link.classList.contains('od-nav__link--profile') && isProfile) active = true;
          else if (link.classList.contains('od-nav__link--arena') && isArena) active = true;
          else if (link.classList.contains('od-nav__link--drive') && isDrive) active = true;

          link.classList.toggle('active', active);
          if (active) {
            link.setAttribute('aria-current', 'page');
          } else {
            link.removeAttribute('aria-current');
          }
        });
      }

      const dockItems = document.querySelectorAll('#globalMobileDock .dock-item');
      if (dockItems.length) {
        dockItems.forEach(item => {
          let active = false;
          if (item.classList.contains('dock-item--dashboard') && isDash) active = true;
          else if (item.classList.contains('dock-item--profile') && isProfile) active = true;
          else if (item.classList.contains('dock-item--arena') && isArena) active = true;
          else if (item.classList.contains('dock-item--drive') && isDrive) active = true;

          item.classList.toggle('active', active);
        });
      }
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
        const raw = window.storage ? window.storage.get(this.getRitualStorageKey()) : JSON.parse(localStorage.getItem(this.getRitualStorageKey()) || 'null');
        return raw || { math: false, prob: false, cp: false, course: false, os: false };
      } catch (e) {
        return { math: false, prob: false, cp: false, course: false, os: false };
      }
    }

    saveRitualCommitments(data) {
      try {
        if (window.storage) window.storage.set(this.getRitualStorageKey(), data);
        else localStorage.setItem(this.getRitualStorageKey(), JSON.stringify(data));
      } catch (e) {}
    }

    syncRitualTrayUI() {
      // 1. Inject custom checkbox SVGs if needed
      if (typeof window.injectCustomCheckboxes === 'function') {
        window.injectCustomCheckboxes();
      }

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
        const hist = (window.storage ? window.storage.get('commitments_history') : JSON.parse(localStorage.getItem('commitments_history') || 'null')) || {};
        const today = this.getRitualStorageKey().replace('commitments_', '');
        if (count === 4) {
          hist[today] = true;
        } else {
          delete hist[today];
        }
        if (window.storage) window.storage.set('commitments_history', hist);
        else localStorage.setItem('commitments_history', JSON.stringify(hist));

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
        const cachedStreak = parseInt((window.storage ? window.storage.get('commitments_streak') : localStorage.getItem('commitments_streak')) || '0', 10);
        if (cachedStreak > streak && !hist[today]) {
          streak = cachedStreak;
        }
        if (window.storage) window.storage.set('commitments_streak', streak);
        else localStorage.setItem('commitments_streak', String(streak));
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
              if (window.storage) window.storage.set('commitments_history', data.history);
              else localStorage.setItem('commitments_history', JSON.stringify(data.history));
            }
            if (typeof data.streak === 'number') {
              if (window.storage) window.storage.set('commitments_streak', data.streak);
              else localStorage.setItem('commitments_streak', String(data.streak));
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
              if (window.storage) window.storage.set('commitments_history', resData.history);
              else localStorage.setItem('commitments_history', JSON.stringify(resData.history));
            }
            if (typeof resData.streak === 'number') {
              if (window.storage) window.storage.set('commitments_streak', resData.streak);
              else localStorage.setItem('commitments_streak', String(resData.streak));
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
          // If status was marked running, check if it finished while the page was backgrounded/reloaded
          if (parsed && parsed.status === 'running' && parsed.startTimestamp) {
            const ageMs = Date.now() - parsed.startTimestamp;
            const targetSecs = parsed.mode === 'dual'
              ? (parsed.dualPhase === 1 ? parsed.dualPhase1Secs : parsed.dualPhase2Secs)
              : (parsed.totalSecs || 2700);
            const targetMs = (targetSecs || 0) * 1000;
            const elapsed = (parsed.accumulatedMs || 0) + ageMs;

            if (targetMs > 0 && elapsed >= targetMs) {
              parsed.status = 'finished';
              parsed.accumulatedMs = targetMs;
            }
          }
          this.state = Object.assign({}, this.state, parsed);
          if (this.state.status === 'running' && this.worker) {
            this.worker.postMessage('start');
          }
        }
      } catch (e) {
        console.warn('Could not load timer state from localStorage', e);
      }
    }

    // Audio Chime via Consolidated Audio Service
    playBeep(freq, duration = 0.15, type = 'sine', volume = 0.15) {
      if (this.state.muted) return;
      if (window.audioService) {
        window.audioService.playBeep(freq, duration, type, volume);
      }
    }

    playAlertChime() {
      if (this.state.muted) return;
      if (window.audioService) {
        window.audioService.playAlertChime();
      }
    }

    // Pure Timer Calculation (no side effects)
    compute() {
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
          elapsedMs: elapsedMs,
          targetMs: 0
        };
      }

      // Countdown Mode
      let targetSecs = this.state.totalSecs;
      if (this.state.mode === 'dual') {
        targetSecs = this.state.dualPhase === 1 ? this.state.dualPhase1Secs : this.state.dualPhase2Secs;
      }

      const targetMs = (targetSecs || 0) * 1000;
      let remainingMs = Math.max(0, targetMs - elapsedMs);
      const isFinished = this.state.status === 'finished' || (targetMs > 0 && remainingMs <= 0 && this.state.status === 'running');
      const pct = targetMs > 0 ? Math.max(0, Math.min(100, (remainingMs / targetMs) * 100)) : 0;

      return {
        ms: remainingMs,
        formatted: this.formatDigital(remainingMs),
        pct: pct,
        isFinished: isFinished,
        elapsedMs: elapsedMs,
        targetMs: targetMs
      };
    }

    getCalculatedTime() {
      return this.compute();
    }

    // Side effects on timer elapsed: phase transition, chime, session save
    onElapsed() {
      if (this.state.status !== 'running') return;
      if (this.state.mode === 'stopwatch') return;

      let targetSecs = this.state.totalSecs;
      if (this.state.mode === 'dual') {
        targetSecs = this.state.dualPhase === 1 ? this.state.dualPhase1Secs : this.state.dualPhase2Secs;
      }

      const targetMs = (targetSecs || 0) * 1000;
      const elapsedMs = this.state.accumulatedMs + (Date.now() - this.state.startTimestamp);

      if (targetMs > 0 && elapsedMs >= targetMs) {
        if (this.state.mode === 'dual' && this.state.dualPhase === 1) {
          this.playAlertChime();
          this.state.dualPhase = 2;
          this.state.accumulatedMs = 0;
          this.state.startTimestamp = Date.now();
          this.saveState();
        } else {
          this.state.status = 'finished';
          this.state.accumulatedMs = targetMs;
          this.playAlertChime();
          this.saveState();
          this.saveSession(this.state.label, targetMs);
          if (this.worker) {
            this.worker.postMessage('stop');
          }
          if (typeof window !== 'undefined' && 'Notification' in window && Notification.permission === 'granted' && document.hidden) {
            try {
              new Notification('⏰ Focus Session Complete!', {
                body: `${this.state.label} has finished. Great work!`,
                icon: '/static/logo.svg'
              });
            } catch (e) {}
          }
        }
      }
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
      if (this.worker) {
        this.worker.postMessage('start');
      }
      if (typeof window !== 'undefined' && 'Notification' in window && Notification.permission === 'default') {
        Notification.requestPermission().catch(() => {});
      }
      this.emit('tick');
    }

    pause() {
      if (this.state.status === 'running') {
        this.state.accumulatedMs += (Date.now() - this.state.startTimestamp);
        this.state.status = 'paused';
        this.playBeep(440, 0.08, 'sine', 0.1);
        this.saveState();
        this.updateFloatingWidget();
        if (this.worker) {
          this.worker.postMessage('stop');
        }
        if (this._originalTitle) {
          document.title = this._originalTitle;
        }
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
      if (this.worker) {
        this.worker.postMessage('stop');
      }
      if (this._originalTitle) {
        document.title = this._originalTitle;
      }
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
        this.state.startTimestamp = this.state.status === 'running' ? Date.now() : 0;
        this.saveState();
        this.updateFloatingWidget();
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
      try {
        if (window.api) {
          await window.api.del(SESSIONS_API, { id });
        } else {
          const res = await fetch(SESSIONS_API, {
            method: 'DELETE',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ id })
          });
          if (!res.ok) throw new Error(`HTTP ${res.status}`);
        }
        const filtered = this._loadLocalSessionsBackup().filter(s => String(s.id) !== String(id));
        this._saveLocalSessionsBackup(filtered);
        this.sessions = this.sessions.filter(s => String(s.id) !== String(id));
        this.emit('session-deleted', id);
        return true;
      } catch (e) {
        console.error('Failed to delete timer session', e);
        return false;
      }
    }

    async clearAllSessions() {
      try {
        if (window.api) {
          await window.api.del(SESSIONS_API, { id: 'all' });
        } else {
          const res = await fetch(SESSIONS_API, {
            method: 'DELETE',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ id: 'all' })
          });
          if (!res.ok) throw new Error(`HTTP ${res.status}`);
        }
        this._saveLocalSessionsBackup([]);
        this.sessions = [];
        this.emit('sessions-loaded', []);
        return true;
      } catch (e) {
        console.error('Failed to clear timer sessions', e);
        return false;
      }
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
          href: '/profile',
          active: currentPath.startsWith('/profile') || currentPath.startsWith('/analytics'),
          icon: '<svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"></path><circle cx="12" cy="7" r="4"></circle></svg>'
        },
        {
          name: 'Arena',
          href: '/arena',
          active: currentPath.startsWith('/arena') || currentPath.startsWith('/puzzles') || currentPath.startsWith('/quant'),
          icon: '<svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"></polygon></svg>'
        },
        {
          name: 'Drive',
          href: '/drive',
          active: currentPath.startsWith('/drive') || currentPath.startsWith('/storage') || currentPath.startsWith('/docs') || currentPath.startsWith('/vault'),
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

      // Update browser tab title dynamically so user can see timer when working in other tabs
      if (!this._originalTitle && document.title && !document.title.startsWith('(') && !document.title.startsWith('[')) {
        this._originalTitle = document.title;
      }
      if (this.state.status === 'running') {
        document.title = `(${calc.formatted}) ${this.state.label} • OmniDash`;
      } else if (this.state.status === 'finished') {
        document.title = `(00:00) ⏰ Time's Up! • OmniDash`;
      } else if (this.state.status === 'paused' && this._originalTitle) {
        document.title = `[Paused ${calc.formatted}] ${this._originalTitle}`;
      } else if (this.state.status === 'idle' && this._originalTitle) {
        document.title = this._originalTitle;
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

    initWorker() {
      if (typeof Worker === 'undefined') return;
      try {
        this.worker = new Worker('/static/js/timer-worker.js?v=4.0');
        this.worker.onmessage = () => {
          if (this.state.status === 'running') {
            this.tick();
          }
        };
        if (this.state.status === 'running') {
          this.worker.postMessage('start');
        }
      } catch (e) {
        try {
          const blob = new Blob([
            'let id = null; self.onmessage = function(e){ if(e.data === "start"){ if(!id) id = setInterval(() => self.postMessage("tick"), 500); } else if(e.data === "stop"){ if(id){ clearInterval(id); id = null; } } };'
          ], { type: 'application/javascript' });
          this.worker = new Worker(URL.createObjectURL(blob));
          this.worker.onmessage = () => {
            if (this.state.status === 'running') {
              this.tick();
            }
          };
          if (this.state.status === 'running') {
            this.worker.postMessage('start');
          }
        } catch (err) {
          console.warn('Worker background timer initialization failed:', err);
        }
      }
    }

    initLoop() {
      this.initWorker();

      this.tick = () => {
        if (this.state.status === 'running') {
          this.onElapsed();
        }

        const calc = this.compute();
        if (calc.formatted !== this._lastFormatted || this.state.status !== this._lastStatus) {
          this._lastFormatted = calc.formatted;
          this._lastStatus = this.state.status;
          this.updateFloatingWidget();
        }
        this.emit('tick');
      };

      if (window.ticker) {
        window.ticker.subscribe(this.tick, 100);
      } else {
        setInterval(this.tick, 100);
      }

      // Ensure immediate snap on tab visibility or window focus
      document.addEventListener('visibilitychange', () => {
        this.tick();
      });
      window.addEventListener('focus', () => {
        this.tick();
      });
    }

    toggleHelpModal() {
      let modal = document.getElementById('globalHelpModal');
      if (modal) {
        if (modal.style.display === 'none') {
          const body = modal.querySelector('.global-help-dynamic-body');
          if (body && window.keyRegistry) {
            body.innerHTML = window.keyRegistry.renderHelpModalRows();
          }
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

      const dynamicRows = window.keyRegistry
        ? window.keyRegistry.renderHelpModalRows()
        : '';

      modal.innerHTML = `
        <div class="global-help-card" onclick="event.stopPropagation()">
          <div class="global-help-header">
            <span class="global-help-title">OMNIDASH • KEYBOARD SHORTCUTS</span>
            <button type="button" class="global-help-close-btn" id="globalHelpCloseBtn" title="Close (Esc)">✕</button>
          </div>

          <div class="global-help-dynamic-body">
            ${dynamicRows}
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
        { path: '/profile', match: p => p.startsWith('/analytics') || p.startsWith('/profile') },
        { path: '/arena', match: p => p.startsWith('/arena') || p.startsWith('/puzzles') || p.startsWith('/quant') },
        { path: '/vault', match: p => p.startsWith('/drive') || p.startsWith('/docs') || p.startsWith('/storage') || p.startsWith('/vault') }
      ];

      function navigateTo(targetPath) {
        if (targetPath === '/') {
          if (window.location.pathname !== '/') window.location.href = '/';
        } else if (targetPath === '/profile') {
          if (!window.location.pathname.startsWith('/profile') && !window.location.pathname.startsWith('/analytics')) {
            window.location.href = '/profile';
          }
        } else if (targetPath === '/arena') {
          if (!window.location.pathname.startsWith('/arena')) window.location.href = '/arena';
        } else if (targetPath === '/vault') {
          if (!window.location.pathname.startsWith('/vault') && !window.location.pathname.startsWith('/drive')) {
            window.location.href = '/vault';
          }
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

      if (!window.keyRegistry) return;

      // 1. Escape: Close help modal or ritual tray
      window.keyRegistry.register({
        combo: 'escape',
        priority: 70,
        scope: 'modal',
        handler: () => {
          const helpModal = document.getElementById('globalHelpModal');
          if (helpModal && helpModal.style.display !== 'none') {
            helpModal.style.display = 'none';
            return true;
          }
          const ritualTray = document.getElementById('dailyRitualTray');
          if (ritualTray && ritualTray.classList.contains('open')) {
            if (typeof window.closeDailyRitualTray === 'function') {
              window.closeDailyRitualTray();
            }
            return true;
          }
          const active = document.activeElement;
          if (active && typeof active.blur === 'function') {
            active.blur();
          }
          return false; // let lower priority handlers (e.g. general modal close) run if not consumed
        }
      });

      // 2. Help Modal: ?, F1, Alt+H
      window.keyRegistry.register({
        keys: ['?', 'f1', 'alt+h'],
        category: 'Global Navigation',
        description: 'Toggle Help & Shortcuts Window',
        displayKey: '?',
        priority: 30,
        handler: () => {
          this.toggleHelpModal();
          return true;
        }
      });

      // 2b. Quick Capture: Ctrl+Q / Meta+Q
      window.keyRegistry.register({
        keys: ['ctrl+q', 'meta+q'],
        category: 'Global Navigation',
        description: 'Quick Capture (Deadline, Note, Attendance)',
        displayKey: 'Ctrl+Q',
        priority: 30,
        handler: () => {
          if (typeof window.openModal === 'function') {
            window.openModal('quickCaptureModal');
            const qcInput = document.getElementById('quickCaptureInput');
            if (qcInput) setTimeout(() => qcInput.focus(), 60);
          }
          return true;
        }
      });

      // 3. Focus Timer controls: Alt+P, Alt+S, Alt+R
      window.keyRegistry.register({
        combo: 'alt+p',
        category: 'Focus Timer & Utilities',
        description: 'Start / Pause Focus Clock',
        displayKey: 'Alt+P',
        priority: 25,
        handler: () => { this.toggle(); return true; }
      });
      window.keyRegistry.register({
        combo: 'alt+s',
        category: 'Focus Timer & Utilities',
        description: 'End Session & Save',
        displayKey: 'Alt+S',
        priority: 25,
        handler: () => { this.stopAndSave(); return true; }
      });
      window.keyRegistry.register({
        combo: 'alt+r',
        category: 'Focus Timer & Utilities',
        description: 'Reset Focus Timer',
        displayKey: 'Alt+R',
        priority: 25,
        handler: () => { this.reset(); return true; }
      });
      window.keyRegistry.register({
        combo: 'alt+shift+r',
        category: 'Global Navigation',
        description: 'Toggle Daily Ritual Tray',
        displayKey: 'Alt+Shift+R',
        priority: 25,
        handler: () => { window.toggleDailyRitualTray(); return true; }
      });

      // 4. Alt-based Page Navigation (Single-key collision resolved)
      window.keyRegistry.register({
        keys: ['alt+1'],
        category: 'Global Navigation',
        description: 'Dashboard',
        displayKey: 'Alt+1',
        priority: 15,
        scope: 'global',
        handler: () => { navigateTo('/'); return true; }
      });
      window.keyRegistry.register({
        keys: ['alt+2'],
        category: 'Global Navigation',
        description: 'Profile & Analytics',
        displayKey: 'Alt+2',
        priority: 15,
        scope: 'global',
        handler: () => { navigateTo('/profile'); return true; }
      });
      window.keyRegistry.register({
        keys: ['alt+3'],
        category: 'Global Navigation',
        description: 'Arena & Practice',
        displayKey: 'Alt+3',
        priority: 15,
        scope: 'global',
        handler: () => { navigateTo('/arena'); return true; }
      });
      window.keyRegistry.register({
        keys: ['alt+4'],
        category: 'Global Navigation',
        description: 'User Vault & Storage',
        displayKey: 'Alt+4',
        priority: 15,
        scope: 'global',
        handler: () => { navigateTo('/vault'); return true; }
      });

      // 5. Page cycling: [ and ] (single-key fast cycling)
      window.keyRegistry.register({
        keys: ['[', 'alt+['],
        category: 'Global Navigation',
        description: 'Cycle Page (Previous)',
        displayKey: '[',
        priority: 15,
        scope: 'global',
        handler: () => { cyclePage(-1); return true; }
      });
      window.keyRegistry.register({
        keys: [']', 'alt+]'],
        category: 'Global Navigation',
        description: 'Cycle Page (Next)',
        displayKey: ']',
        priority: 15,
        scope: 'global',
        handler: () => { cyclePage(1); return true; }
      });

      // 6. Ritual shortcut: Alt+R / Alt+Shift+R
      window.keyRegistry.register({
        keys: ['alt+r', 'alt+shift+r'],
        category: 'Global Navigation',
        description: 'Toggle Ritual Tray',
        displayKey: 'Alt+R',
        priority: 15,
        scope: 'global',
        handler: () => { window.toggleDailyRitualTray(); return true; }
      });

      // 7. Arena sub-tabs: t, m, c, p (when on Arena page)
      const arenaTabs = {
        't': { target: 'timer-view', desc: 'Focus Timer' },
        'm': { target: 'zetamac-view', desc: 'Mental Math (Zetamac)' },
        'c': { target: 'typing-view', desc: 'Typing Practice' },
        'p': { target: 'puzzles-view', desc: 'Quant Puzzles' },
      };
      for (const [k, info] of Object.entries(arenaTabs)) {
        window.keyRegistry.register({
          combo: k,
          category: 'Arena Sub-Tabs',
          description: info.desc,
          displayKey: k,
          priority: 20,
          scope: 'arena',
          when: () => window.location.pathname.startsWith('/arena'),
          handler: () => {
            const btn = document.querySelector(`.arena-tab-btn[data-target="${info.target}"]`);
            if (btn) btn.click();
            return true;
          }
        });
      }

      // 8. Leader key 'g' sequence
      window.keyRegistry.register({
        combo: 'g',
        category: 'Global Navigation',
        description: 'Quick Jump Sequence (g then d/p/a/v/r)',
        displayKey: 'g',
        priority: 12,
        handler: () => {
          leaderKey = 'g';
          clearTimeout(leaderTimeout);
          leaderTimeout = setTimeout(() => { leaderKey = null; }, 1200);
          return true;
        }
      });

      const leaderFollowers = {
        'd': () => navigateTo('/'),
        'p': () => navigateTo('/profile'),
        'a': () => navigateTo('/arena'),
        'v': () => navigateTo('/vault'),
        's': () => navigateTo('/vault'),
        'f': () => navigateTo('/vault'),
        'r': () => window.toggleDailyRitualTray(),
        'h': () => this.toggleHelpModal(),
      };

      for (const [key, fn] of Object.entries(leaderFollowers)) {
        window.keyRegistry.register({
          combo: key,
          priority: 25,
          when: () => leaderKey === 'g',
          handler: () => {
            leaderKey = null;
            clearTimeout(leaderTimeout);
            fn();
            return true;
          }
        });
      }
    }

    bindStorageSync() {
      window.addEventListener('storage', (e) => {
        if (e.key === STORAGE_KEY || e.key === 'omnidash:timer_state') {
          this.loadState();
          if (this.state.status === 'running' && this.worker) {
            this.worker.postMessage('start');
          } else if (this.state.status !== 'running' && this.worker) {
            this.worker.postMessage('stop');
          }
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
