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
    const timerCustomBtn = document.getElementById('timerCustomBtn');
    const timerCustomPopover = document.getElementById('timerCustomPopover');
    const timerCustomMinInput = document.getElementById('timerCustomMinInput');
    const timerCustomGoBtn = document.getElementById('timerCustomGoBtn');
    const timerCustomCancelBtn = document.getElementById('timerCustomCancelBtn');
    const timerCustomChips = document.querySelectorAll('.timer-custom-chip');
    const sessionLogList = document.getElementById('sessionLogList');

    function formatTimerDigits(str) {
      if (!str) return '';
      return str.replace(/:/g, '<span class="timer-colon">:</span>');
    }

    function openCustomPopover() {
      if (!timerCustomPopover) return;
      timerCustomPopover.style.display = 'flex';
      if (timerCustomBtn) timerCustomBtn.setAttribute('aria-expanded', 'true');
      if (timerCustomMinInput) {
        timerCustomMinInput.value = '';
        setTimeout(() => timerCustomMinInput.focus(), 40);
      }
    }

    function closeCustomPopover() {
      if (!timerCustomPopover) return;
      timerCustomPopover.style.display = 'none';
      if (timerCustomBtn) timerCustomBtn.setAttribute('aria-expanded', 'false');
    }

    function applyCustomMinutes(mins) {
      const val = parseInt(mins, 10);
      if (isNaN(val) || val < 1 || val > 600) {
        if (timerCustomMinInput) {
          timerCustomMinInput.style.borderColor = 'var(--red, #ef4444)';
          setTimeout(() => {
            if (timerCustomMinInput) timerCustomMinInput.style.borderColor = '';
          }, 1200);
        }
        return false;
      }
      if (window.GlobalTimer) {
        window.GlobalTimer.setCustomMinutes(val);
      }
      closeCustomPopover();
      updateArenaTimerUI();
      return true;
    }

    function updateArenaTimerUI() {
      if (!window.GlobalTimer) return;
      const gt = window.GlobalTimer.state;
      const calc = window.GlobalTimer.getCalculatedTime();

      // Update Phase Pill & Display
      if (gt.mode === 'stopwatch') {
        if (timerPhasePill) {
          timerPhasePill.textContent = 'STOPWATCH';
          timerPhasePill.removeAttribute('data-phase');
        }
        if (timerDisplay) timerDisplay.innerHTML = formatTimerDigits(calc.formatted);
        if (timerProgressWrap) timerProgressWrap.style.display = 'none';
        if (timerSkipPhaseBtn) timerSkipPhaseBtn.style.display = 'none';
      } else if (gt.mode === 'countdown') {
        const mins = Math.round(gt.totalSecs / 60);
        if (timerPhasePill) {
          timerPhasePill.textContent = `COUNTDOWN (${mins}m)`;
          timerPhasePill.removeAttribute('data-phase');
        }
        if (timerDisplay) timerDisplay.innerHTML = formatTimerDigits(calc.formatted);
        if (timerProgressWrap) {
          timerProgressWrap.style.display = 'block';
          if (timerProgressFill) {
            timerProgressFill.style.width = calc.pct + '%';
            timerProgressFill.style.background = '';
          }
        }
        if (timerSkipPhaseBtn) timerSkipPhaseBtn.style.display = 'none';
      } else if (gt.mode === 'dual') {
        const phase = gt.dualPhase || 1;
        const phase1Mins = Math.round((gt.dualPhase1Secs || 900) / 60);
        const phase2Mins = Math.round((gt.dualPhase2Secs || 1200) / 60);
        if (timerPhasePill) {
          timerPhasePill.textContent = phase === 1 ? `PHASE 1: THINK (${phase1Mins}m)` : `PHASE 2: CODE (${phase2Mins}m)`;
          timerPhasePill.setAttribute('data-phase', String(phase));
        }
        if (timerDisplay) timerDisplay.innerHTML = formatTimerDigits(calc.formatted);
        if (timerProgressWrap) {
          timerProgressWrap.style.display = 'block';
          if (timerProgressFill) {
            timerProgressFill.style.width = calc.pct + '%';
            timerProgressFill.style.background = phase === 1 ? 'var(--amber-bright, #f59e0b)' : 'var(--cyan, #38bdf8)';
          }
        }
        if (timerSkipPhaseBtn) {
          timerSkipPhaseBtn.style.display = (phase === 1) ? 'inline-flex' : 'none';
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
        const bMode = btn.dataset.mode;
        const bSecs = parseInt(btn.dataset.secs || '0', 10);
        const bLabel = btn.textContent.trim();

        let isActive = false;
        if (gt.mode === 'stopwatch' && bMode === 'stopwatch') isActive = true;
        else if (gt.mode === 'countdown' && bMode === 'countdown' && gt.totalSecs === bSecs) isActive = true;
        else if (gt.mode === 'dual' && bMode === 'dual') isActive = true;
        else if (gt.label === bLabel) isActive = true;

        btn.classList.toggle('active', isActive);
      });

      // Update custom button state and label
      if (timerCustomBtn) {
        if (gt.mode === 'countdown' && gt.presetId && String(gt.presetId).startsWith('custom_')) {
          const mins = Math.round(gt.totalSecs / 60);
          timerCustomBtn.textContent = `${mins}m Custom`;
          timerCustomBtn.classList.add('active');
        } else {
          timerCustomBtn.textContent = '+ Custom';
          timerCustomBtn.classList.remove('active');
        }
      }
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
        if (window.GlobalTimer) {
          window.GlobalTimer.skipPhase();
          updateArenaTimerUI();
        }
      });
    }

    // Custom minutes popover controls
    if (timerCustomBtn) {
      timerCustomBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        if (timerCustomPopover && timerCustomPopover.style.display !== 'none') {
          closeCustomPopover();
        } else {
          openCustomPopover();
        }
      });
    }

    if (timerCustomGoBtn) {
      timerCustomGoBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        if (timerCustomMinInput) {
          applyCustomMinutes(timerCustomMinInput.value);
        }
      });
    }

    if (timerCustomCancelBtn) {
      timerCustomCancelBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        closeCustomPopover();
      });
    }

    if (timerCustomMinInput) {
      timerCustomMinInput.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') {
          e.preventDefault();
          e.stopPropagation();
          applyCustomMinutes(timerCustomMinInput.value);
        } else if (e.key === 'Escape') {
          e.preventDefault();
          e.stopPropagation();
          closeCustomPopover();
          if (timerCustomBtn) timerCustomBtn.focus();
        }
      });
    }

    timerCustomChips.forEach(chip => {
      chip.addEventListener('click', (e) => {
        e.stopPropagation();
        const mins = chip.dataset.mins;
        if (mins) applyCustomMinutes(mins);
      });
    });

    document.addEventListener('click', (e) => {
      const customWrap = document.getElementById('timerCustomWrap');
      if (customWrap && !customWrap.contains(e.target)) {
        closeCustomPopover();
      }
    });

    // Preset selector buttons
    timerPresetBtns.forEach(btn => {
      btn.addEventListener('click', () => {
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
          window.GlobalTimer.setPreset({
            mode: 'dual',
            label: label,
            secs1: secs1,
            secs2: secs2,
            id: 'dual_sprint'
          });
        }
        updateArenaTimerUI();
      });
    });

    // Spacebar and keyboard controls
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
          if (timerCustomPopover && timerCustomPopover.style.display !== 'none') {
            closeCustomPopover();
            return true;
          }
          if (window.GlobalTimer) window.GlobalTimer.reset();
          return true;
        }
      });

      window.keyRegistry.register({
        combo: 'c',
        scope: 'arena-timer',
        priority: 40,
        category: 'Focus Timer & Utilities',
        description: 'Set Custom Timer Duration (Timer Tab)',
        displayKey: 'C',
        when: () => {
          const activeTab = document.querySelector('.arena-tab-btn.active');
          return activeTab && activeTab.dataset.target === 'timer-view' && !['INPUT', 'TEXTAREA'].includes(document.activeElement.tagName);
        },
        handler: () => {
          openCustomPopover();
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
          if (timerCustomPopover && timerCustomPopover.style.display !== 'none') {
            closeCustomPopover();
          } else if (window.GlobalTimer) {
            window.GlobalTimer.reset();
          }
        } else if (e.key === 'c' || e.key === 'C') {
          e.preventDefault();
          openCustomPopover();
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
      const count = sessions ? sessions.length : 0;
      const sessionCountEl = document.getElementById('sessionLogCount');
      if (sessionCountEl) sessionCountEl.textContent = count;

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