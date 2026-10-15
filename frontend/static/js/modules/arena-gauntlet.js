/**
 * OmniDash Interview Gauntlet Engine (Mission 14)
 * Chains: 60s Zetamac -> Random Quant Puzzle -> 60s Code Typing Sprint
 * Produces composite score, per-stage telemetry, and shareable scorecard.
 */

(function () {
  const GAUNTLET_STORAGE_KEY = 'omnidash:gauntlet_stats';

  let currentStage = 0; // 0=ready, 1=math, 2=puzzle, 3=typing, 4=results
  let timerInterval = null;
  let remainingSeconds = 0;

  // Session State
  let sessionData = {
    mathSolves: 0,
    mathTotal: 0,
    puzzleData: null,
    puzzleScore: 0,
    puzzleStatus: 'unsolved',
    puzzleElapsed: 0,
    typingSnippet: null,
    typingWpm: 0,
    typingAccuracy: 100,
    compositeScore: 0,
  };

  // Stage 1: Math Generator
  let curMathProblem = { a: 0, b: 0, op: '*', ans: 0 };

  function generateMathProblem() {
    const ops = ['*', '+', '-', '/'];
    const op = ops[Math.floor(Math.random() * ops.length)];
    let a = 0, b = 0, ans = 0;

    if (op === '*') {
      a = Math.floor(Math.random() * 11) + 2; // 2..12
      b = Math.floor(Math.random() * 99) + 2; // 2..100
      ans = a * b;
    } else if (op === '/') {
      b = Math.floor(Math.random() * 11) + 2; // 2..12
      ans = Math.floor(Math.random() * 99) + 2; // 2..100
      a = b * ans;
    } else if (op === '+') {
      a = Math.floor(Math.random() * 99) + 2;
      b = Math.floor(Math.random() * 99) + 2;
      ans = a + b;
    } else {
      // '-'
      ans = Math.floor(Math.random() * 99) + 2;
      b = Math.floor(Math.random() * 99) + 2;
      a = ans + b;
    }

    curMathProblem = { a, b, op, ans };
    const opSymbol = op === '*' ? '×' : (op === '/' ? '÷' : op);
    const eqEl = document.getElementById('gMathEquation');
    if (eqEl) {
      eqEl.textContent = `${a} ${opSymbol} ${b} = ?`;
    }
    const input = document.getElementById('gMathInput');
    if (input) {
      input.value = '';
      input.focus();
    }
  }

  function handleMathInput() {
    const input = document.getElementById('gMathInput');
    if (!input) return;
    const val = parseInt(input.value.trim(), 10);
    if (!isNaN(val) && val === curMathProblem.ans) {
      sessionData.mathSolves++;
      sessionData.mathTotal++;
      const solvesEl = document.getElementById('gStage1Solves');
      if (solvesEl) solvesEl.textContent = sessionData.mathSolves;
      generateMathProblem();
    }
  }

  // Stage 2: Puzzle Logic
  function loadGauntletPuzzle() {
    const fallback = {
      title: 'Optimal Coin Tossing',
      source: 'Green Book',
      question: 'You toss a fair coin until you get two consecutive Heads. What is the expected number of tosses?',
      hint: 'Let E be the expected tosses. Set up the conditional expectation after the first toss.',
      solution: 'Let E be expected tosses. If first toss is T (prob 1/2), expected tosses is 1 + E. If first two tosses are HT (prob 1/4), expected is 2 + E. If HH (prob 1/4), expected is 2. Thus E = 1/2(1+E) + 1/4(2+E) + 1/4(2) = 1/2 + E/2 + 1/2 + E/4 + 1/2 = 3/2 + 3/4 E. (1/4) E = 6/4 => E = 6.'
    };

    fetch('/api/puzzles/random')
      .then(r => r.json())
      .then(data => {
        const p = (data && data.puzzle) ? data.puzzle : fallback;
        sessionData.puzzleData = p;
        renderGauntletPuzzle(p);
      })
      .catch(() => {
        sessionData.puzzleData = fallback;
        renderGauntletPuzzle(fallback);
      });
  }

  function renderGauntletPuzzle(p) {
    const srcEl = document.getElementById('gPuzzleSource');
    const titleEl = document.getElementById('gPuzzleTitle');
    const qEl = document.getElementById('gPuzzleQuestion');
    const hintEl = document.getElementById('gPuzzleHint');
    const solEl = document.getElementById('gPuzzleSolution');
    const solTextEl = document.getElementById('gPuzzleSolutionText');
    const hintBtn = document.getElementById('gPuzzleHintBtn');
    const revealBtn = document.getElementById('gPuzzleRevealBtn');

    if (srcEl) srcEl.textContent = p.source || 'Quant Interview';
    if (titleEl) titleEl.textContent = p.title || 'Probability Question';
    if (qEl) qEl.innerHTML = p.question || '';
    if (hintEl) {
      hintEl.innerHTML = `<strong>Hint:</strong> ${p.hint || 'Think conditionally about the first step.'}`;
      hintEl.style.display = 'none';
    }
    if (solEl) solEl.style.display = 'none';
    if (solTextEl) solTextEl.innerHTML = p.solution || '';
    if (hintBtn) hintBtn.style.display = p.hint ? 'inline-block' : 'none';
    if (revealBtn) revealBtn.style.display = 'inline-block';

    if (window.dom && typeof window.dom.renderMath === 'function') {
      if (qEl) window.dom.renderMath(qEl);
      if (solTextEl) window.dom.renderMath(solTextEl);
    }
  }

  function revealGauntletPuzzleHint() {
    const hintEl = document.getElementById('gPuzzleHint');
    if (hintEl) hintEl.style.display = 'block';
  }

  function revealGauntletPuzzleSolution() {
    const solEl = document.getElementById('gPuzzleSolution');
    if (solEl) solEl.style.display = 'flex';
  }

  function rateGauntletPuzzle(score) {
    sessionData.puzzleScore = score;
    sessionData.puzzleStatus = score === 200 ? 'Solved' : (score === 100 ? 'Partial' : 'Missed');
    clearInterval(timerInterval);
    transitionToStage(3);
  }

  // Stage 3: Typing Sprint
  const FALLBACK_CODE_SNIPPETS = [
    `template <typename T>
void quicksort(std::vector<T>& arr, int low, int high) {
    if (low < high) {
        int pi = partition(arr, low, high);
        quicksort(arr, low, pi - 1);
        quicksort(arr, pi + 1, high);
    }
}`,
    `def binary_search(nums: list[int], target: int) -> int:
    low, high = 0, len(nums) - 1
    while low <= high:
        mid = (low + high) // 2
        if nums[mid] == target:
            return mid
        elif nums[mid] < target:
            low = mid + 1
        else:
            high = mid - 1
    return -1`
  ];

  let typingSnippetText = '';
  let typingStartTime = 0;

  function loadGauntletTyping() {
    fetch('/api/typing?category=cpp')
      .then(r => r.json())
      .then(data => {
        let code = '';
        if (data && data.snippets && data.snippets.length > 0) {
          const rand = data.snippets[Math.floor(Math.random() * data.snippets.length)];
          code = rand.code || '';
        }
        if (!code || code.length < 40) {
          code = FALLBACK_CODE_SNIPPETS[Math.floor(Math.random() * FALLBACK_CODE_SNIPPETS.length)];
        }
        initTypingStage(code);
      })
      .catch(() => {
        initTypingStage(FALLBACK_CODE_SNIPPETS[0]);
      });
  }

  function initTypingStage(code) {
    typingSnippetText = code.trim();
    const targetEl = document.getElementById('gTypingTarget');
    const inputEl = document.getElementById('gTypingInput');
    if (targetEl) targetEl.textContent = typingSnippetText;
    if (inputEl) {
      inputEl.value = '';
      inputEl.focus();
    }
    typingStartTime = Date.now();
  }

  function handleTypingInput() {
    const inputEl = document.getElementById('gTypingInput');
    if (!inputEl) return;
    const typed = inputEl.value;
    const elapsedMins = (Date.now() - typingStartTime) / 60000.0;
    if (elapsedMins > 0) {
      const words = typed.length / 5.0;
      const wpm = Math.round(words / elapsedMins);
      sessionData.typingWpm = wpm;
      const liveWpmEl = document.getElementById('gTypingLiveWpm');
      if (liveWpmEl) liveWpmEl.textContent = wpm;
    }

    // Finished entire snippet early
    if (typed.trim() === typingSnippetText.trim()) {
      clearInterval(timerInterval);
      transitionToStage(4);
    }
  }

  // Storage / PB
  function loadPb() {
    if (window.storage && typeof window.storage.get === 'function') {
      const stats = window.storage.get('gauntlet_stats', {});
      return (stats && stats.pb) ? stats.pb : 0;
    }
    try {
      const stats = JSON.parse(localStorage.getItem(GAUNTLET_STORAGE_KEY) || '{}');
      return stats.pb || 0;
    } catch (e) {
      return 0;
    }
  }

  function savePb(score) {
    const oldPb = loadPb();
    const newPb = Math.max(oldPb, score);
    const payload = { pb: newPb, lastPlayed: new Date().toISOString() };
    if (window.storage && typeof window.storage.set === 'function') {
      window.storage.set('gauntlet_stats', payload);
    } else {
      try {
        localStorage.setItem(GAUNTLET_STORAGE_KEY, JSON.stringify(payload));
      } catch (e) {}
    }
    updatePbDisplay(newPb);
    return score > oldPb;
  }

  function updatePbDisplay(pb) {
    const el = document.getElementById('gauntletPbDisplay');
    if (el) el.textContent = `PB: ${pb} pts`;
  }

  // Transitions & Screen Switching
  function transitionToStage(stage) {
    currentStage = stage;
    clearInterval(timerInterval);

    const screens = [
      'gauntletScreenReady',
      'gauntletScreenStage1',
      'gauntletScreenStage2',
      'gauntletScreenStage3',
      'gauntletScreenResults',
    ];

    screens.forEach((id, idx) => {
      const el = document.getElementById(id);
      if (el) el.style.display = idx === stage ? 'block' : 'none';
    });

    // Update Stage Tracker
    for (let i = 1; i <= 4; i++) {
      const stepEl = document.getElementById(`gStep${i}`);
      if (stepEl) {
        stepEl.classList.toggle('active', i === stage);
        stepEl.classList.toggle('done', i < stage);
      }
    }

    if (stage === 1) {
      // Stage 1: Math 60s
      remainingSeconds = 60;
      sessionData.mathSolves = 0;
      updateStageClock('gStage1Clock', remainingSeconds);
      generateMathProblem();
      timerInterval = setInterval(() => {
        remainingSeconds--;
        updateStageClock('gStage1Clock', remainingSeconds);
        if (remainingSeconds <= 0) {
          clearInterval(timerInterval);
          transitionToStage(2);
        }
      }, 1000);
    } else if (stage === 2) {
      // Stage 2: Puzzle 180s
      remainingSeconds = 180;
      updateStageClock('gStage2Clock', remainingSeconds);
      loadGauntletPuzzle();
      timerInterval = setInterval(() => {
        remainingSeconds--;
        updateStageClock('gStage2Clock', remainingSeconds);
        if (remainingSeconds <= 0) {
          clearInterval(timerInterval);
          rateGauntletPuzzle(0); // Timeout
        }
      }, 1000);
    } else if (stage === 3) {
      // Stage 3: Typing 60s
      remainingSeconds = 60;
      updateStageClock('gStage3Clock', remainingSeconds);
      loadGauntletTyping();
      timerInterval = setInterval(() => {
        remainingSeconds--;
        updateStageClock('gStage3Clock', remainingSeconds);
        if (remainingSeconds <= 0) {
          clearInterval(timerInterval);
          transitionToStage(4);
        }
      }, 1000);
    } else if (stage === 4) {
      // Stage 4: Results
      renderResults();
    }
  }

  function updateStageClock(elementId, seconds) {
    const el = document.getElementById(elementId);
    if (el) el.textContent = `${seconds}s`;
  }

  function renderResults() {
    const mathPts = sessionData.mathSolves * 10;
    const puzzlePts = sessionData.puzzleScore;
    const typingPts = Math.round(sessionData.typingWpm * 3);
    const totalScore = mathPts + puzzlePts + typingPts;
    sessionData.compositeScore = totalScore;

    const isNewPb = savePb(totalScore);

    const compEl = document.getElementById('gResultCompositeScore');
    const pbTag = document.getElementById('gResultPbTag');
    const tierBadge = document.getElementById('gResultTierBadge');

    if (compEl) compEl.textContent = totalScore;
    if (pbTag) pbTag.style.display = isNewPb ? 'block' : 'none';

    if (tierBadge) {
      let tier = 'C-TIER';
      if (totalScore >= 800) tier = 'QUANT GOD';
      else if (totalScore >= 600) tier = 'S-TIER';
      else if (totalScore >= 450) tier = 'A-TIER';
      else if (totalScore >= 300) tier = 'B-TIER';
      tierBadge.textContent = tier;
    }

    const resMathEl = document.getElementById('gResMathSolves');
    const resMathPtsEl = document.getElementById('gResMathPts');
    if (resMathEl) resMathEl.textContent = `${sessionData.mathSolves} Solves`;
    if (resMathPtsEl) resMathPtsEl.textContent = `+${mathPts} pts`;

    const resPuzEl = document.getElementById('gResPuzzleResult');
    const resPuzPtsEl = document.getElementById('gResPuzzlePts');
    if (resPuzEl) resPuzEl.textContent = sessionData.puzzleStatus;
    if (resPuzPtsEl) resPuzPtsEl.textContent = `+${puzzlePts} pts`;

    const resTypeEl = document.getElementById('gResTypingWpm');
    const resTypePtsEl = document.getElementById('gResTypingPts');
    if (resTypeEl) resTypeEl.textContent = `${sessionData.typingWpm} WPM`;
    if (resTypePtsEl) resTypePtsEl.textContent = `+${typingPts} pts`;
  }

  function startGauntlet() {
    transitionToStage(1);
  }

  function restartGauntlet() {
    transitionToStage(0);
  }

  function copyGauntletShareString() {
    const dateStr = new Date().toISOString().split('T')[0];
    const tier = document.getElementById('gResultTierBadge')?.textContent || 'A-TIER';
    const total = sessionData.compositeScore;
    const card = [
      `⚔️ OmniDash Interview Gauntlet [${dateStr}]`,
      `Score: ${total} PTS (${tier})`,
      `• Math: ${sessionData.mathSolves} solves (+${sessionData.mathSolves * 10} pts)`,
      `• Puzzle: ${sessionData.puzzleStatus} (+${sessionData.puzzleScore} pts)`,
      `• Typing: ${sessionData.typingWpm} WPM (+${Math.round(sessionData.typingWpm * 3)} pts)`,
    ].join('\n');

    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(card).then(() => {
        const btn = document.getElementById('gCopyShareBtn');
        if (btn) {
          const old = btn.textContent;
          btn.textContent = 'Copied to Clipboard!';
          setTimeout(() => { btn.textContent = old; }, 1500);
        }
      });
    }
  }

  // Keybindings integration via window.keyRegistry
  function initKeyboardGating() {
    if (window.keyRegistry && typeof window.keyRegistry.register === 'function') {
      window.keyRegistry.register({
        keys: ['space', 'enter'],
        priority: 50,
        scope: 'arena-gauntlet',
        when: () => {
          const gView = document.getElementById('gauntlet-view');
          return gView && gView.classList.contains('active');
        },
        handler: () => {
          if (currentStage === 0) {
            startGauntlet();
            return false;
          } else if (currentStage === 4) {
            restartGauntlet();
            return false;
          }
          return true; // Let input handle typing/math
        },
        description: 'Start or restart Gauntlet',
        category: 'Arena',
      });
    }

    // Input handlers
    const mathInput = document.getElementById('gMathInput');
    if (mathInput) {
      mathInput.addEventListener('input', handleMathInput);
    }

    const typeInput = document.getElementById('gTypingInput');
    if (typeInput) {
      typeInput.addEventListener('input', handleTypingInput);
    }
  }

  // Init
  document.addEventListener('DOMContentLoaded', () => {
    updatePbDisplay(loadPb());
    initKeyboardGating();
  });

  window.startGauntlet = startGauntlet;
  window.restartGauntlet = restartGauntlet;
  window.revealGauntletPuzzleHint = revealGauntletPuzzleHint;
  window.revealGauntletPuzzleSolution = revealGauntletPuzzleSolution;
  window.rateGauntletPuzzle = rateGauntletPuzzle;
  window.copyGauntletShareString = copyGauntletShareString;
})();
