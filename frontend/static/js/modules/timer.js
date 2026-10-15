// --- Versatile Timer Engine (Powered by OmniDash GlobalTimer) ---
(function () {
    const timerCard = document.getElementById('timerCard');
    const timerDisplay = document.getElementById('timerDisplay');
    const timerPhasePill = document.getElementById('timerPhasePill');
    const timerStartPauseBtn = document.getElementById('timerStartPauseBtn');
    const timerResetBtn = document.getElementById('timerResetBtn');
    const timerSkipPhaseBtn = document.getElementById('timerSkipPhaseBtn');
    const timerProgressWrap = document.getElementById('timerProgressWrap');
    const timerProgressFill = document.getElementById('timerProgressFill');
    const timerPresetBtns = document.querySelectorAll('.timer-preset-btn');
    const sessionLogList = document.getElementById('sessionLogList');

    function formatTimerDigits(str) {
      if (!str) return '';
      return str.replace(/:/g, '<span class="timer-colon">:</span>');
    }

    function updateArenaTimerUI() {
      if (!window.GlobalTimer) return;
      const gt = window.GlobalTimer.state;
      const calc = window.GlobalTimer.getCalculatedTime();

      // Update Phase Pill & Display
      if (gt.mode === 'stopwatch') {
        if (timerPhasePill) timerPhasePill.textContent = 'STOPWATCH';
        if (timerDisplay) timerDisplay.innerHTML = formatTimerDigits(calc.formatted);
        if (timerProgressWrap) timerProgressWrap.style.display = 'none';
        if (timerSkipPhaseBtn) timerSkipPhaseBtn.style.display = 'none';
      } else if (gt.mode === 'countdown') {
        const mins = Math.round(gt.totalSecs / 60);
        if (timerPhasePill) timerPhasePill.textContent = `COUNTDOWN (${mins}m)`;
        if (timerDisplay) timerDisplay.innerHTML = formatTimerDigits(calc.formatted);
        if (timerProgressWrap) {
          timerProgressWrap.style.display = 'block';
          if (timerProgressFill) timerProgressFill.style.width = calc.pct + '%';
        }
        if (timerSkipPhaseBtn) timerSkipPhaseBtn.style.display = 'none';
      } else if (gt.mode === 'dual') {
        const phaseTitle = gt.dualPhase === 1 ? 'PHASE 1: PEN & PAPER (THINKING)' : 'PHASE 2: CODE IMPLEMENTATION';
        if (timerPhasePill) timerPhasePill.textContent = phaseTitle;
        if (timerDisplay) timerDisplay.innerHTML = formatTimerDigits(calc.formatted);
        if (timerProgressWrap) {
          timerProgressWrap.style.display = 'block';
          if (timerProgressFill) timerProgressFill.style.width = calc.pct + '%';
        }
        if (timerSkipPhaseBtn) {
          timerSkipPhaseBtn.style.display = (gt.dualPhase === 1 && gt.status !== 'idle') ? 'inline-block' : 'none';
        }
      }

      // Update button labels & styles
      if (timerStartPauseBtn) {
        const updateBtnText = (btn, text) => {
          const textSpan = btn.querySelector('.btn-text');
          if (textSpan) {
            textSpan.textContent = text;
          } else {
            btn.textContent = text;
          }
        };

        if (gt.status === 'running') {
          updateBtnText(timerStartPauseBtn, 'Pause');
          timerStartPauseBtn.classList.add('is-running');
          if (timerCard) {
            timerCard.classList.add('is-running');
            timerCard.classList.remove('is-finished');
          }
        } else if (gt.status === 'paused') {
          updateBtnText(timerStartPauseBtn, 'Resume');
          timerStartPauseBtn.classList.remove('is-running');
          if (timerCard) {
            timerCard.classList.remove('is-running');
            timerCard.classList.remove('is-finished');
          }
        } else if (gt.status === 'finished') {
          updateBtnText(timerStartPauseBtn, 'Restart');
          timerStartPauseBtn.classList.remove('is-running');
          if (timerCard) {
            timerCard.classList.remove('is-running');
            timerCard.classList.add('is-finished');
          }
        } else {
          updateBtnText(timerStartPauseBtn, 'Start');
          timerStartPauseBtn.classList.remove('is-running');
          if (timerCard) {
            timerCard.classList.remove('is-running');
            timerCard.classList.remove('is-finished');
          }
        }
      }

      // Highlight active preset button
      timerPresetBtns.forEach(btn => {
        if (btn.classList.contains('timer-custom-go-btn')) return;
        const bMode = btn.dataset.mode;
        const bSecs = parseInt(btn.dataset.secs || '0', 10);
        const bLabel = btn.textContent.trim();

        let isActive = false;
        if (gt.mode === 'stopwatch' && bMode === 'stopwatch') isActive = true;
        else if (gt.mode === 'dual' && bMode === 'dual') isActive = true;
        else if (gt.mode === 'countdown' && bMode === 'countdown' && gt.totalSecs === bSecs) isActive = true;
        else if (gt.label === bLabel) isActive = true;

        btn.classList.toggle('active', isActive);
      });
    }

    // Attach Event Handlers
    if (timerDisplay) {
      timerDisplay.addEventListener('click', (e) => {
        if (e) e.stopPropagation();
        if (window.GlobalTimer) window.GlobalTimer.toggle();
      });
      timerDisplay.style.cursor = 'pointer';
      timerDisplay.setAttribute('title', 'Click or press Space to Start / Pause');
    }

    if (timerStartPauseBtn) {
      timerStartPauseBtn.addEventListener('click', () => {
        if (window.GlobalTimer) window.GlobalTimer.toggle();
      });
    }

    if (timerResetBtn) {
      timerResetBtn.addEventListener('click', () => {
        if (window.GlobalTimer) window.GlobalTimer.stopAndSave();
      });
    }

    if (timerSkipPhaseBtn) {
      timerSkipPhaseBtn.addEventListener('click', () => {
        if (window.GlobalTimer) window.GlobalTimer.skipPhase();
      });
    }

    // Preset selector buttons
    timerPresetBtns.forEach(btn => {
      btn.addEventListener('click', () => {
        if (btn.classList.contains('timer-custom-go-btn')) return;
        const mode = btn.dataset.mode;
        const label = btn.textContent.trim();

        if (mode === 'stopwatch') {
          window.GlobalTimer.setPreset({ mode: 'stopwatch', label: 'Stopwatch' });
        } else if (mode === 'countdown') {
          const secs = parseInt(btn.dataset.secs || '300', 10);
          window.GlobalTimer.setPreset({ mode: 'countdown', label, secs });
        } else if (mode === 'dual') {
          const secs1 = parseInt(btn.dataset.secs1 || '900', 10);
          const secs2 = parseInt(btn.dataset.secs2 || '1200', 10);
          window.GlobalTimer.setPreset({ mode: 'dual', label, secs1, secs2 });
        }
        updateArenaTimerUI();
      });
    });

    // Custom Duration
    const timerCustomGoBtn = document.getElementById('timerCustomGoBtn');
    const timerCustomMinInput = document.getElementById('timerCustomMinInput');
    if (timerCustomGoBtn && timerCustomMinInput) {
      function activateCustomTimer() {
        const mins = parseInt(timerCustomMinInput.value, 10);
        if (!mins || mins < 1 || mins > 600) return;
        window.GlobalTimer.setCustomMinutes(mins);
        timerCustomMinInput.value = '';
        updateArenaTimerUI();
      }
      timerCustomGoBtn.addEventListener('click', activateCustomTimer);
      timerCustomMinInput.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') { e.preventDefault(); activateCustomTimer(); }
      });
    }

    // Spacebar control (instant tap to start / pause)
    if (window.keyRegistry) {
      window.keyRegistry.register({
        combo: 'space',
        scope: 'arena-timer',
        priority: 40,
        category: 'Focus Timer & Utilities',
        description: 'Start / Pause Focus Clock (Timer Tab)',
        displayKey: 'Space',
        when: () => {
          const activeTab = document.querySelector('.arena-tab-btn.active');
          return activeTab && activeTab.dataset.target === 'timer-view' && !['INPUT', 'TEXTAREA'].includes(document.activeElement.tagName);
        },
        handler: () => {
          if (window.GlobalTimer) window.GlobalTimer.toggle();
          return true;
        }
      });

      window.keyRegistry.register({
        combo: 'escape',
        scope: 'arena-timer',
        priority: 40,
        category: 'Focus Timer & Utilities',
        description: 'Reset Focus Timer (Timer Tab)',
        displayKey: 'Esc',
        when: () => {
          const activeTab = document.querySelector('.arena-tab-btn.active');
          return activeTab && activeTab.dataset.target === 'timer-view';
        },
        handler: () => {
          if (window.GlobalTimer) window.GlobalTimer.reset();
          return true;
        }
      });
    } else {
      window.addEventListener('keydown', (e) => {
        if (['INPUT', 'TEXTAREA'].includes(document.activeElement.tagName)) return;
        const activeTab = document.querySelector('.arena-tab-btn.active');
        if (!activeTab || activeTab.dataset.target !== 'timer-view') return;

        if (e.code === 'Space') {
          e.preventDefault();
          if (window.GlobalTimer) window.GlobalTimer.toggle();
        } else if (e.code === 'Escape') {
          e.preventDefault();
          if (window.GlobalTimer) window.GlobalTimer.reset();
        }
      });
    }

    // Session Log Backend Synchronization
    async function refreshArenaSessionLog() {
      if (!sessionLogList || !window.GlobalTimer) return;
      const sessions = await window.GlobalTimer.fetchSessions();
      renderArenaSessionLog(sessions);
    }

    function renderArenaSessionLog(sessions) {
      if (!sessionLogList) return;
      const clearBtn = document.getElementById('clearAllTimerSessionsBtn');
      if (!sessions || sessions.length === 0) {
        sessionLogList.innerHTML = '<span class="session-log-empty">No focus sessions logged yet.</span>';
        if (clearBtn) clearBtn.style.display = 'none';
        return;
      }
      if (clearBtn) clearBtn.style.display = 'inline-block';

      sessionLogList.innerHTML = sessions.map((s, i) => {
        const durSecs = Math.round((s.duration_ms || 0) / 1000);
        const durMin = Math.floor(durSecs / 60);
        const durSec = durSecs % 60;
        const durStr = durMin > 0 ? `${durMin}m ${String(durSec).padStart(2, '0')}s` : `${durSec}s`;

        let timeStr = '';
        if (s.timestamp) {
          const d = new Date(s.timestamp);
          timeStr = d.toLocaleDateString([], { month: 'short', day: 'numeric' }) + ' · ' + d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
        }

        const cleanLabel = (s.label || 'Focus Session').replace(/\s*\(Ended\)\s*$/i, '');
        const idxStr = String(sessions.length - i).padStart(2, '0');

        return `
          <div class="session-log-entry" id="sessionRow_${s.id}">
            <div class="session-log-left">
              <span class="session-log-idx">#${idxStr}</span>
              <span class="session-log-label">${cleanLabel}</span>
            </div>
            <div class="session-log-right">
              <span class="session-log-dur">${durStr}</span>
              <span class="session-log-sep">·</span>
              <span class="session-log-time">${timeStr}</span>
              <button type="button" class="session-del-btn" title="Remove entry" onclick="deleteArenaSession('${s.id}')">✕</button>
            </div>
          </div>
        `;
      }).join('');
    }

    window.deleteArenaSession = async function(id) {
      if (!window.GlobalTimer) return;
      const ok = await window.GlobalTimer.deleteSession(id);
      if (ok) {
        refreshArenaSessionLog();
      }
    };

    window.clearAllArenaSessions = async function() {
      if (!window.GlobalTimer) return;
      const ok = await window.GlobalTimer.clearAllSessions();
      if (ok) {
        refreshArenaSessionLog();
      }
    };

    const clearAllTimerSessionsBtn = document.getElementById('clearAllTimerSessionsBtn');
    if (clearAllTimerSessionsBtn) {
      clearAllTimerSessionsBtn.addEventListener('click', () => {
        if (confirm('Clear all logged focus sessions?')) {
          window.clearAllArenaSessions();
        }
      });
    }

    // Global Timer Event Listeners
    document.addEventListener('kiosk-timer-tick', updateArenaTimerUI);
    document.addEventListener('kiosk-timer-state-change', updateArenaTimerUI);
    document.addEventListener('kiosk-timer-session-saved', refreshArenaSessionLog);
    document.addEventListener('kiosk-timer-session-deleted', refreshArenaSessionLog);
    document.addEventListener('kiosk-timer-sessions-loaded', (e) => renderArenaSessionLog(e.detail.data));

    // Initial render
    updateArenaTimerUI();
    refreshArenaSessionLog();

    window.updateArenaTimerUI = updateArenaTimerUI;
  })();