// --- Mental Math Tool: Exhaustive Mastery Engine (Sampling Without Replacement & Clean-Solve Gate) ---
(() => {
  const ZM_MASTERY_STORAGE = 'omnidash:arena_math_mastery_v2';
  const ZM_LEGACY_STATS = 'garv_arena_math_v2';
  const ZM_SETTINGS_KEY = 'garv_arena_math_tool_v3';

  // Mode Definitions with Exact Zetamac Combinatorics
  const MODES = {
    easy: {
      id: 'easy',
      name: 'Easy Tables (2-9)',
      symbol: '×',
      op: '*',
      min1: 2, max1: 9, min2: 2, max2: 9,
      total: 64,
      desc: '2..9 × 2..9 (64 values)'
    },
    tables12: {
      id: 'tables12',
      name: 'Times Tables (2-12)',
      symbol: '×',
      op: '*',
      min1: 2, max1: 12, min2: 2, max2: 12,
      total: 121,
      desc: '2..12 × 2..12 (121 values)'
    },
    zetamac_mul: {
      id: 'zetamac_mul',
      name: 'Zetamac Multiplication',
      symbol: '×',
      op: '*',
      min1: 2, max1: 12, min2: 2, max2: 100,
      total: 1089,
      desc: '2..12 × 2..100 (1,089 values)'
    },
    zetamac_div: {
      id: 'zetamac_div',
      name: 'Zetamac Division',
      symbol: '÷',
      op: '/',
      min1: 2, max1: 12, min2: 2, max2: 100,
      total: 1089,
      desc: '2..12 ÷ 2..100 (1,089 values)'
    },
    zetamac_add: {
      id: 'zetamac_add',
      name: 'Zetamac Addition',
      symbol: '+',
      op: '+',
      min1: 2, max1: 100, min2: 2, max2: 100,
      total: 9801,
      desc: '2..100 + 2..100 (9,801 values)'
    },
    zetamac_sub: {
      id: 'zetamac_sub',
      name: 'Zetamac Subtraction',
      symbol: '−',
      op: '-',
      min1: 2, max1: 100, min2: 2, max2: 100,
      total: 9801,
      desc: '4..200 − 2..100 (9,801 values)'
    }
  };

  // State Management
  let zmMastery = {
    version: 2,
    activeMode: 'easy',
    countTarget: '50',
    modes: {
      easy: { lap: 1, mastered: {}, struggled: {}, lapHistory: [] },
      tables12: { lap: 1, mastered: {}, struggled: {}, lapHistory: [] },
      zetamac_mul: { lap: 1, mastered: {}, struggled: {}, lapHistory: [] },
      zetamac_div: { lap: 1, mastered: {}, struggled: {}, lapHistory: [] },
      zetamac_add: { lap: 1, mastered: {}, struggled: {}, lapHistory: [] },
      zetamac_sub: { lap: 1, mastered: {}, struggled: {}, lapHistory: [] }
    }
  };

  let zmStats = {
    rating: null,
    peakRating: null,
    pb: 0,
    totalDrills: 0,
    totalSolved: 0,
    totalSeconds: 0,
    bestRate: 0,
    history: []
  };

  let currentSession = {
    active: false,
    paused: false,
    deck: [],
    index: 0,
    total: 0,
    solvedCount: 0,
    cleanMasteredCount: 0,
    wrongCount: 0,
    skippedCount: 0,
    elapsedSeconds: 0,
    timerInterval: null,
    unsubscribeTicker: null,
    currentAnswer: null,
    currentProblem: null,
    currentProblemStartTime: 0,
    currentProblemErrors: 0,
    problemTimes: [],
    problemErrors: [],
    attempts: {},
    reviewList: [],
    struggledInSession: new Set()
  };

  // --- Combinatorial Problem Universe Generator ---
  function generateModeUniverse(modeKey) {
    const m = MODES[modeKey] || MODES.easy;
    const pool = [];

    if (m.op === '*') {
      for (let f1 = m.min1; f1 <= m.max1; f1++) {
        for (let f2 = m.min2; f2 <= m.max2; f2++) {
          pool.push({
            id: `mul_${f1}_${f2}`,
            op: '*',
            opSymbol: '×',
            a: f1,
            b: f2,
            ans: f1 * f2,
            prompt: Math.random() < 0.5 ? `${f1} × ${f2}` : `${f2} × ${f1}`
          });
        }
      }
    } else if (m.op === '/') {
      for (let d1 = m.min1; d1 <= m.max1; d1++) {
        for (let d2 = m.min2; d2 <= m.max2; d2++) {
          const prod = d1 * d2;
          pool.push({
            id: `div_${prod}_${d1}`,
            op: '/',
            opSymbol: '÷',
            a: prod,
            b: d1,
            ans: d2,
            prompt: `${prod} ÷ ${d1}`
          });
        }
      }
    } else if (m.op === '+') {
      for (let a = m.min1; a <= m.max1; a++) {
        for (let b = m.min2; b <= m.max2; b++) {
          pool.push({
            id: `add_${a}_${b}`,
            op: '+',
            opSymbol: '+',
            a: a,
            b: b,
            ans: a + b,
            prompt: `${a} + ${b}`
          });
        }
      }
    } else if (m.op === '-') {
      for (let s1 = m.min1; s1 <= m.max1; s1++) {
        for (let s2 = m.min2; s2 <= m.max2; s2++) {
          const sum = s1 + s2;
          pool.push({
            id: `sub_${sum}_${s1}`,
            op: '-',
            opSymbol: '−',
            a: sum,
            b: s1,
            ans: s2,
            prompt: `${sum} − ${s1}`
          });
        }
      }
    }
    return pool;
  }

  // Fisher-Yates array shuffle
  function shuffleArray(arr) {
    for (let i = arr.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      const temp = arr[i];
      arr[i] = arr[j];
      arr[j] = temp;
    }
    return arr;
  }

  // --- Storage & Sync (Dual-tier: localStorage + Server API) ---
  function getModeState(modeKey) {
    if (!zmMastery.modes[modeKey]) {
      zmMastery.modes[modeKey] = { lap: 1, mastered: {}, struggled: {}, lapHistory: [] };
    }
    return zmMastery.modes[modeKey];
  }

  function loadStorage() {
    try {
      const savedMastery = window.storage ? window.storage.get(ZM_MASTERY_STORAGE) : JSON.parse(localStorage.getItem(ZM_MASTERY_STORAGE) || 'null');
      if (savedMastery && typeof savedMastery === 'object') {
        if (savedMastery.activeMode && MODES[savedMastery.activeMode]) {
          zmMastery.activeMode = savedMastery.activeMode;
        }
        if (savedMastery.countTarget) {
          zmMastery.countTarget = String(savedMastery.countTarget);
        }
        if (savedMastery.modes) {
          Object.keys(MODES).forEach(mKey => {
            if (savedMastery.modes[mKey]) {
              zmMastery.modes[mKey] = Object.assign(
                { lap: 1, mastered: {}, struggled: {}, lapHistory: [] },
                savedMastery.modes[mKey]
              );
            }
          });
        }
      }
    } catch (e) {}

    // Load legacy telemetry rating/stats
    try {
      const savedStats = window.storage ? window.storage.get(ZM_LEGACY_STATS) : JSON.parse(localStorage.getItem(ZM_LEGACY_STATS) || 'null');
      if (savedStats && typeof savedStats === 'object') {
        Object.assign(zmStats, savedStats);
      }
    } catch (e) {}

    // Sync in background from server API if online
    if (typeof fetch === 'function') {
      fetch('/api/v1/math/mastery')
        .then(r => r.ok ? r.json() : null)
        .then(data => {
          if (data && data.status === 'ok' && data.mastery && data.mastery.modes) {
            let changed = false;
            Object.keys(MODES).forEach(mKey => {
              const serverMode = data.mastery.modes[mKey];
              if (serverMode) {
                const localMode = getModeState(mKey);
                // Merge mastered
                if (serverMode.mastered) {
                  Object.keys(serverMode.mastered).forEach(id => {
                    if (!localMode.mastered[id]) {
                      localMode.mastered[id] = serverMode.mastered[id];
                      changed = true;
                    }
                  });
                }
                if (serverMode.lap && serverMode.lap > localMode.lap) {
                  localMode.lap = serverMode.lap;
                  changed = true;
                }
              }
            });
            if (changed) {
              saveStorageLocalOnly();
              updateModeDashboard();
            }
          }
        })
        .catch(() => {});
    }

    syncControlsFromState();
    updateModeDashboard();
    renderZetamacProfileStats();
    renderZetamacSparkline();
  }

  function saveStorageLocalOnly() {
    try {
      if (window.storage) window.storage.set(ZM_MASTERY_STORAGE, zmMastery);
      else localStorage.setItem(ZM_MASTERY_STORAGE, JSON.stringify(zmMastery));
    } catch (e) {}
    try {
      if (window.storage) window.storage.set(ZM_LEGACY_STATS, zmStats);
      else localStorage.setItem(ZM_LEGACY_STATS, JSON.stringify(zmStats));
    } catch (e) {}
  }

  function saveStorage() {
    saveStorageLocalOnly();

    // Async sync to server
    if (typeof fetch === 'function') {
      fetch('/api/v1/math/mastery', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          activeMode: zmMastery.activeMode,
          modes: zmMastery.modes
        })
      }).catch(() => {});
    }
  }

  function syncControlsFromState() {
    // Mode pills
    document.querySelectorAll('.zm-mode-pill').forEach(pill => {
      pill.classList.toggle('active', pill.dataset.mode === zmMastery.activeMode);
    });

    // Duration buttons
    document.querySelectorAll('.zm-duration-btn').forEach(btn => {
      btn.classList.toggle('active', btn.dataset.count === String(zmMastery.countTarget));
    });
  }

  // --- Mode Dashboard & Heatmap Updating ---
  function updateModeDashboard() {
    const curModeKey = zmMastery.activeMode || 'easy';
    const modeConfig = MODES[curModeKey] || MODES.easy;
    const modeState = getModeState(curModeKey);

    const universe = generateModeUniverse(curModeKey);
    const totalCount = universe.length;
    const masteredCount = Object.keys(modeState.mastered || {}).length;
    const remainingCount = Math.max(0, totalCount - masteredCount);
    const pct = totalCount > 0 ? Math.min(100, Math.round((masteredCount / totalCount) * 100)) : 0;

    // Header info
    const titleEl = document.getElementById('zmModeTitle');
    const lapEl = document.getElementById('zmLapBadge');
    const ratioEl = document.getElementById('zmMasteredRatio');
    const pctEl = document.getElementById('zmMasteredPct');
    const fillEl = document.getElementById('zmModeProgressFill');
    const remEl = document.getElementById('zmRemainingNum');
    const avgPaceEl = document.getElementById('zmAvgSolvePace');
    const bestPaceEl = document.getElementById('zmBestSolvePace');
    const poolBadge = document.getElementById('zmPoolBadge');
    const startBtn = document.getElementById('zmStartBtn');
    const resetBtn = document.getElementById('zmResetModeBtn');

    if (titleEl) titleEl.textContent = modeConfig.name;
    if (lapEl) lapEl.textContent = `Lap ${modeState.lap || 1}`;
    if (ratioEl) ratioEl.textContent = `${masteredCount.toLocaleString()} / ${totalCount.toLocaleString()}`;
    if (pctEl) pctEl.textContent = `${pct}%`;
    if (fillEl) fillEl.style.width = `${pct}%`;
    if (remEl) remEl.textContent = remainingCount.toLocaleString();

    // Average pace of mastered problems
    const masteredTimes = Object.values(modeState.mastered || {})
      .map(v => typeof v === 'object' && v.time ? v.time : null)
      .filter(t => t !== null);

    if (masteredTimes.length > 0) {
      const avg = (masteredTimes.reduce((a, b) => a + b, 0) / masteredTimes.length).toFixed(1);
      const best = Math.min(...masteredTimes).toFixed(1);
      if (avgPaceEl) avgPaceEl.textContent = `${avg}s avg`;
      if (bestPaceEl) bestPaceEl.textContent = `${best}s pb`;
    } else {
      if (avgPaceEl) avgPaceEl.textContent = '--';
      if (bestPaceEl) bestPaceEl.textContent = '--';
    }

    if (poolBadge) {
      poolBadge.textContent = `${remainingCount.toLocaleString()} Remaining`;
    }

    // Start button text
    if (startBtn) {
      if (remainingCount === 0) {
        startBtn.textContent = `Mode 100% Mastered! Reset Mode to Begin Lap ${(modeState.lap || 1) + 1}`;
        startBtn.disabled = true;
        startBtn.style.opacity = '0.7';
      } else {
        startBtn.disabled = false;
        startBtn.style.opacity = '1';
        if (zmMastery.countTarget === 'all') {
          startBtn.textContent = `Start Practice Session (${remainingCount.toLocaleString()} remaining)`;
        } else {
          const take = Math.min(remainingCount, parseInt(zmMastery.countTarget, 10));
          startBtn.textContent = `Start Practice Session (${take} problems)`;
        }
      }
    }

    // Reset button lockout state
    if (resetBtn) {
      if (remainingCount === 0) {
        resetBtn.disabled = false;
        resetBtn.className = 'zm-reset-mode-btn is-unlocked';
        resetBtn.textContent = `↺ Reset & Begin Lap ${(modeState.lap || 1) + 1}`;
        resetBtn.title = 'Mode 100% completed! Click to archive lap and restart curriculum.';
      } else {
        resetBtn.disabled = true;
        resetBtn.className = 'zm-reset-mode-btn is-locked';
        resetBtn.textContent = `🔒 Reset Mode (100% required)`;
        resetBtn.title = `Mode in progress (${masteredCount}/${totalCount} mastered). Mode reset unlocks only upon 100% completion.`;
      }
    }

    renderMasteryHeatmap(curModeKey);
  }

  // --- Interactive Progression Heatmap (Canvas Renderer) ---
  function renderMasteryHeatmap(modeKey) {
    const canvas = document.getElementById('zmHeatmapCanvas');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const m = MODES[modeKey] || MODES.easy;
    const modeState = getModeState(modeKey);
    const mastered = modeState.mastered || {};
    const struggled = modeState.struggled || {};

    const rows = (m.max1 - m.min1 + 1);
    const cols = (m.max2 - m.min2 + 1);

    // Compute cell sizing
    let cellW = 8;
    let cellH = 10;
    let padX = 2;
    let padY = 2;
    let labelOffset = 24;

    if (cols <= 10) {
      cellW = 24;
      cellH = 24;
      padX = 3;
      padY = 3;
    } else if (cols <= 15) {
      cellW = 18;
      cellH = 18;
      padX = 2;
      padY = 2;
    } else if (cols > 50) {
      cellW = 5;
      cellH = 10;
      padX = 1;
      padY = 1;
    }

    const totalW = labelOffset + cols * (cellW + padX);
    const totalH = labelOffset + rows * (cellH + padY);

    const dpr = window.devicePixelRatio || 1;
    canvas.width = totalW * dpr;
    canvas.height = totalH * dpr;
    canvas.style.width = `${totalW}px`;
    canvas.style.height = `${totalH}px`;
    ctx.scale(dpr, dpr);

    // Background
    ctx.fillStyle = '#0d1117';
    ctx.fillRect(0, 0, totalW, totalH);

    // Labels header
    ctx.fillStyle = '#8b949e';
    ctx.font = '10px monospace';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';

    // Draw Column Headers (sample every 5 or 10 if large)
    for (let c = 0; c < cols; c++) {
      const colVal = m.min2 + c;
      const x = labelOffset + c * (cellW + padX) + cellW / 2;
      if (cols <= 15 || colVal % 10 === 0 || c === 0 || c === cols - 1) {
        ctx.fillText(String(colVal), x, 10);
      }
    }

    // Draw Row Headers & Grid Cells
    for (let r = 0; r < rows; r++) {
      const rowVal = m.min1 + r;
      const y = labelOffset + r * (cellH + padY) + cellH / 2;
      ctx.fillStyle = '#8b949e';
      ctx.textAlign = 'right';
      ctx.fillText(String(rowVal), labelOffset - 6, y);

      for (let c = 0; c < cols; c++) {
        const colVal = m.min2 + c;
        const cellX = labelOffset + c * (cellW + padX);
        const cellY = labelOffset + r * (cellH + padY);

        let probId = '';
        if (m.op === '*') probId = `mul_${rowVal}_${colVal}`;
        else if (m.op === '/') probId = `div_${rowVal * colVal}_${rowVal}`;
        else if (m.op === '+') probId = `add_${rowVal}_${colVal}`;
        else if (m.op === '-') probId = `sub_${rowVal + colVal}_${rowVal}`;

        // Cell Color determination
        if (mastered[probId]) {
          const t = mastered[probId].time || 2.0;
          if (t <= 1.5) {
            ctx.fillStyle = '#3fb950'; // Ultra fast elite pace
          } else {
            ctx.fillStyle = '#238636'; // Clean mastered
          }
        } else if (struggled[probId]) {
          ctx.fillStyle = '#d29922'; // Struggled in pool
        } else {
          ctx.fillStyle = '#161b22'; // Unsolved
        }

        ctx.fillRect(cellX, cellY, cellW, cellH);
      }
    }

    // Interactive hover/touch inspector
    canvas.onmousemove = (e) => inspectHeatmapCell(e, m, rows, cols, cellW, cellH, padX, padY, labelOffset);
    canvas.ontouchstart = (e) => inspectHeatmapCell(e, m, rows, cols, cellW, cellH, padX, padY, labelOffset);
  }

  function inspectHeatmapCell(e, m, rows, cols, cellW, cellH, padX, padY, labelOffset) {
    const canvas = document.getElementById('zmHeatmapCanvas');
    const statusEl = document.getElementById('zmHeatmapStatus');
    if (!canvas || !statusEl) return;

    const rect = canvas.getBoundingClientRect();
    const clientX = e.touches ? e.touches[0].clientX : e.clientX;
    const clientY = e.touches ? e.touches[0].clientY : e.clientY;
    const x = clientX - rect.left;
    const y = clientY - rect.top;

    const colIdx = Math.floor((x - labelOffset) / (cellW + padX));
    const rowIdx = Math.floor((y - labelOffset) / (cellH + padY));

    if (rowIdx >= 0 && rowIdx < rows && colIdx >= 0 && colIdx < cols) {
      const rowVal = m.min1 + rowIdx;
      const colVal = m.min2 + colIdx;
      let probId = '';
      let equation = '';
      if (m.op === '*') {
        probId = `mul_${rowVal}_${colVal}`;
        equation = `${rowVal} × ${colVal} = ${rowVal * colVal}`;
      } else if (m.op === '/') {
        probId = `div_${rowVal * colVal}_${rowVal}`;
        equation = `${rowVal * colVal} ÷ ${rowVal} = ${colVal}`;
      } else if (m.op === '+') {
        probId = `add_${rowVal}_${colVal}`;
        equation = `${rowVal} + ${colVal} = ${rowVal + colVal}`;
      } else if (m.op === '-') {
        probId = `sub_${rowVal + colVal}_${rowVal}`;
        equation = `${rowVal + colVal} − ${rowVal} = ${colVal}`;
      }

      const modeState = getModeState(m.id);
      if (modeState.mastered[probId]) {
        const data = modeState.mastered[probId];
        statusEl.innerHTML = `<span class="text-emerald"><strong>${equation}</strong> &bull; Mastered (${data.time}s pace)</span>`;
      } else if (modeState.struggled[probId]) {
        statusEl.innerHTML = `<span class="text-amber"><strong>${equation}</strong> &bull; Struggled (${modeState.struggled[probId].errors || 1} errors, kept in remaining pool)</span>`;
      } else {
        statusEl.innerHTML = `<span class="text-dim"><strong>${equation}</strong> &bull; Unsolved (Remaining in pool)</span>`;
      }
    }
  }

  // --- Reset Mode Lap Logic (Strict 100% Lockout) ---
  function resetCurrentModeLap() {
    const curModeKey = zmMastery.activeMode || 'easy';
    const modeConfig = MODES[curModeKey] || MODES.easy;
    const modeState = getModeState(curModeKey);

    const universe = generateModeUniverse(curModeKey);
    const totalCount = universe.length;
    const masteredCount = Object.keys(modeState.mastered || {}).length;

    if (masteredCount < totalCount) {
      alert(`Mode locked: ${masteredCount}/${totalCount} mastered. You can only reset a mode once it is 100% complete!`);
      return;
    }

    if (!confirm(`Congratulations on completing Lap ${modeState.lap || 1} of ${modeConfig.name}!\n\nReset problem pool and begin Lap ${(modeState.lap || 1) + 1}?`)) {
      return;
    }

    // Call server reset
    if (typeof fetch === 'function') {
      fetch('/api/v1/math/reset', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ mode: curModeKey })
      })
      .then(r => r.json())
      .then(res => {
        if (res && res.status === 'ok') {
          zmMastery.modes[curModeKey] = res.mastery.modes[curModeKey];
          saveStorageLocalOnly();
          updateModeDashboard();
        }
      })
      .catch(() => {});
    }

    // Optimistic local lap increment
    const currentLap = modeState.lap || 1;
    const history = modeState.lapHistory || [];
    history.push({
      lap: currentLap,
      completedAt: Date.now(),
      totalSolved: masteredCount
    });

    modeState.lap = currentLap + 1;
    modeState.mastered = {};
    modeState.struggled = {};
    modeState.lapHistory = history;

    saveStorage();
    updateModeDashboard();
    alert(`🏆 Lap ${currentLap} archived! Lap ${currentLap + 1} has begun.`);
  }

  // --- Session Lifecycle (Non-Replacement Sampling) ---
  function startSession(customDeck) {
    if (typeof getAudioContext === 'function') getAudioContext();

    const curModeKey = zmMastery.activeMode || 'easy';
    const modeState = getModeState(curModeKey);

    let deck = [];
    if (Array.isArray(customDeck) && customDeck.length > 0) {
      deck = shuffleArray([...customDeck]);
    } else {
      const universe = generateModeUniverse(curModeKey);
      // Filter out already mastered problems (Sampling without replacement)
      const remaining = universe.filter(p => !modeState.mastered[p.id]);

      if (remaining.length === 0) {
        alert(`You have mastered all problems in ${MODES[curModeKey].name}!\nClick "Reset Mode" to start Lap ${(modeState.lap || 1) + 1}.`);
        return;
      }

      shuffleArray(remaining);

      if (zmMastery.countTarget === 'all' || isNaN(parseInt(zmMastery.countTarget, 10))) {
        deck = remaining;
      } else {
        const take = Math.min(remaining.length, parseInt(zmMastery.countTarget, 10));
        deck = remaining.slice(0, take);
      }
    }

    if (deck.length === 0) {
      alert('No problems remaining to practice.');
      return;
    }

    currentSession = {
      active: true,
      paused: false,
      deck: deck,
      index: 0,
      total: deck.length,
      solvedCount: 0,
      cleanMasteredCount: 0,
      wrongCount: 0,
      skippedCount: 0,
      elapsedSeconds: 0,
      timerInterval: null,
      unsubscribeTicker: null,
      currentAnswer: null,
      currentProblem: null,
      currentProblemStartTime: Date.now(),
      currentProblemErrors: 0,
      problemTimes: [],
      problemErrors: [],
      attempts: {},
      reviewList: [],
      struggledInSession: new Set()
    };

    // Screen transitions
    const zmStartScreen = document.getElementById('zmStartScreen');
    const zmResultScreen = document.getElementById('zmResultScreen');
    const zmConfigHeader = document.getElementById('zmConfigHeader');
    const zmGameScreen = document.getElementById('zmGameScreen');
    const zmPausedOverlay = document.getElementById('zmPausedOverlay');
    const zmAnalyticsCard = document.getElementById('zmAnalyticsCard');

    if (zmAnalyticsCard) zmAnalyticsCard.style.display = 'none';
    if (zmStartScreen) zmStartScreen.style.display = 'none';
    if (zmResultScreen) zmResultScreen.style.display = 'none';
    if (zmConfigHeader) zmConfigHeader.style.display = 'none';
    if (zmPausedOverlay) zmPausedOverlay.style.display = 'none';
    if (zmGameScreen) zmGameScreen.style.display = 'flex';

    presentProblem();

    if (currentSession.unsubscribeTicker) {
      currentSession.unsubscribeTicker();
      currentSession.unsubscribeTicker = null;
    }
    if (currentSession.timerInterval) {
      clearInterval(currentSession.timerInterval);
      currentSession.timerInterval = null;
    }

    if (window.ticker) {
      currentSession.unsubscribeTicker = window.ticker.subscribe(() => {
        if (!currentSession.paused && currentSession.active) {
          const zetamacView = document.getElementById('zetamac-view');
          if (!zetamacView || !zetamacView.classList.contains('active')) {
            togglePause();
            return;
          }
          currentSession.elapsedSeconds++;
          updateElapsedHUD();
        }
      }, 1000);
    } else {
      currentSession.timerInterval = setInterval(() => {
        if (!currentSession.paused && currentSession.active) {
          currentSession.elapsedSeconds++;
          updateElapsedHUD();
        }
      }, 1000);
    }
  }

  function updateElapsedHUD() {
    const elapsedDigits = document.getElementById('zmElapsedDigits');
    const paceDigits = document.getElementById('zmPaceDigits');
    const zmTimerDigits = document.getElementById('zmTimerDigits');
    const hudAcc = document.getElementById('zmHudAcc');
    const hudStamina = document.getElementById('zmHudStamina');

    const m = Math.floor(currentSession.elapsedSeconds / 60);
    const s = currentSession.elapsedSeconds % 60;
    const timeStr = `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;

    if (elapsedDigits) elapsedDigits.textContent = timeStr;
    if (zmTimerDigits) zmTimerDigits.textContent = currentSession.elapsedSeconds;

    if (paceDigits) {
      if (currentSession.solvedCount > 0) {
        const pace = (currentSession.elapsedSeconds / currentSession.solvedCount).toFixed(1);
        paceDigits.textContent = `${pace}s`;
      } else {
        paceDigits.textContent = '--';
      }
    }

    if (hudAcc) {
      const totalActions = currentSession.solvedCount + currentSession.wrongCount + currentSession.skippedCount;
      const acc = totalActions > 0 ? Math.round((currentSession.solvedCount / totalActions) * 100) : 100;
      hudAcc.textContent = `${acc}%`;
    }

    if (hudStamina) {
      const n = currentSession.problemTimes.length;
      if (n < 6) {
        hudStamina.textContent = '100%';
      } else {
        const half = Math.floor(n / 2);
        const t1 = currentSession.problemTimes.slice(0, half).reduce((a, b) => a + b, 0) / half;
        const t2 = currentSession.problemTimes.slice(half).reduce((a, b) => a + b, 0) / (n - half);
        const paceRatio = Math.min(1.2, Math.max(0.4, t1 / Math.max(0.1, t2)));
        hudStamina.textContent = `${Math.min(100, Math.round(paceRatio * 100))}%`;
      }
    }
  }

  function presentProblem() {
    if (currentSession.index >= currentSession.deck.length) {
      finishSession();
      return;
    }

    const prob = currentSession.deck[currentSession.index];
    currentSession.currentProblem = prob;
    currentSession.currentAnswer = prob.ans;
    currentSession.currentProblemStartTime = Date.now();
    currentSession.currentProblemErrors = 0;

    const probText = document.getElementById('zmProblemText');
    const ansInput = document.getElementById('zmAnswerInput');
    const currentNum = document.getElementById('zmCurrentNum');
    const totalNum = document.getElementById('zmTotalNum');
    const progressBar = document.getElementById('zmProgressBar');
    const scoreDigits = document.getElementById('zmScoreDigits');

    if (probText) probText.textContent = prob.prompt;
    if (currentNum) currentNum.textContent = currentSession.index + 1;
    if (totalNum) totalNum.textContent = currentSession.total;
    if (scoreDigits) scoreDigits.textContent = currentSession.solvedCount;

    if (progressBar) {
      const pct = Math.round((currentSession.index / currentSession.total) * 100);
      progressBar.style.width = `${pct}%`;
    }

    if (ansInput) {
      ansInput.value = '';
      ansInput.classList.remove('zm-shake');
      ansInput.focus();
    }
  }

  // --- High-Performance 0ms Auto-Advance Input Checker ---
  function checkInputAutoAdvance() {
    if (!currentSession.active || currentSession.paused) return false;
    const ansInput = document.getElementById('zmAnswerInput');
    if (!ansInput) return false;

    const raw = ansInput.value.trim();
    if (!raw) return false;
    const val = parseInt(raw, 10);
    if (isNaN(val)) return false;

    if (val === currentSession.currentAnswer) {
      handleCorrectAnswer();
      return true;
    }
    return false;
  }

  function handleCorrectAnswer() {
    const elapsedSec = Math.max(0.05, (Date.now() - currentSession.currentProblemStartTime) / 1000);
    const prob = currentSession.currentProblem;
    const isFirstAttempt = (currentSession.currentProblemErrors === 0);
    // User Rule: Only mark as mastered if solved on first attempt within <= 5s
    const isCleanSolve = isFirstAttempt && (elapsedSec <= 5.0) && !prob.isRetry;

    currentSession.problemTimes.push(elapsedSec);
    currentSession.problemErrors.push(currentSession.currentProblemErrors);

    const curModeKey = zmMastery.activeMode || 'easy';
    const modeState = getModeState(curModeKey);

    if (isCleanSolve) {
      // Mark as mastered in persistent state!
      modeState.mastered[prob.id] = {
        time: parseFloat(elapsedSec.toFixed(2)),
        date: Date.now()
      };
      delete modeState.struggled[prob.id];
      currentSession.cleanMasteredCount++;
    } else {
      // Failed or took >5s: record as struggled and keep in pool
      modeState.struggled[prob.id] = {
        errors: currentSession.currentProblemErrors,
        lastTime: parseFloat(elapsedSec.toFixed(2))
      };

      // User Rule: Re-queue a few problems later for immediate reinforcement!
      if (!prob.hasReinforced) {
        const reinjectCopy = {
          ...prob,
          hasReinforced: true,
          isRetry: true,
          errors: 0
        };
        const insertIdx = Math.min(currentSession.deck.length, currentSession.index + 4);
        currentSession.deck.splice(insertIdx, 0, reinjectCopy);
        currentSession.total = currentSession.deck.length;
      }
    }

    if (typeof playBeep === 'function') {
      playBeep(960, 0.02, 'sine', 0.06);
    }
    if (navigator.vibrate) {
      try { navigator.vibrate(8); } catch (e) {}
    }

    currentSession.solvedCount++;
    currentSession.index++;
    presentProblem();
    updateElapsedHUD();
  }

  function handleWrongAttempt() {
    const ansInput = document.getElementById('zmAnswerInput');
    if (!ansInput) return;

    currentSession.currentProblemErrors++;
    currentSession.wrongCount++;

    const prob = currentSession.currentProblem;
    if (prob) {
      currentSession.attempts[prob.id] = (currentSession.attempts[prob.id] || 0) + 1;
      if (!currentSession.reviewList.find(item => item.id === prob.id)) {
        currentSession.reviewList.push({
          id: prob.id,
          prompt: prob.prompt,
          ans: prob.ans,
          attempts: currentSession.attempts[prob.id]
        });
      }
    }

    ansInput.classList.remove('zm-shake');
    void ansInput.offsetWidth;
    ansInput.classList.add('zm-shake');
    ansInput.value = '';

    updateElapsedHUD();
  }

  function skipCurrentProblem() {
    if (!currentSession.active || currentSession.paused) return;
    const prob = currentSession.currentProblem;
    if (!prob) return;

    currentSession.skippedCount++;
    const elapsedSec = Math.max(0.1, (Date.now() - currentSession.currentProblemStartTime) / 1000);
    currentSession.problemTimes.push(elapsedSec);
    currentSession.problemErrors.push(1);

    const curModeKey = zmMastery.activeMode || 'easy';
    const modeState = getModeState(curModeKey);
    modeState.struggled[prob.id] = { errors: 1, lastTime: parseFloat(elapsedSec.toFixed(2)) };

    // Re-queue 4 problems later for immediate reinforcement
    if (!prob.hasReinforced) {
      const reinjectCopy = { ...prob, hasReinforced: true, isRetry: true, errors: 0 };
      const insertIdx = Math.min(currentSession.deck.length, currentSession.index + 4);
      currentSession.deck.splice(insertIdx, 0, reinjectCopy);
      currentSession.total = currentSession.deck.length;
    }

    currentSession.reviewList.push({
      id: prob.id,
      prompt: prob.prompt,
      ans: prob.ans,
      attempts: 'Skipped'
    });

    const probText = document.getElementById('zmProblemText');
    if (probText) {
      probText.textContent = `${prob.prompt} = ${prob.ans}`;
    }

    setTimeout(() => {
      currentSession.index++;
      presentProblem();
      updateElapsedHUD();
    }, 400);
  }

  function togglePause() {
    if (!currentSession.active) return;
    currentSession.paused = !currentSession.paused;

    const overlay = document.getElementById('zmPausedOverlay');
    if (overlay) {
      overlay.style.display = currentSession.paused ? 'flex' : 'none';
    }

    if (!currentSession.paused) {
      currentSession.currentProblemStartTime = Date.now();
      const ansInput = document.getElementById('zmAnswerInput');
      if (ansInput) ansInput.focus();
    }
  }

  function finishSession() {
    if (!currentSession.active) return;
    currentSession.active = false;

    if (currentSession.unsubscribeTicker) {
      currentSession.unsubscribeTicker();
      currentSession.unsubscribeTicker = null;
    }
    if (currentSession.timerInterval) {
      clearInterval(currentSession.timerInterval);
      currentSession.timerInterval = null;
    }

    if (typeof playAlertChime === 'function') {
      playAlertChime();
    }

    const elapsed = Math.max(1, currentSession.elapsedSeconds);
    const solved = currentSession.solvedCount;
    const cleanMastered = currentSession.cleanMasteredCount;
    const struggledCount = Math.max(0, solved - cleanMastered);

    const curModeKey = zmMastery.activeMode || 'easy';
    const modeConfig = MODES[curModeKey] || MODES.easy;
    const modeState = getModeState(curModeKey);

    const universe = generateModeUniverse(curModeKey);
    const totalCount = universe.length;
    const totalMastered = Object.keys(modeState.mastered || {}).length;
    const isModeComplete = (totalMastered >= totalCount);

    // Save mastery persistently
    saveStorage();
    updateModeDashboard();

    // Telemetry & Profile
    zmStats.totalDrills++;
    zmStats.totalSolved += solved;
    zmStats.totalSeconds += elapsed;
    const netPpm = parseFloat(((solved / elapsed) * 60).toFixed(1));
    if (netPpm > (zmStats.bestRate || 0)) zmStats.bestRate = netPpm;

    const m = Math.floor(elapsed / 60);
    const s = elapsed % 60;
    const timeFormatted = `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;

    // Result Screen Elements
    const zmGameScreen = document.getElementById('zmGameScreen');
    const zmResultScreen = document.getElementById('zmResultScreen');
    const zmConfigHeader = document.getElementById('zmConfigHeader');
    const zmAnalyticsCard = document.getElementById('zmAnalyticsCard');

    if (zmAnalyticsCard) zmAnalyticsCard.style.display = '';
    if (zmGameScreen) zmGameScreen.style.display = 'none';
    if (zmConfigHeader) zmConfigHeader.style.display = 'flex';
    if (zmResultScreen) zmResultScreen.style.display = 'flex';

    const finalScore = document.getElementById('zmFinalScore');
    const netScoreEl = document.getElementById('zmNetScore');
    const cleanMasteredResult = document.getElementById('zmCleanMasteredResult');
    const struggledResult = document.getElementById('zmStruggledResult');
    const sumCompleted = document.getElementById('zmSumCompleted');
    const sumTime = document.getElementById('zmSumTime');
    const speedPpmEl = document.getElementById('zmSpeedPpm');
    const sumAccuracy = document.getElementById('zmSumAccuracy');
    const modeCompleteBanner = document.getElementById('zmModeCompleteBanner');

    if (finalScore) finalScore.textContent = solved;
    if (netScoreEl) netScoreEl.textContent = cleanMastered;
    if (cleanMasteredResult) cleanMasteredResult.textContent = cleanMastered;
    if (struggledResult) struggledResult.textContent = struggledCount;
    if (sumCompleted) sumCompleted.textContent = `${totalMastered} / ${totalCount}`;
    if (sumTime) sumTime.textContent = timeFormatted;
    if (speedPpmEl) speedPpmEl.textContent = `${netPpm}/min (${(elapsed / Math.max(1, solved)).toFixed(1)}s)`;

    const totalActions = currentSession.solvedCount + currentSession.wrongCount + currentSession.skippedCount;
    const acc = totalActions > 0 ? Math.round((currentSession.solvedCount / totalActions) * 100) : 100;
    if (sumAccuracy) sumAccuracy.textContent = `${acc}%`;

    if (modeCompleteBanner) {
      modeCompleteBanner.style.display = isModeComplete ? 'block' : 'none';
    }

    renderReviewSection();
    renderZetamacProfileStats();
  }

  function renderReviewSection() {
    const container = document.getElementById('zmReviewContainer');
    const drillBtn = document.getElementById('zmDrillMistakesBtn');
    if (!container) return;

    if (currentSession.reviewList.length === 0) {
      container.innerHTML = `<span class="text-dim">Flawless drill session! No missed or skipped values.</span>`;
      if (drillBtn) drillBtn.style.display = 'none';
      return;
    }

    if (drillBtn) drillBtn.style.display = 'inline-block';

    let tableHtml = `
      <table class="zm-review-table">
        <thead>
          <tr>
            <th>Problem</th>
            <th>Correct Answer</th>
            <th>Note</th>
          </tr>
        </thead>
        <tbody>
    `;

    currentSession.reviewList.forEach(item => {
      tableHtml += `
        <tr>
          <td><strong>${item.prompt}</strong></td>
          <td class="text-emerald"><strong>${item.ans}</strong></td>
          <td class="text-dim">${item.attempts === 'Skipped' ? 'Skipped' : `${item.attempts} attempts`}</td>
        </tr>
      `;
    });

    tableHtml += `</tbody></table>`;
    container.innerHTML = tableHtml;
  }

  function drillReviewProblems() {
    if (currentSession.reviewList.length === 0) return;
    const reviewDeck = currentSession.reviewList.map(item => ({
      id: item.id,
      prompt: item.prompt,
      ans: item.ans
    }));
    startSession(reviewDeck);
  }

  function renderZetamacProfileStats() {
    const curModeKey = zmMastery.activeMode || 'easy';
    const modeState = getModeState(curModeKey);
    const universe = generateModeUniverse(curModeKey);
    const masteredCount = Object.keys(modeState.mastered || {}).length;

    const zmPbVal = document.getElementById('zmPbVal');
    const zmAvgVal = document.getElementById('zmAvgVal');
    const zmCountVal = document.getElementById('zmCountVal');
    const zmBestRateVal = document.getElementById('zmBestRateVal');

    if (zmPbVal) zmPbVal.textContent = `${masteredCount} / ${universe.length}`;
    if (zmCountVal) zmCountVal.textContent = zmStats.totalDrills;

    if (zmStats.totalDrills > 0) {
      const avgScore = (zmStats.totalSolved / zmStats.totalDrills).toFixed(1);
      if (zmAvgVal) zmAvgVal.textContent = avgScore;
      const ratePerMin = zmStats.bestRate ? zmStats.bestRate.toFixed(1) : ((zmStats.totalSolved / Math.max(1, zmStats.totalSeconds)) * 60).toFixed(1);
      if (zmBestRateVal) zmBestRateVal.textContent = `${ratePerMin} / min`;
    } else {
      if (zmAvgVal) zmAvgVal.textContent = '--';
      if (zmBestRateVal) zmBestRateVal.textContent = '-- / min';
    }
  }

  function renderZetamacSparkline() {
    const chartArea = document.getElementById('zmSparklineChart');
    const trendEl = document.getElementById('zmSparklineTrend');
    if (!chartArea) return;

    const curModeKey = zmMastery.activeMode || 'easy';
    const modeState = getModeState(curModeKey);
    const universe = generateModeUniverse(curModeKey);
    const masteredCount = Object.keys(modeState.mastered || {}).length;
    const pct = universe.length > 0 ? Math.round((masteredCount / universe.length) * 100) : 0;

    chartArea.innerHTML = `
      <div style="font-family: var(--font-mono); font-size: 12px; color: var(--text-dim); display: flex; align-items: center; justify-content: space-between; width: 100%; padding: 4px 0;">
        <span>Curriculum Progress: <strong class="text-emerald">${masteredCount} / ${universe.length}</strong> (${pct}%)</span>
        <span>Target: <strong>Sub-1.3s pace</strong> for 90-100 score</span>
      </div>
    `;
    if (trendEl) {
      trendEl.textContent = `Lap ${modeState.lap || 1} in progress`;
      trendEl.className = 'sparkline-trend text-emerald';
    }
  }

  // --- Event Bindings & Mobile Touch Optimization ---
  function initEvents() {
    const ansInput = document.getElementById('zmAnswerInput');
    if (ansInput) {
      // 0ms delay auto-advance on input event
      ansInput.addEventListener('input', () => {
        checkInputAutoAdvance();
      });

      ansInput.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') {
          e.preventDefault();
          if (!checkInputAutoAdvance()) {
            handleWrongAttempt();
          }
        } else if (e.key === 'Tab') {
          e.preventDefault();
          skipCurrentProblem();
        } else if (e.key === 'Escape') {
          e.preventDefault();
          finishSession();
        }
      });
    }

    // Touch optimization: Tapping anywhere in game card keeps ansInput focused on mobile
    const zmPlayCard = document.getElementById('zmPlayCard');
    if (zmPlayCard) {
      zmPlayCard.addEventListener('click', (e) => {
        if (currentSession.active && !currentSession.paused) {
          if (ansInput && document.activeElement !== ansInput && e.target.tagName !== 'BUTTON') {
            ansInput.focus();
          }
        }
      });
    }

    // Mode Selector Pill click listeners
    const modePills = document.querySelectorAll('.zm-mode-pill');
    modePills.forEach(pill => {
      pill.addEventListener('click', () => {
        const mode = pill.dataset.mode;
        if (mode && MODES[mode]) {
          zmMastery.activeMode = mode;
          modePills.forEach(p => p.classList.remove('active'));
          pill.classList.add('active');
          saveStorage();
          updateModeDashboard();
        }
      });
    });

    // Duration target buttons
    document.querySelectorAll('.zm-duration-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('.zm-duration-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        zmMastery.countTarget = btn.dataset.count || '50';
        saveStorage();
        updateModeDashboard();
      });
    });

    // Heatmap drawer toggle
    const heatmapToggleBtn = document.getElementById('zmHeatmapToggleBtn');
    const heatmapDrawer = document.getElementById('zmHeatmapDrawer');
    if (heatmapToggleBtn && heatmapDrawer) {
      heatmapToggleBtn.addEventListener('click', () => {
        const isHidden = heatmapDrawer.style.display === 'none';
        heatmapDrawer.style.display = isHidden ? 'block' : 'none';
        heatmapToggleBtn.textContent = isHidden ? 'Hide Heatmap ▴' : 'Progression Heatmap ▾';
        if (isHidden) {
          renderMasteryHeatmap(zmMastery.activeMode || 'easy');
        }
      });
    }

    // Reset Mode button (strict 100% completion requirement)
    const resetModeBtn = document.getElementById('zmResetModeBtn');
    if (resetModeBtn) {
      resetModeBtn.addEventListener('click', resetCurrentModeLap);
    }

    // Start / Restart buttons
    const startBtn = document.getElementById('zmStartBtn');
    if (startBtn) startBtn.addEventListener('click', () => startSession());

    const restartBtn = document.getElementById('zmRestartBtn');
    if (restartBtn) restartBtn.addEventListener('click', () => startSession());

    const changeSettingsBtn = document.getElementById('zmChangeSettingsBtn');
    if (changeSettingsBtn) {
      changeSettingsBtn.addEventListener('click', () => {
        const zmStartScreen = document.getElementById('zmStartScreen');
        const zmResultScreen = document.getElementById('zmResultScreen');
        const zmAnalyticsCard = document.getElementById('zmAnalyticsCard');
        if (zmAnalyticsCard) zmAnalyticsCard.style.display = '';
        if (zmResultScreen) zmResultScreen.style.display = 'none';
        if (zmStartScreen) zmStartScreen.style.display = 'flex';
      });
    }

    const skipBtn = document.getElementById('zmSkipBtn');
    if (skipBtn) skipBtn.addEventListener('click', skipCurrentProblem);

    const pauseBtn = document.getElementById('zmPauseBtn');
    if (pauseBtn) pauseBtn.addEventListener('click', togglePause);

    const resumeBtn = document.getElementById('zmResumeBtn');
    if (resumeBtn) resumeBtn.addEventListener('click', togglePause);

    const endBtn = document.getElementById('zmEndBtn');
    if (endBtn) endBtn.addEventListener('click', finishSession);

    const endFromPauseBtn = document.getElementById('zmEndFromPauseBtn');
    if (endFromPauseBtn) endFromPauseBtn.addEventListener('click', finishSession);

    const drillMistakesBtn = document.getElementById('zmDrillMistakesBtn');
    if (drillMistakesBtn) drillMistakesBtn.addEventListener('click', drillReviewProblems);

    // Breakdown drawer toggle
    const breakdownToggleBtn = document.getElementById('zmBreakdownToggleBtn');
    const breakdownDrawer = document.getElementById('zmBreakdownDrawer');
    if (breakdownToggleBtn && breakdownDrawer) {
      breakdownToggleBtn.addEventListener('click', () => {
        const isHidden = breakdownDrawer.style.display === 'none';
        breakdownDrawer.style.display = isHidden ? 'block' : 'none';
        breakdownToggleBtn.textContent = isHidden ? 'Hide breakdown ▾' : 'View breakdown ▾';
      });
    }

    // Keyboard shortcuts
    document.addEventListener('keydown', (e) => {
      const zetamacView = document.getElementById('zetamac-view');
      if (!zetamacView || !zetamacView.classList.contains('active')) return;

      const startScreen = document.getElementById('zmStartScreen');
      const gameScreen = document.getElementById('zmGameScreen');
      const resultScreen = document.getElementById('zmResultScreen');

      if (startScreen && startScreen.style.display !== 'none') {
        if (e.key === 'Enter' && e.target.tagName !== 'BUTTON') {
          e.preventDefault();
          startSession();
        }
      }

      if (resultScreen && resultScreen.style.display !== 'none') {
        if ((e.key === 'Enter' || e.key === ' ') && e.target.tagName !== 'BUTTON') {
          e.preventDefault();
          startSession();
        }
      }

      if (gameScreen && gameScreen.style.display !== 'none') {
        if (e.key === ' ' && e.target === ansInput && ansInput.value.trim() === '') {
          e.preventDefault();
          togglePause();
        } else if (e.key === ' ' && e.target !== ansInput) {
          e.preventDefault();
          togglePause();
        }
      }
    });
  }

  // Global window exposes for testing & navigation
  window.loadZetamacStorage = loadStorage;
  window.startZetamacGame = () => startSession();
  window.isZetamacActive = () => Boolean(currentSession && currentSession.active);
  window.resetCurrentMathLap = resetCurrentModeLap;

  // Initialization
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => {
      initEvents();
      loadStorage();
    });
  } else {
    initEvents();
    loadStorage();
  }
})();
