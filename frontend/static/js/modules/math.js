// --- Mental Math Tool: Exhaustive Practice Space with Zero Duplicates ---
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
    countTarget: 'all', // 'all', 25, 50, 100, 250
    ops: {
      '*': true,
      '/': false,
      '+': false,
      '-': false
    },
    ranges: JSON.parse(JSON.stringify(CLASSIC_ZETAMAC_RANGES))
  };

  let zmStats = {
    pb: 0,
    totalDrills: 0,
    totalSolved: 0,
    totalSeconds: 0,
    history: []
  };

  let currentSession = {
    active: false,
    paused: false,
    deck: [],
    index: 0,
    total: 0,
    solvedCount: 0,
    elapsedSeconds: 0,
    timerInterval: null,
    currentAnswer: null,
    currentProblem: null,
    attempts: {},
    reviewList: []
  };

  // --- Exhaustive Problem Pool Generator ---
  function buildProblemPool(activeOps, customRanges) {
    const pool = [];
    const r = customRanges || zmSettings.ranges || CLASSIC_ZETAMAC_RANGES;

    // 1. Multiplication (*)
    // Factors: f1 in [min1, max1] (default 2..12), f2 in [min2, max2] (default 2..100)
    // Every unique pair (f1, f2) is generated -> 11 x 99 = 1,089 problems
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
    // Reverses multiplication with clean integer dividends
    // Both prod / d1 and prod / d2 are generated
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
          if (d1 !== d2) {
            pool.push({
              id: `div_${prod}_${d2}`,
              op: '/',
              opSymbol: '÷',
              a: prod,
              b: d2,
              ans: d1,
              prompt: `${prod} ÷ ${d2}`
            });
          }
        }
      }
    }

    // 3. Addition (+)
    // a in [min1, max1], b in [min2, max2]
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
    // Positive differences: sums s1 + s2 inverted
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

  // Modern Fisher-Yates array shuffle
  function shuffleArray(arr) {
    for (let i = arr.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      const temp = arr[i];
      arr[i] = arr[j];
      arr[j] = temp;
    }
    return arr;
  }

  // --- Storage & Config ---
  function loadStorage() {
    try {
      const savedStats = window.storage ? window.storage.get(ZM_STORAGE_V2) : JSON.parse(localStorage.getItem(ZM_STORAGE_V2) || 'null');
      if (savedStats) {
        zmStats = Object.assign({ pb: 0, totalDrills: 0, totalSolved: 0, totalSeconds: 0, history: [] }, savedStats);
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
      // Safety: keep at least multiplication checked
      const mulChk = document.getElementById('zmOpMul');
      if (mulChk) mulChk.checked = true;
      ops.push('*');
    }
    return ops;
  }

  function syncControlsFromState() {
    // Checkboxes
    const opMul = document.getElementById('zmOpMul');
    const opDiv = document.getElementById('zmOpDiv');
    const opAdd = document.getElementById('zmOpAdd');
    const opSub = document.getElementById('zmOpSub');
    if (opMul) opMul.checked = !!zmSettings.ops['*'];
    if (opDiv) opDiv.checked = !!zmSettings.ops['/'];
    if (opAdd) opAdd.checked = !!zmSettings.ops['+'];
    if (opSub) opSub.checked = !!zmSettings.ops['-'];

    // Session size buttons
    document.querySelectorAll('.zm-duration-btn').forEach(btn => {
      const c = btn.dataset.count;
      btn.classList.toggle('active', c === String(zmSettings.countTarget));
    });

    // Custom range inputs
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

    saveStorage();
    updatePoolCounters();
  }

  function updatePoolCounters() {
    const r = zmSettings.ranges;
    const countMul = (Math.max(r['*'].max1, r['*'].min1) - Math.min(r['*'].max1, r['*'].min1) + 1) *
                     (Math.max(r['*'].max2, r['*'].min2) - Math.min(r['*'].max2, r['*'].min2) + 1);

    // Division generates both forms
    const div1 = Math.max(r['/'].max1, r['/'].min1) - Math.min(r['/'].max1, r['/'].min1) + 1;
    const div2 = Math.max(r['/'].max2, r['/'].min2) - Math.min(r['/'].max2, r['/'].min2) + 1;
    const countDiv = (div1 * div2) + (div1 * div2 - Math.min(div1, div2));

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

    // Calculate currently selected pool size
    const activeOps = getActiveOps();
    let totalPool = 0;
    if (activeOps.includes('*')) totalPool += countMul;
    if (activeOps.includes('/')) totalPool += countDiv;
    if (activeOps.includes('+')) totalPool += countAdd;
    if (activeOps.includes('-')) totalPool += countSub;

    const poolBadge = document.getElementById('zmPoolBadge');
    if (poolBadge) poolBadge.textContent = `${totalPool.toLocaleString()} Values in Pool`;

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
      elapsedSeconds: 0,
      timerInterval: null,
      currentAnswer: null,
      currentProblem: null,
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
  }

  function presentProblem() {
    if (currentSession.index >= currentSession.deck.length) {
      finishSession();
      return;
    }

    const prob = currentSession.deck[currentSession.index];
    currentSession.currentProblem = prob;
    currentSession.currentAnswer = prob.ans;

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

    currentSession.solvedCount++;
    currentSession.index++;
    presentProblem();
  }

  function handleWrongAttempt() {
    const ansInput = document.getElementById('zmAnswerInput');
    if (!ansInput) return;

    const prob = currentSession.currentProblem;
    if (prob) {
      currentSession.attempts[prob.id] = (currentSession.attempts[prob.id] || 0) + 1;
      // Record for review if not already present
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
    void ansInput.offsetWidth; // force re-flow for CSS shake animation
    ansInput.classList.add('zm-shake');
    ansInput.value = '';
  }

  function skipCurrentProblem() {
    if (!currentSession.active || currentSession.paused) return;
    const prob = currentSession.currentProblem;
    if (!prob) return;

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
    }, 700);
  }

  function togglePause() {
    if (!currentSession.active) return;
    currentSession.paused = !currentSession.paused;

    const overlay = document.getElementById('zmPausedOverlay');
    if (overlay) {
      overlay.style.display = currentSession.paused ? 'flex' : 'none';
    }

    if (!currentSession.paused) {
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
    const totalAttempted = Math.max(1, currentSession.index);
    const avgSecPerProb = (elapsed / Math.max(1, solved)).toFixed(1);
    const speedPpm = parseFloat(((solved / elapsed) * 60).toFixed(1));
    const accuracyPct = Math.round((solved / Math.max(1, solved + currentSession.reviewList.length)) * 100);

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

    const now = new Date();
    const dateStr = now.toLocaleDateString([], { day: '2-digit', month: 'short' }) + ' ' + now.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    const activeOpsList = getActiveOps().map(op => ({ '*': '×', '/': '÷', '+': '+', '-': '−' }[op])).join(' ');

    zmStats.history.push({
      id: Date.now(),
      date: dateStr,
      score: solved,
      total: currentSession.total,
      duration: elapsed,
      ops: activeOpsList,
      speed: speedPpm,
      accuracy: `${accuracyPct}%`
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

    const finalScore = document.getElementById('zmFinalScore');
    const sumCompleted = document.getElementById('zmSumCompleted');
    const sumTime = document.getElementById('zmSumTime');
    const speedPpmEl = document.getElementById('zmSpeedPpm');
    const sumAccuracy = document.getElementById('zmSumAccuracy');

    if (finalScore) finalScore.textContent = solved;
    if (sumCompleted) sumCompleted.textContent = `${solved} / ${currentSession.total}`;
    if (sumTime) sumTime.textContent = timeFormatted;
    if (speedPpmEl) speedPpmEl.textContent = `${avgSecPerProb}s/prob (${speedPpm}/min)`;
    if (sumAccuracy) sumAccuracy.textContent = `${accuracyPct}%`;

    // Render Review List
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

  // Drill only missed problems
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

    const zmPbVal = document.getElementById('zmPbVal');
    const zmAvgVal = document.getElementById('zmAvgVal');
    const zmCountVal = document.getElementById('zmCountVal');
    const zmBestRateVal = document.getElementById('zmBestRateVal');

    if (zmPbVal) zmPbVal.textContent = zmStats.pb > 0 ? zmStats.pb : '--';
    if (zmCountVal) zmCountVal.textContent = zmStats.totalDrills;

    if (zmStats.totalDrills > 0 && zmStats.totalSeconds > 0) {
      const avgScore = (zmStats.totalSolved / zmStats.totalDrills).toFixed(1);
      if (zmAvgVal) zmAvgVal.textContent = avgScore;

      const ratePerMin = ((zmStats.totalSolved / zmStats.totalSeconds) * 60).toFixed(1);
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
      chartArea.innerHTML = `<span class="sparkline-empty-text">Zero data points in telemetry. Run your first drill to map pace progression.</span>`;
      if (trendEl) trendEl.textContent = 'Awaiting baseline';
      return;
    }

    const recent = history.slice(-10);
    const scores = recent.map(r => r.score);
    const maxScore = Math.max(...scores, 1);

    let barsHtml = '<div class="sparkline-bars-row">';
    recent.forEach((item) => {
      const heightPct = Math.max(12, Math.round((item.score / maxScore) * 100));
      const isBest = item.score === zmStats.pb && item.score > 0;
      const barClass = isBest ? 'spark-bar is-best' : 'spark-bar';
      barsHtml += `
        <div class="spark-col" title="${item.date}: ${item.score} solved (${item.speed}/min)">
          <span class="spark-val">${item.score}</span>
          <div class="${barClass}" style="height: ${heightPct}%;"></div>
        </div>
      `;
    });
    barsHtml += '</div>';
    chartArea.innerHTML = barsHtml;

    if (trendEl && recent.length >= 2) {
      const firstHalf = recent.slice(0, Math.floor(recent.length / 2));
      const secondHalf = recent.slice(Math.floor(recent.length / 2));
      const avg1 = firstHalf.reduce((a, b) => a + b.score, 0) / firstHalf.length;
      const avg2 = secondHalf.reduce((a, b) => a + b.score, 0) / secondHalf.length;
      const diff = avg2 - avg1;
      if (diff > 0.5) {
        trendEl.textContent = `▲ +${diff.toFixed(1)} avg improvement`;
        trendEl.className = 'sparkline-trend text-emerald';
      } else if (diff < -0.5) {
        trendEl.textContent = `▼ ${diff.toFixed(1)} avg`;
        trendEl.className = 'sparkline-trend text-amber';
      } else {
        trendEl.textContent = `Steady pace`;
        trendEl.className = 'sparkline-trend text-dim';
      }
    }
  }

  // --- Event Bindings ---
  function initEvents() {
    // Answer input auto-advance on keystroke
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

    // Global Keydown Handler for Space / Pause / Start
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

        // Start on Enter from setup
        if (startScreen && startScreen.style.display !== 'none') {
          if (e.key === 'Enter' && e.target.tagName !== 'BUTTON') {
            e.preventDefault();
            startSession();
          }
        }

        // Replay on Enter / Space from result
        if (resultScreen && resultScreen.style.display !== 'none') {
          if ((e.key === 'Enter' || e.key === ' ') && e.target.tagName !== 'BUTTON') {
            e.preventDefault();
            startSession();
          }
        }

        // Space to toggle pause while in session (when not typing a number)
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

    // Session Size Selector Buttons
    document.querySelectorAll('.zm-duration-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('.zm-duration-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        zmSettings.countTarget = btn.dataset.count || 'all';
        saveStorage();
        updatePoolCounters();
      });
    });

    // Preset chips
    document.querySelectorAll('.zm-preset-chip').forEach(chip => {
      chip.addEventListener('click', () => {
        document.querySelectorAll('.zm-preset-chip').forEach(c => c.classList.remove('active'));
        chip.classList.add('active');
        const p = chip.dataset.preset;

        const opMul = document.getElementById('zmOpMul');
        const opDiv = document.getElementById('zmOpDiv');
        const opAdd = document.getElementById('zmOpAdd');
        const opSub = document.getElementById('zmOpSub');

        if (p === 'mul') {
          if (opMul) opMul.checked = true;
          if (opDiv) opDiv.checked = false;
          if (opAdd) opAdd.checked = false;
          if (opSub) opSub.checked = false;
        } else if (p === 'mul_div') {
          if (opMul) opMul.checked = true;
          if (opDiv) opDiv.checked = true;
          if (opAdd) opAdd.checked = false;
          if (opSub) opSub.checked = false;
        } else if (p === 'all') {
          if (opMul) opMul.checked = true;
          if (opDiv) opDiv.checked = true;
          if (opAdd) opAdd.checked = true;
          if (opSub) opSub.checked = true;
        } else if (p === 'add_sub') {
          if (opMul) opMul.checked = false;
          if (opDiv) opDiv.checked = false;
          if (opAdd) opAdd.checked = true;
          if (opSub) opSub.checked = true;
        }

        syncStateFromInputs();
      });
    });

    // Checkboxes change listeners
    ['zmOpMul', 'zmOpDiv', 'zmOpAdd', 'zmOpSub'].forEach(id => {
      const el = document.getElementById(id);
      if (el) {
        el.addEventListener('change', () => {
          document.querySelectorAll('.zm-preset-chip').forEach(c => c.classList.remove('active'));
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
        inp.addEventListener('change', syncStateFromInputs);
      }
    });

    // Buttons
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

    // Breakdown toggle on result screen
    const breakdownToggleBtn = document.getElementById('zmBreakdownToggleBtn');
    const breakdownDrawer = document.getElementById('zmBreakdownDrawer');
    if (breakdownToggleBtn && breakdownDrawer) {
      breakdownToggleBtn.addEventListener('click', () => {
        const isHidden = breakdownDrawer.style.display === 'none';
        breakdownDrawer.style.display = isHidden ? 'block' : 'none';
        breakdownToggleBtn.textContent = isHidden ? 'Hide breakdown ▴' : 'View breakdown ▾';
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
      if (allTimePbEl) allTimePbEl.textContent = zmStats.pb;
      if (lifetimeSolvesEl) lifetimeSolvesEl.textContent = zmStats.totalSolved;

      if (tbody) {
        if (history.length === 0) {
          tbody.innerHTML = `<tr><td colspan="8" class="text-center text-dim" style="padding: 24px;">No drill history recorded yet. Complete a practice session to start mapping performance.</td></tr>`;
        } else {
          tbody.innerHTML = [...history].reverse().map((r, i) => {
            const isPb = r.score === zmStats.pb && r.score > 0;
            return `
              <tr class="${isPb ? 'is-pb-row' : ''}">
                <td>${history.length - i}</td>
                <td>${r.date}</td>
                <td><span class="history-tier-pill tier-medium">${r.total ? `${r.score}/${r.total}` : r.score}</span></td>
                <td>${r.duration}s</td>
                <td><code class="history-ops">${r.ops || '×'}</code></td>
                <td><strong class="${isPb ? 'text-gold' : 'text-title'}">${r.score}</strong> ${isPb ? '★' : ''}</td>
                <td><span class="text-cyan">${r.speed}/min</span></td>
                <td>${r.accuracy || '100%'}</td>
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