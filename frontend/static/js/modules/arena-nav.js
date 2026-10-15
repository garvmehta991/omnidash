// --- Navigation Tabs (Timer, Mental Math, Typing, Puzzles) ---
    const tabBtns = document.querySelectorAll('.arena-tab-btn');
    const views = document.querySelectorAll('.arena-view');

    function switchArenaTab(targetId) {
      if (!targetId) return;
      if (!targetId.endsWith('-view')) {
        targetId = `${targetId}-view`;
      }
      tabBtns.forEach(b => {
        b.classList.toggle('active', b.dataset.target === targetId);
      });
      views.forEach(v => {
        v.classList.toggle('active', v.id === targetId);
      });

      // Update URL hash without scroll
      const cleanName = targetId.replace('-view', '');
      history.replaceState(null, '', '#' + cleanName);

      // Update corner reference link anchor to jump to relevant documentation
      const refLink = document.getElementById('arenaRefLink');
      if (refLink) {
        if (targetId === 'timer-view') {
          refLink.href = '/reference#focus-protocols';
          refLink.title = 'Timer Protocols & Shortcuts';
        } else if (targetId === 'zetamac-view') {
          refLink.href = '/reference#score-standards';
          refLink.title = 'Mental Math Standards & Tricks';
        } else if (targetId === 'typing-view') {
          refLink.href = '/reference#typing-benchmarks';
          refLink.title = 'Typing Benchmarks & Algorithms';
        } else if (targetId === 'puzzles-view') {
          refLink.href = '/reference#keyboard-shortcuts';
          refLink.title = 'Puzzles Shortcuts & Navigation';
        } else if (targetId === 'gauntlet-view') {
          refLink.href = '/reference#score-standards';
          refLink.title = 'Interview Gauntlet Standards';
        }
      }

      // Autofocus view specific inputs
      if (targetId === 'zetamac-view') {
        const input = document.getElementById('zmAnswerInput');
        if (input && document.getElementById('zmGameScreen').style.display !== 'none') {
          input.focus();
        }
      } else if (targetId === 'typing-view') {
        const tInput = document.getElementById('typeHiddenInput');
        if (tInput) tInput.focus();
      } else if (targetId === 'puzzles-view') {
        if (typeof allPuzzles !== 'undefined' && allPuzzles.length === 0) {
          if (typeof fetchPuzzles === 'function') fetchPuzzles();
        } else {
          const elQ = document.getElementById('cardQuestion');
          const elHintBox = document.getElementById('cardHintBox');
          if (elQ && typeof renderMathOnElement === 'function') renderMathOnElement(elQ);
          if (elHintBox && elHintBox.style.display !== 'none' && typeof renderMathOnElement === 'function') renderMathOnElement(elHintBox);
        }
      }

      if (window.GlobalTimer && typeof window.GlobalTimer.updateNavTimer === 'function') {
        window.GlobalTimer.updateNavTimer();
      }
    }

    tabBtns.forEach(btn => {
      btn.addEventListener('click', () => {
        switchArenaTab(btn.dataset.target);
      });
    });

    // Check initial hash and dynamic hash changes
    function handleArenaHash() {
      const h = window.location.hash.toLowerCase();
      if (h === '#zetamac' || h === '#math') {
        switchArenaTab('zetamac-view');
      } else if (h === '#typing' || h === '#keyboard') {
        switchArenaTab('typing-view');
      } else if (h === '#puzzles' || h === '#quant' || h === '#puzzle') {
        switchArenaTab('puzzles-view');
      } else if (h === '#gauntlet' || h === '#interview') {
        switchArenaTab('gauntlet-view');
      } else if (h === '#timer' || h === '#focus') {
        switchArenaTab('timer-view');
      }
    }

    handleArenaHash();
    window.addEventListener('hashchange', handleArenaHash);
    window.addEventListener('popstate', handleArenaHash);
    window.addEventListener('pageshow', handleArenaHash);