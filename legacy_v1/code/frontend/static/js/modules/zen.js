// --- Minimalist Zen Focus Mode: Strictly the number and nothing else ---
(function () {
    let isZenMode = false;
    const zenBtn = document.getElementById('zenModeToggleBtn');
    const zenFloatingExit = document.getElementById('zenExitFloatingBtn');
    let prevActiveTabTarget = null;

    function toggleZenMode() {
      if (isZenMode) exitZenMode();
      else enterZenMode();
    }

    function enterZenMode() {
      isZenMode = true;
      document.body.classList.add('zen-mode-active');
      if (zenFloatingExit) zenFloatingExit.style.display = 'none'; // Only the number/focus area and nothing else
      if (zenBtn) zenBtn.classList.add('active');

      const activeTab = document.querySelector('.arena-tab-btn.active');
      const target = activeTab ? activeTab.dataset.target : 'timer-view';
      if (target === 'typing-view') {
        document.body.classList.add('zen-typing-active');
        if (typeof window.focusTypeInput === 'function') {
          window.focusTypeInput();
        } else {
          const hiddenInput = document.getElementById('typeHiddenInput');
          if (hiddenInput) hiddenInput.focus();
        }
      } else if (target === 'zetamac-view') {
        document.body.classList.add('zen-math');
        if (typeof window.startZetamacGame === 'function' && (!window.isZetamacActive || !window.isZetamacActive())) {
          window.startZetamacGame();
        }
        const zmInput = document.getElementById('zmAnswerInput');
        if (zmInput) zmInput.focus();
      } else if (target === 'puzzles-view') {
        document.body.classList.add('zen-puzzles');
      } else {
        document.body.classList.add('zen-timer');
      }
    }

    function exitZenMode() {
      isZenMode = false;
      document.body.classList.remove('zen-mode-active', 'zen-typing-active', 'zen-math', 'zen-puzzles', 'zen-timer');
      if (zenFloatingExit) zenFloatingExit.style.display = 'none';
      if (zenBtn) zenBtn.classList.remove('active');
      if (typeof window.markTypingInactive === 'function') {
        window.markTypingInactive();
      }
      if (typeof window.setTypingFocusState === 'function') {
        window.setTypingFocusState(window.isTypingFocused || false);
      }
    }

    if (zenBtn) zenBtn.addEventListener('click', toggleZenMode);
    if (zenFloatingExit) zenFloatingExit.addEventListener('click', exitZenMode);

    // Clicking anywhere on the screen (background) in Zen Mode exits Zen Mode
    const arenaContainer = document.getElementById('arenaContainer');
    if (arenaContainer) {
      arenaContainer.addEventListener('click', (e) => {
        if (isZenMode) {
          if (e.target.closest('#timerDisplay')) return; // Number click toggles start/pause
          if (e.target.closest('#typingCard')) return; // Typing card interaction
          if (e.target.closest('#zmProblemCard') || e.target.closest('#zmAnswerInput') || e.target.closest('#zmGameScreen') || e.target.closest('.zm-equation-card')) return;
          if (e.target.closest('#puzzleCardContainer') || e.target.closest('.quant-puzzle-card')) return;
          exitZenMode();
        }
      });
    }

    // Global Keydown Listeners for Zen & Results
    if (window.keyRegistry) {
      // Escape key exits Zen Mode or History Modal
      window.keyRegistry.register({
        combo: 'escape',
        scope: 'zen',
        priority: 90,
        handler: () => {
          if (isZenMode) {
            exitZenMode();
            return true;
          }
          const hModal = document.getElementById('zmHistoryModal');
          if (hModal && hModal.style.display !== 'none') {
            hModal.style.display = 'none';
            return true;
          }
          return false;
        }
      });

      // 'z' toggles Zen mode
      window.keyRegistry.register({
        combo: 'z',
        scope: 'arena',
        priority: 25,
        category: 'Focus Timer & Utilities',
        description: 'Toggle Minimalist Zen Mode',
        displayKey: 'Z',
        when: () => !['INPUT', 'TEXTAREA'].includes(document.activeElement.tagName),
        handler: () => {
          toggleZenMode();
          return true;
        }
      });

      // Typing Completion Results modal shortcuts
      window.keyRegistry.register({
        keys: ['enter', 'tab'],
        scope: 'modal',
        priority: 95,
        when: () => {
          const resultsModal = document.getElementById('typingResultsModal');
          return resultsModal && resultsModal.style.display !== 'none';
        },
        handler: (e) => {
          if (e.key === 'Enter') {
            if (typeof nextSnippet === 'function') nextSnippet();
          } else if (e.key === 'Tab') {
            if (typeof loadSnippet === 'function') loadSnippet();
          }
          return true;
        }
      });

      // Puzzles Navigation Shortcuts
      window.keyRegistry.register({
        keys: ['arrowright', 'arrowleft', 'space'],
        scope: 'arena-puzzles',
        priority: 30,
        category: 'Arena & Practice',
        description: 'Puzzles Prev / Next / Shuffle',
        displayKey: '← / → / Space',
        when: () => {
          const activeTab = document.querySelector('.arena-tab-btn.active');
          return (
            activeTab &&
            activeTab.dataset.target === 'puzzles-view' &&
            !['INPUT', 'SELECT', 'TEXTAREA'].includes(document.activeElement.tagName)
          );
        },
        handler: (e) => {
          if (e.key === 'ArrowRight') {
            if (typeof nextPuzzle === 'function') nextPuzzle();
          } else if (e.key === 'ArrowLeft') {
            if (typeof prevPuzzle === 'function') prevPuzzle();
          } else if (e.code === 'Space' || e.key === ' ') {
            if (typeof shufflePuzzle === 'function') shufflePuzzle();
          }
          return true;
        }
      });
    } else {
      window.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') {
          if (isZenMode) {
            exitZenMode();
            return;
          }
          const hModal = document.getElementById('zmHistoryModal');
          if (hModal && hModal.style.display !== 'none') {
            hModal.style.display = 'none';
            return;
          }
        }

        if ((e.key === 'z' || e.key === 'Z') && !['INPUT', 'TEXTAREA'].includes(document.activeElement.tagName)) {
          e.preventDefault();
          toggleZenMode();
          return;
        }

        const resultsModal = document.getElementById('typingResultsModal');
        if (resultsModal && resultsModal.style.display !== 'none') {
          if (e.key === 'Enter') {
            e.preventDefault();
            if (typeof nextSnippet === 'function') nextSnippet();
            return;
          } else if (e.key === 'Tab') {
            e.preventDefault();
            if (typeof loadSnippet === 'function') loadSnippet();
            return;
          }
        }

        const activeTab = document.querySelector('.arena-tab-btn.active');
        if (activeTab && activeTab.dataset.target === 'puzzles-view') {
          if (!['INPUT', 'SELECT', 'TEXTAREA'].includes(document.activeElement.tagName)) {
            if (e.key === 'ArrowRight') {
              e.preventDefault();
              if (typeof nextPuzzle === 'function') nextPuzzle();
              return;
            } else if (e.key === 'ArrowLeft') {
              e.preventDefault();
              if (typeof prevPuzzle === 'function') prevPuzzle();
              return;
            } else if (e.code === 'Space' || e.key === ' ') {
              e.preventDefault();
              if (typeof shufflePuzzle === 'function') shufflePuzzle();
              return;
            }
          }
        }
      });
    }

    window.toggleZenMode = toggleZenMode;
    window.enterZenMode = enterZenMode;
    window.exitZenMode = exitZenMode;
  })();