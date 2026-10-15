// --- Minimalist Zen Focus Mode: Strictly the number and nothing else ---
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
        prevActiveTabTarget = null;
        const hiddenInput = document.getElementById('typeHiddenInput');
        if (hiddenInput) hiddenInput.focus();
      } else if (target !== 'timer-view') {
        prevActiveTabTarget = target;
        const tabTimer = document.getElementById('tabBtnTimer');
        if (tabTimer) tabTimer.click();
      } else {
        prevActiveTabTarget = null;
      }
    }

    function exitZenMode() {
      isZenMode = false;
      document.body.classList.remove('zen-mode-active');
      document.body.classList.remove('zen-typing-active');
      if (zenFloatingExit) zenFloatingExit.style.display = 'none';
      if (zenBtn) zenBtn.classList.remove('active');

      // Restore previous tab if switched
      if (prevActiveTabTarget) {
        const prevBtn = document.querySelector(`.arena-tab-btn[data-target="${prevActiveTabTarget}"]`);
        if (prevBtn) prevBtn.click();
        prevActiveTabTarget = null;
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
          exitZenMode();
        }
      });
    }

    // Global Keydown Listeners for Zen & Results
    window.addEventListener('keydown', (e) => {
      // Escape key exits Zen Mode or Modals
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

      // 'z' or 'Z' toggles Zen mode if not typing in text fields
      if ((e.key === 'z' || e.key === 'Z') && !['INPUT', 'TEXTAREA'].includes(document.activeElement.tagName)) {
        e.preventDefault();
        toggleZenMode();
        return;
      }

      // If Typing Completion Results modal is open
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

      // If Zetamac Result Screen is visible, Space or Enter restarts drill
      const zmResult = document.getElementById('zmResultScreen');
      if (zmResult && zmResult.style.display !== 'none') {
        if (e.key === 'Enter' || e.code === 'Space') {
          e.preventDefault();
          if (typeof startZetamacGame === 'function') startZetamacGame();
          return;
        }
      }

      // If Puzzles tab is active and not focused on input/select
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