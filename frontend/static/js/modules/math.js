// --- Mental Math Tool: Minimalist Quant Engine with Stamina & Performance Rating ---
(() => {
  const ZM_STORAGE_V2 = 'garv_arena_math_v2';
  const ZM_SETTINGS_KEY = 'garv_arena_math_tool_v3';

  // Exact Classic Zetamac Operational Ranges
  const CLASSIC_ZETAMAC_RANGES = {
    '+': { min1: 2, max1: 100, min2: 2, max2: 100 },
    '-': { min1: 2, max1: 100, min2: 2, max2: 100 },
    '*': { min1: 2, max1: 12, min2: 2, max2: 100 },
    '/': { min1: 2, max1: 12, min2: 2, max2: 100 }
  };

  // State Management
  let zmSettings = {
    countTarget: '50', // 25, 50, 100, 250, 'all'
    ops: {
      '*': true,
      '/': false,
      '+': false,
      '-': false
    },
    ranges: JSON.parse(JSON.stringify(CLASSIC_ZETAMAC_RANGES))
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
    reviewList: []
  };

  // --- Exhaustive Problem Pool Generator ---
  function buildProblemPool(activeOps, customRanges) {
    const pool = [];
    const r = customRanges || zmSettings.ranges || CLASSIC_ZETAMAC_RANGES;

    // 1. Multiplication (*)
    if (activeOps.includes('*')) {
      const min1 = Math.min(r['*'].min1, r['*'].max1);
      const max1 = Math.max(r['*'].min1, r['*'].max1);
      const min2 = Math.min(r['*'].min2, r['*'].max2);
      const max2 = Math.max(r['*'].min2, r['*'].max2);
      for (let f1 = min1; f1 <= max1; f1++) {
        for (let f2 = min2; f2 <= max2; f2++) {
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
    }

    // 2. Division (/)
    if (activeOps.includes('/')) {
      const min1 = Math.min(r['/'].min1, r['/'].max1);
      const max1 = Math.max(r['/'].min1, r['/'].max1);
      const min2 = Math.min(r['/'].min2, r['/'].max2);
      const max2 = Math.max(r['/'].min2, r['/'].max2);
      for (let d1 = min1; d1 <= max1; d1++) {
        for (let d2 = min2; d2 <= max2; d2++) {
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
    }

    // 3. Addition (+)
    if (activeOps.includes('+')) {
      const min1 = Math.min(r['+'].min1, r['+'].max1);
      const max1 = Math.max(r['+'].min1, r['+'].max1);
      const min2 = Math.min(r['+'].min2, r['+'].max2);
      const max2 = Math.max(r['+'].min2, r['+'].max2);
      for (let a = min1; a <= max1; a++) {
        for (let b = min2; b <= max2; b++) {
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
    }

    // 4. Subtraction (-)
    if (activeOps.includes('-')) {
      const min1 = Math.min(r['-'].min1, r['-'].max1);
      const max1 = Math.max(r['-'].min1, r['-'].max1);
      const min2 = Math.min(r['-'].min2, r['-'].max2);
      const max2 = Math.max(r['-'].min2, r['-'].max2);
      for (let s1 = min1; s1 <= max1; s1++) {
        for (let s2 = min2; s2 <= max2; s2++) {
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

  // --- Stamina & Performance Math ---
  function calculateStamina(problemTimes, problemErrors) {
    if (!problemTimes || problemTimes.length < 6) {
      return 100;
    }
    const n = problemTimes.length;
    const half = Math.floor(n / 2);

    const h1Times = problemTimes.slice(0, half);
    const h2Times = problemTimes.slice(half);

    const avgT1 = h1Times.reduce((a, b) => a + b, 0) / h1Times.length;
    const avgT2 = h2Times.reduce((a, b) => a + b, 0) / h2Times.length;

    // Pace retention ratio
    const paceRatio = Math.min(1.20, Math.max(0.40, avgT1 / Math.max(0.1, avgT2)));

    // Fatigue error penalty
    const h1Errors = (problemErrors ? problemErrors.slice(0, half) : []).reduce((a, b) => a + b, 0);
    const h2Errors = (problemErrors ? problemErrors.slice(half) : []).reduce((a, b) => a + b, 0);
    const errDelta = Math.max(0, h2Errors - h1Errors);
    const fatiguePenalty = errDelta * 0.06;

    const staminaRaw = (paceRatio - fatiguePenalty) * 100;
    return Math.min(100, Math.max(10, Math.round(staminaRaw)));
  }

  function calculateQuantScore(sessionData) {
    const { solved, wrong, skipped, elapsed, total, activeOps, stamina } = sessionData;

    // Net Score penalizing guessing (-2 per error, -1 per skip)
    const netScore = Math.max(0, solved - (2 * wrong) - (1 * skipped));

    // Net PPM Throughput
    const el = Math.max(1, elapsed);
    const netPpm = (netScore / el) * 60;

    // Operation weights: * (1.35), / (1.25), - (1.05), + (1.00)
    const opWeights = { '*': 1.35, '/': 1.25, '-': 1.05, '+': 1.00 };
    let totalOpWeight = 0;
    const ops = activeOps && activeOps.length > 0 ? activeOps : ['*'];
    ops.forEach(op => {
      totalOpWeight += (opWeights[op] || 1.0);
    });
    const avgOpWeight = totalOpWeight / ops.length;

    // Volume multiplier (rewards longer sessions requiring stamina)
    const vol = Math.max(1, total || solved);
    const volMult = Math.min(1.30, Math.max(0.85, 0.85 + 0.15 * Math.log(1 + vol / 15)));

    // Accuracy factor
    const totalActions = Math.max(1, solved + wrong + skipped);
    const accRatio = solved / totalActions;
    const accFactor = Math.pow(accRatio, 1.5);

    // Stamina factor
    const stamFactor = 0.50 + 0.50 * ((stamina || 100) / 100);

    // Session Performance Score
    const perfScore = Math.round(netPpm * 25 * avgOpWeight * volMult * stamFactor * accFactor);

    return {
      netScore,
      netPpm: parseFloat(netPpm.toFixed(1)),
      perfScore: Math.max(0, perfScore),
      accuracyPct: Math.round(accRatio * 100)
    };
  }

  // Calculate rating for legacy sessions
  function scoreSession(solved, durationSeconds, opsStr, totalTarget) {
    const s = parseInt(solved, 10) || 0;
    const dur = Math.max(1, parseInt(durationSeconds, 10) || 1);
    if (s === 0) return 0;
    const ppm = (s / dur) * 60;
    let opWeight = 1.0;
    if (opsStr) {
      if (opsStr.includes('×') || opsStr.includes('*')) opWeight = Math.max(opWeight, 1.35);
      if (opsStr.includes('÷') || opsStr.includes('/')) opWeight = Math.max(opWeight, 1.25);
      if (opsStr.includes('−') || opsStr.includes('-')) opWeight = Math.max(opWeight, 1.05);
    }
    const vol = Math.max(1, parseInt(totalTarget, 10) || s);
    const volMult = Math.min(1.30, Math.max(0.85, 0.85 + 0.15 * Math.log(1 + vol / 15)));
    return Math.round(ppm * 25 * opWeight * volMult);
  }

  function updateQuantRating(perfScore) {
    if (zmStats.rating === null || zmStats.rating === undefined) {
      zmStats.rating = perfScore;
      zmStats.peakRating = perfScore;
      return { curRating: 0, delta: perfScore, newRating: perfScore };
    }

    const curRating = zmStats.rating;
    const delta = Math.round(0.35 * (perfScore - curRating));
    const newRating = Math.max(0, curRating + delta);

    zmStats.rating = newRating;
    zmStats.peakRating = Math.max(zmStats.peakRating || 0, newRating);

    return { curRating, delta, newRating };
  }

  // --- Storage & Config ---
  function loadStorage() {
    zmStats = {
      rating: null,
      peakRating: null,
      pb: 0,
      totalDrills: 0,
      totalSolved: 0,
      totalSeconds: 0,
      bestRate: 0,
      history: []
    };

    try {
      const savedStats = window.storage ? window.storage.get(ZM_STORAGE_V2) : JSON.parse(localStorage.getItem(ZM_STORAGE_V2) || 'null');
      if (savedStats) {
        Object.assign(zmStats, savedStats);

        // Retroactively calculate genuine ratings for older history items if they lacked one or were set to flat 1200
        if (Array.isArray(zmStats.history)) {
          let hasLegacy = false;
          zmStats.history.forEach(item => {
            if (item.rating === undefined || item.rating === 1200 || !item.rating) {
              item.rating = scoreSession(item.score, item.duration, item.ops, item.total);
              hasLegacy = true;
            }
            if (item.tier) delete item.tier;
          });

          // Calculate current moving rating across sessions
          const valid = zmStats.history.filter(h => (h.rating || 0) > 0);
          if (valid.length > 0) {
            let cur = valid[0].rating;
            for (let i = 1; i < valid.length; i++) {
              cur = Math.round(cur * 0.7 + valid[i].rating * 0.3);
            }
            zmStats.rating = cur;
            zmStats.peakRating = Math.max(...valid.map(h => h.rating));
          } else if (zmStats.history.length === 0) {
            zmStats.rating = null;
            zmStats.peakRating = null;
          }

          if (hasLegacy) {
            saveStorage();
          }
        }
      }
    } catch (e) {}

    try {
      const parsed = window.storage ? window.storage.get(ZM_SETTINGS_KEY) : JSON.parse(localStorage.getItem(ZM_SETTINGS_KEY) || 'null');
      if (parsed) {
        if (parsed.ops) zmSettings.ops = Object.assign(zmSettings.ops, parsed.ops);
        if (parsed.countTarget) zmSettings.countTarget = parsed.countTarget;
        if (parsed.ranges) zmSettings.ranges = Object.assign(zmSettings.ranges, parsed.ranges);
      }
    } catch (e) {}

    syncControlsFromState();
    updatePoolCounters();
    renderZetamacProfileStats();
    renderZetamacSparkline();
  }

  function saveStorage() {
    try {
      if (window.storage) window.storage.set(ZM_STORAGE_V2, zmStats);
      else localStorage.setItem(ZM_STORAGE_V2, JSON.stringify(zmStats));
    } catch (e) {}
    try {
      if (window.storage) window.storage.set(ZM_SETTINGS_KEY, zmSettings);
      else localStorage.setItem(ZM_SETTINGS_KEY, JSON.stringify(zmSettings));
    } catch (e) {}
  }

  function getActiveOps() {
    const ops = [];
    if (document.getElementById('zmOpMul')?.checked) ops.push('*');
    if (document.getElementById('zmOpDiv')?.checked) ops.push('/');
    if (document.getElementById('zmOpAdd')?.checked) ops.push('+');
    if (document.getElementById('zmOpSub')?.checked) ops.push('-');
    if (ops.length === 0) {
      const mulChk = document.getElementById('zmOpMul');
      if (mulChk) mulChk.checked = true;
      ops.push('*');
    }
    return ops;
  }

  function syncControlsFromState() {
    const opMul = document.getElementById('zmOpMul');
    const opDiv = document.getElementById('zmOpDiv');
    const opAdd = document.getElementById('zmOpAdd');
    const opSub = document.getElementById('zmOpSub');
    if (opMul) opMul.checked = !!zmSettings.ops['*'];
    if (opDiv) opDiv.checked = !!zmSettings.ops['/'];
    if (opAdd) opAdd.checked = !!zmSettings.ops['+'];
    if (opSub) opSub.checked = !!zmSettings.ops['-'];

    ['zmOpMul', 'zmOpDiv', 'zmOpAdd', 'zmOpSub'].forEach(id => {
      const chk = document.getElementById(id);
      const card = chk?.closest('.zm-op-card');
      if (card && chk) card.classList.toggle('active', chk.checked);
    });

    document.querySelectorAll('.zm-duration-btn').forEach(btn => {
      const c = btn.dataset.count;
      btn.classList.toggle('active', c === String(zmSettings.countTarget));
    });

    const r = zmSettings.ranges;
    const assignVal = (id, val) => {
      const el = document.getElementById(id);
      if (el && val !== undefined) el.value = val;
    };
    assignVal('zmMulMin1', r['*'].min1);
    assignVal('zmMulMax1', r['*'].max1);
    assignVal('zmMulMin2', r['*'].min2);
    assignVal('zmMulMax2', r['*'].max2);

    assignVal('zmDivMin1', r['/'].min1);
    assignVal('zmDivMax1', r['/'].max1);
    assignVal('zmDivMin2', r['/'].min2);
    assignVal('zmDivMax2', r['/'].max2);

    assignVal('zmAddMin1', r['+'].min1);
    assignVal('zmAddMax1', r['+'].max1);
    assignVal('zmAddMin2', r['+'].min2);
    assignVal('zmAddMax2', r['+'].max2);

    assignVal('zmSubMin1', r['-'].min1);
    assignVal('zmSubMax1', r['-'].max1);
    assignVal('zmSubMin2', r['-'].min2);
    assignVal('zmSubMax2', r['-'].max2);
  }

  function syncStateFromInputs() {
    const getVal = (id, def) => {
      const el = document.getElementById(id);
      const n = parseInt(el?.value, 10);
      return isNaN(n) ? def : n;
    };

    zmSettings.ranges['*'] = {
      min1: getVal('zmMulMin1', 2),
      max1: getVal('zmMulMax1', 12),
      min2: getVal('zmMulMin2', 2),
      max2: getVal('zmMulMax2', 100)
    };

    zmSettings.ranges['/'] = {
      min1: getVal('zmDivMin1', 2),
      max1: getVal('zmDivMax1', 12),
      min2: getVal('zmDivMin2', 2),
      max2: getVal('zmDivMax2', 100)
    };

    zmSettings.ranges['+'] = {
      min1: getVal('zmAddMin1', 2),
      max1: getVal('zmAddMax1', 100),
      min2: getVal('zmAddMin2', 2),
      max2: getVal('zmAddMax2', 100)
    };

    zmSettings.ranges['-'] = {
      min1: getVal('zmSubMin1', 2),
      max1: getVal('zmSubMax1', 100),
      min2: getVal('zmSubMin2', 2),
      max2: getVal('zmSubMax2', 100)
    };

    zmSettings.ops['*'] = !!document.getElementById('zmOpMul')?.checked;
    zmSettings.ops['/'] = !!document.getElementById('zmOpDiv')?.checked;
    zmSettings.ops['+'] = !!document.getElementById('zmOpAdd')?.checked;
    zmSettings.ops['-'] = !!document.getElementById('zmOpSub')?.checked;

    ['zmOpMul', 'zmOpDiv', 'zmOpAdd', 'zmOpSub'].forEach(id => {
      const chk = document.getElementById(id);
      const card = chk?.closest('.zm-op-card');
      if (card && chk) {
        card.classList.toggle('active', chk.checked);
      }
    });

    saveStorage();
    updatePoolCounters();
  }

  function resetRangesToDefault() {
    zmSettings.ranges = JSON.parse(JSON.stringify(CLASSIC_ZETAMAC_RANGES));
    syncControlsFromState();
    saveStorage();
    updatePoolCounters();
    const btn = document.getElementById('zmResetRangesBtn');
    if (btn) {
      const orig = btn.innerHTML;
      btn.innerHTML = '✓ Reset!';
      btn.style.color = 'var(--ok, #3fb950)';
      setTimeout(() => {
        btn.innerHTML = orig;
        btn.style.color = '';
      }, 1500);
    }
  }

  function updatePoolCounters() {
    const r = zmSettings.ranges;
    const countMul = (Math.max(r['*'].max1, r['*'].min1) - Math.min(r['*'].max1, r['*'].min1) + 1) *
                     (Math.max(r['*'].max2, r['*'].min2) - Math.min(r['*'].max2, r['*'].min2) + 1);

    const div1 = Math.max(r['/'].max1, r['/'].min1) - Math.min(r['/'].max1, r['/'].min1) + 1;
    const div2 = Math.max(r['/'].max2, r['/'].min2) - Math.min(r['/'].max2, r['/'].min2) + 1;
    const countDiv = div1 * div2;

    const countAdd = (Math.max(r['+'].max1, r['+'].min1) - Math.min(r['+'].max1, r['+'].min1) + 1) *
                     (Math.max(r['+'].max2, r['+'].min2) - Math.min(r['+'].max2, r['+'].min2) + 1);

    const countSub = (Math.max(r['-'].max1, r['-'].min1) - Math.min(r['-'].max1, r['-'].min1) + 1) *
                     (Math.max(r['-'].max2, r['-'].min2) - Math.min(r['-'].max2, r['-'].min2) + 1);

    const bMul = document.getElementById('zmCountBadgeMul');
    const bDiv = document.getElementById('zmCountBadgeDiv');
    const bAdd = document.getElementById('zmCountBadgeAdd');
    const bSub = document.getElementById('zmCountBadgeSub');
    if (bMul) bMul.textContent = `${countMul.toLocaleString()} values`;
    if (bDiv) bDiv.textContent = `${countDiv.toLocaleString()} values`;
    if (bAdd) bAdd.textContent = `${countAdd.toLocaleString()} values`;
    if (bSub) bSub.textContent = `${countSub.toLocaleString()} values`;

    const activeOps = getActiveOps();
    let totalPool = 0;
    if (activeOps.includes('*')) totalPool += countMul;
    if (activeOps.includes('/')) totalPool += countDiv;
    if (activeOps.includes('+')) totalPool += countAdd;
    if (activeOps.includes('-')) totalPool += countSub;

    const poolBadge = document.getElementById('zmPoolBadge');
    if (poolBadge) poolBadge.textContent = `${totalPool.toLocaleString()} Values`;

    const startBtn = document.getElementById('zmStartBtn');
    if (startBtn) {
      if (zmSettings.countTarget === 'all') {
        startBtn.textContent = `Start Practice Session (${totalPool.toLocaleString()} values)`;
      } else {
        const count = Math.min(totalPool, parseInt(zmSettings.countTarget, 10));
        startBtn.textContent = `Start Practice Session (${count} problems)`;
      }
    }
  }

  // --- Session Lifecycle ---
  function startSession(customDeck) {
    if (typeof getAudioContext === 'function') getAudioContext();

    let deck = [];
    if (Array.isArray(customDeck) && customDeck.length > 0) {
      deck = shuffleArray([...customDeck]);
    } else {
      const activeOps = getActiveOps();
      const fullPool = buildProblemPool(activeOps, zmSettings.ranges);
      shuffleArray(fullPool);

      if (zmSettings.countTarget === 'all' || isNaN(parseInt(zmSettings.countTarget, 10))) {
        deck = fullPool;
      } else {
        const take = Math.min(fullPool.length, parseInt(zmSettings.countTarget, 10));
        deck = fullPool.slice(0, take);
      }
    }

    if (deck.length === 0) {
      alert('Please select at least one operation to practice.');
      return;
    }

    currentSession = {
      active: true,
      paused: false,
      deck: deck,
      index: 0,
      total: deck.length,
      solvedCount: 0,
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
      reviewList: []
    };

    // DOM transition to game screen
    const zmStartScreen = document.getElementById('zmStartScreen');
    const zmResultScreen = document.getElementById('zmResultScreen');
    const zmConfigHeader = document.getElementById('zmConfigHeader');
    const zmGameScreen = document.getElementById('zmGameScreen');
    const zmPausedOverlay = document.getElementById('zmPausedOverlay');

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
      const curStamina = calculateStamina(currentSession.problemTimes, currentSession.problemErrors);
      hudStamina.textContent = `${curStamina}%`;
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
    if (typeof playBeep === 'function') {
      playBeep(960, 0.025, 'sine', 0.08);
    }

    const probDuration = Math.max(0.1, (Date.now() - currentSession.currentProblemStartTime) / 1000);
    currentSession.problemTimes.push(probDuration);
    currentSession.problemErrors.push(currentSession.currentProblemErrors);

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

    const probDuration = Math.max(0.1, (Date.now() - currentSession.currentProblemStartTime) / 1000);
    currentSession.problemTimes.push(probDuration);
    currentSession.problemErrors.push(1);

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
    }, 600);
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
    const staminaPct = calculateStamina(currentSession.problemTimes, currentSession.problemErrors);

    const activeOps = getActiveOps();
    const qData = calculateQuantScore({
      solved: solved,
      wrong: currentSession.wrongCount,
      skipped: currentSession.skippedCount,
      elapsed: elapsed,
      total: currentSession.total,
      activeOps: activeOps,
      stamina: staminaPct
    });

    const { delta, newRating } = updateQuantRating(qData.perfScore);

    const m = Math.floor(elapsed / 60);
    const s = elapsed % 60;
    const timeFormatted = `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;

    // Update Telemetry
    zmStats.totalDrills++;
    zmStats.totalSolved += solved;
    zmStats.totalSeconds += elapsed;
    if (solved > zmStats.pb) {
      zmStats.pb = solved;
    }
    if (qData.netPpm > (zmStats.bestRate || 0)) {
      zmStats.bestRate = qData.netPpm;
    }

    const now = new Date();
    const dateStr = now.toLocaleDateString([], { day: '2-digit', month: 'short' }) + ' ' + now.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    const activeOpsList = activeOps.map(op => ({ '*': '×', '/': '÷', '+': '+', '-': '−' }[op])).join(' ');

    zmStats.history.push({
      id: Date.now(),
      date: dateStr,
      score: solved,
      netScore: qData.netScore,
      total: currentSession.total,
      duration: elapsed,
      ops: activeOpsList,
      speed: qData.netPpm,
      stamina: `${staminaPct}%`,
      accuracy: `${qData.accuracyPct}%`,
      rating: newRating,
      delta: delta
    });

    saveStorage();
    renderZetamacProfileStats();
    renderZetamacSparkline();

    // Render Result Screen
    const zmGameScreen = document.getElementById('zmGameScreen');
    const zmResultScreen = document.getElementById('zmResultScreen');
    const zmConfigHeader = document.getElementById('zmConfigHeader');

    if (zmGameScreen) zmGameScreen.style.display = 'none';
    if (zmConfigHeader) zmConfigHeader.style.display = 'flex';
    if (zmResultScreen) zmResultScreen.style.display = 'flex';

    const resultRating = document.getElementById('zmResultRating');
    const resultDelta = document.getElementById('zmResultDelta');
    const finalScore = document.getElementById('zmFinalScore');
    const netScoreEl = document.getElementById('zmNetScore');
    const sumCompleted = document.getElementById('zmSumCompleted');
    const sumTime = document.getElementById('zmSumTime');
    const speedPpmEl = document.getElementById('zmSpeedPpm');
    const sumStamina = document.getElementById('zmSumStamina');
    const sumAccuracy = document.getElementById('zmSumAccuracy');

    if (resultRating) resultRating.textContent = newRating;
    if (resultDelta) {
      resultDelta.textContent = delta >= 0 ? `+${delta}` : `${delta}`;
      resultDelta.className = `zm-rating-delta ${delta >= 0 ? 'text-emerald' : 'text-amber'}`;
    }

    if (finalScore) finalScore.textContent = solved;
    if (netScoreEl) netScoreEl.textContent = qData.netScore;
    if (sumCompleted) sumCompleted.textContent = `${qData.netScore} net / ${currentSession.total}`;
    if (sumTime) sumTime.textContent = timeFormatted;
    if (speedPpmEl) speedPpmEl.textContent = `${qData.netPpm}/min (${(elapsed / Math.max(1, solved)).toFixed(1)}s)`;
    if (sumStamina) sumStamina.textContent = `${staminaPct}%`;
    if (sumAccuracy) sumAccuracy.textContent = `${qData.accuracyPct}%`;

    renderReviewSection();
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

  // --- Profile Telemetry & Sparkline Rendering ---
  function renderZetamacProfileStats() {
    const zmAnalyticsCard = document.getElementById('zmAnalyticsCard');
    const zmAnalyticsFull = document.getElementById('zmAnalyticsFull');
    const zmAnalyticsEmptyStrip = document.getElementById('zmAnalyticsEmptyStrip');

    const hasSessions = zmStats.totalDrills > 0;
    if (!hasSessions) {
      if (zmAnalyticsCard) zmAnalyticsCard.classList.add('is-collapsed-empty');
      if (zmAnalyticsFull) zmAnalyticsFull.style.display = 'none';
      if (zmAnalyticsEmptyStrip) zmAnalyticsEmptyStrip.style.display = 'flex';
      return;
    }

    if (zmAnalyticsCard) zmAnalyticsCard.classList.remove('is-collapsed-empty');
    if (zmAnalyticsFull) zmAnalyticsFull.style.display = 'block';
    if (zmAnalyticsEmptyStrip) zmAnalyticsEmptyStrip.style.display = 'none';

    const currentRating = zmStats.rating != null ? zmStats.rating : '--';

    const zmPbVal = document.getElementById('zmPbVal');
    const zmAvgVal = document.getElementById('zmAvgVal');
    const zmCountVal = document.getElementById('zmCountVal');
    const zmBestRateVal = document.getElementById('zmBestRateVal');

    if (zmPbVal) zmPbVal.textContent = currentRating;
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

    const history = zmStats.history || [];
    if (history.length === 0) {
      chartArea.innerHTML = `<span class="sparkline-empty-text">Zero sessions recorded. Start a drill to map speed, accuracy &amp; stamina.</span>`;
      if (trendEl) trendEl.textContent = 'Awaiting baseline';
      return;
    }

    const recent = history.slice(-10);
    const ratings = recent.map(r => r.rating || 0);
    const maxRating = Math.max(...ratings, 100);
    const minRating = Math.min(...ratings, 0);
    const range = Math.max(50, maxRating - minRating);

    let barsHtml = '<div class="sparkline-bars-row">';
    recent.forEach((item) => {
      const r = item.rating || 0;
      const heightPct = r > 0 ? Math.max(14, Math.round(((r - minRating) / range) * 86 + 14)) : 8;
      const isPeak = r === zmStats.peakRating && r > 0;
      const barClass = isPeak ? 'spark-bar is-best' : 'spark-bar';

      barsHtml += `
        <div class="spark-col" title="${item.date}: Rating ${r} • ${item.score} solved in ${item.duration}s">
          <span class="spark-val">${r > 0 ? r : 0}</span>
          <div class="${barClass}" style="height: ${heightPct}%;"></div>
        </div>
      `;
    });
    barsHtml += '</div>';
    chartArea.innerHTML = barsHtml;

    if (trendEl && recent.length >= 2) {
      const first = recent[0].rating || 0;
      const last = recent[recent.length - 1].rating || 0;
      const diff = last - first;
      if (diff > 0) {
        trendEl.textContent = `▲ +${diff} Rating`;
        trendEl.className = 'sparkline-trend text-emerald';
      } else if (diff < 0) {
        trendEl.textContent = `▼ ${diff} Rating`;
        trendEl.className = 'sparkline-trend text-amber';
      } else {
        trendEl.textContent = `Steady pace`;
        trendEl.className = 'sparkline-trend text-dim';
      }
    }
  }

  // --- Event Bindings ---
  function initEvents() {
    const ansInput = document.getElementById('zmAnswerInput');
    if (ansInput) {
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

    if (window.keyRegistry) {
      window.keyRegistry.register({
        keys: ['enter', 'space'],
        scope: 'arena-zetamac',
        priority: 45,
        category: 'Arena & Practice',
        description: 'Start / Replay Zetamac Drill',
        displayKey: 'Enter / Space',
        when: () => {
          const zetamacView = document.getElementById('zetamac-view');
          if (!zetamacView || !zetamacView.classList.contains('active')) return false;
          const startScreen = document.getElementById('zmStartScreen');
          const resultScreen = document.getElementById('zmResultScreen');
          const startVisible = startScreen && startScreen.style.display !== 'none';
          const resultVisible = resultScreen && resultScreen.style.display !== 'none';
          return (startVisible || resultVisible) && document.activeElement.tagName !== 'BUTTON';
        },
        handler: () => {
          startSession();
          return true;
        }
      });

      window.keyRegistry.register({
        combo: 'space',
        scope: 'arena-zetamac',
        priority: 45,
        category: 'Arena & Practice',
        description: 'Pause / Resume Zetamac Drill',
        displayKey: 'Space',
        when: (e) => {
          const zetamacView = document.getElementById('zetamac-view');
          if (!zetamacView || !zetamacView.classList.contains('active')) return false;
          const gameScreen = document.getElementById('zmGameScreen');
          if (!gameScreen || gameScreen.style.display === 'none') return false;
          const ansInput = document.getElementById('zmAnswerInput');
          if (e.target === ansInput && ansInput.value.trim() !== '') return false;
          return true;
        },
        handler: () => {
          togglePause();
          return true;
        }
      });
    } else {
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

    // Target duration buttons
    document.querySelectorAll('.zm-duration-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('.zm-duration-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        zmSettings.countTarget = btn.dataset.count || '50';
        saveStorage();
        updatePoolCounters();
      });
    });

    // Checkboxes change listeners
    ['zmOpMul', 'zmOpDiv', 'zmOpAdd', 'zmOpSub'].forEach(id => {
      const el = document.getElementById(id);
      if (el) {
        el.addEventListener('change', () => {
          syncStateFromInputs();
        });
      }
    });

    // Range input change listeners
    const rangeIds = [
      'zmMulMin1', 'zmMulMax1', 'zmMulMin2', 'zmMulMax2',
      'zmDivMin1', 'zmDivMax1', 'zmDivMin2', 'zmDivMax2',
      'zmAddMin1', 'zmAddMax1', 'zmAddMin2', 'zmAddMax2',
      'zmSubMin1', 'zmSubMax1', 'zmSubMin2', 'zmSubMax2'
    ];
    rangeIds.forEach(id => {
      const inp = document.getElementById(id);
      if (inp) {
        inp.addEventListener('input', syncStateFromInputs);
        inp.addEventListener('change', syncStateFromInputs);
      }
    });

    const resetRangesBtn = document.getElementById('zmResetRangesBtn');
    if (resetRangesBtn) {
      resetRangesBtn.addEventListener('click', resetRangesToDefault);
    }

    const startBtn = document.getElementById('zmStartBtn');
    if (startBtn) startBtn.addEventListener('click', () => startSession());

    const restartBtn = document.getElementById('zmRestartBtn');
    if (restartBtn) restartBtn.addEventListener('click', () => startSession());

    const changeSettingsBtn = document.getElementById('zmChangeSettingsBtn');
    if (changeSettingsBtn) {
      changeSettingsBtn.addEventListener('click', () => {
        const zmStartScreen = document.getElementById('zmStartScreen');
        const zmResultScreen = document.getElementById('zmResultScreen');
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

    // History Modal
    const zmHistoryModal = document.getElementById('zmHistoryModal');
    const zmHistoryModalBtn = document.getElementById('zmHistoryModalBtn');
    const zmHistoryModalBtnEmpty = document.getElementById('zmHistoryModalBtnEmpty');
    const zmCloseHistoryBtn = document.getElementById('zmCloseHistoryBtn');
    const zmDoneHistoryBtn = document.getElementById('zmDoneHistoryBtn');
    const zmClearHistoryBtn = document.getElementById('zmClearHistoryBtn');

    function openHistoryModal() {
      if (!zmHistoryModal) return;
      const history = zmStats.history || [];
      const tbody = document.getElementById('zmHistoryTableBody');
      const totalSessionsEl = document.getElementById('zmHistTotalSessions');
      const allTimePbEl = document.getElementById('zmHistAllTimePb');
      const lifetimeSolvesEl = document.getElementById('zmHistLifetimeSolves');

      if (totalSessionsEl) totalSessionsEl.textContent = history.length;
      if (allTimePbEl) allTimePbEl.textContent = zmStats.peakRating ? zmStats.peakRating : '--';
      if (lifetimeSolvesEl) lifetimeSolvesEl.textContent = zmStats.totalSolved;

      if (tbody) {
        if (history.length === 0) {
          tbody.innerHTML = `<tr><td colspan="8" class="text-center text-dim" style="padding: 24px;">No drill history recorded yet. Complete a session to establish your Quant Rating.</td></tr>`;
        } else {
          tbody.innerHTML = [...history].reverse().map((r, i) => {
            const isPb = r.rating === zmStats.peakRating && (r.rating || 0) > 0;
            return `
              <tr class="${isPb ? 'is-pb-row' : ''}">
                <td>${history.length - i}</td>
                <td>${r.date}</td>
                <td><strong>${r.rating ? r.rating : '--'}</strong></td>
                <td>${r.duration}s</td>
                <td><code class="history-ops">${r.ops || '×'}</code></td>
                <td><strong class="${isPb ? 'text-gold' : 'text-title'}">${r.score}</strong> ${isPb ? '★' : ''}</td>
                <td><span class="text-cyan">${r.speed}/min</span></td>
                <td>${r.stamina ? `${r.stamina}` : (r.accuracy || '100%')}</td>
              </tr>
            `;
          }).join('');
        }
      }
      zmHistoryModal.style.display = 'flex';
    }

    function closeHistoryModal() {
      if (zmHistoryModal) zmHistoryModal.style.display = 'none';
    }

    if (zmHistoryModalBtn) zmHistoryModalBtn.addEventListener('click', openHistoryModal);
    if (zmHistoryModalBtnEmpty) zmHistoryModalBtnEmpty.addEventListener('click', openHistoryModal);
    if (zmCloseHistoryBtn) zmCloseHistoryBtn.addEventListener('click', closeHistoryModal);
    if (zmDoneHistoryBtn) zmDoneHistoryBtn.addEventListener('click', closeHistoryModal);
    if (zmClearHistoryBtn) {
      zmClearHistoryBtn.addEventListener('click', () => {
        if (confirm('Are you sure you want to reset all mental math drill history?')) {
          zmStats.history = [];
          zmStats.totalDrills = 0;
          zmStats.totalSolved = 0;
          zmStats.totalSeconds = 0;
          zmStats.pb = 0;
          zmStats.rating = null;
          zmStats.peakRating = null;
          zmStats.bestRate = 0;
          saveStorage();
          renderZetamacProfileStats();
          renderZetamacSparkline();
          openHistoryModal();
        }
      });
    }
  }

  // Global window exposes
  window.loadZetamacStorage = loadStorage;
  window.startZetamacGame = () => startSession();
  window.isZetamacActive = () => Boolean(currentSession && currentSession.active);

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
