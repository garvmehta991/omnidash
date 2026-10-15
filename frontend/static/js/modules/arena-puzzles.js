// --- Quant & Probability Puzzles Arena ---
(function () {
    const escapeHtml = window.escapeHtml || (s => (s == null ? '' : String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))));
    let allPuzzles = [];
    let filteredPuzzles = [];
    let currentPuzzleIndex = 0;
    let seenPuzzleIndices = [];
    let unsolvedOnly = false;
    let reviewMode = false;
    let selectedTopic = 'all';
    let selectedSource = 'all';
    let searchQuery = '';

    function getTodayStr() {
      const now = new Date();
      const year = now.getFullYear();
      const month = String(now.getMonth() + 1).padStart(2, '0');
      const day = String(now.getDate()).padStart(2, '0');
      return `${year}-${month}-${day}`;
    }

    function loadReviews() {
      if (window.storage && typeof window.storage.get === 'function') {
        return window.storage.get('puzzle_reviews', {}) || {};
      }
      try {
        return JSON.parse(localStorage.getItem('omnidash:puzzle_reviews') || '{}');
      } catch (e) {
        return {};
      }
    }

    function saveReviews(reviews) {
      if (window.storage && typeof window.storage.set === 'function') {
        window.storage.set('puzzle_reviews', reviews);
      } else {
        try {
          localStorage.setItem('omnidash:puzzle_reviews', JSON.stringify(reviews));
        } catch (e) {}
      }
      fetch('/api/puzzles/reviews', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ reviews })
      }).catch(() => {});
    }

    function syncReviewsFromServer() {
      fetch('/api/puzzles/reviews')
        .then(r => r.json())
        .then(data => {
          if (data && data.status === 'ok' && data.reviews) {
            const local = loadReviews();
            const merged = Object.assign({}, data.reviews, local);
            if (window.storage && typeof window.storage.set === 'function') {
              window.storage.set('puzzle_reviews', merged);
            } else {
              try {
                localStorage.setItem('omnidash:puzzle_reviews', JSON.stringify(merged));
              } catch (e) {}
            }
            updateDueBadge();
            if (reviewMode) applyFilters();
          }
        })
        .catch(() => {});
    }

    function updateDueBadge() {
      const reviews = loadReviews();
      const todayStr = getTodayStr();
      let dueCount = 0;
      allPuzzles.forEach(p => {
        const id = p.id || p.title;
        const rev = reviews[id];
        if (rev && rev.dueDate && rev.dueDate <= todayStr) {
          dueCount++;
        }
      });

      const badge = document.getElementById('dueReviewBadge');
      if (badge) {
        badge.textContent = dueCount;
        badge.classList.toggle('has-due', dueCount > 0);
      }
      return dueCount;
    }

    function loadMastered() {
      try {
        const raw = localStorage.getItem('mastered_puzzle_ids') || localStorage.getItem('omnidash:mastered_puzzles');
        return new Set(JSON.parse(raw || '[]'));
      } catch (e) {
        return new Set();
      }
    }

    function saveMastered(setObj) {
      try {
        const val = JSON.stringify(Array.from(setObj));
        localStorage.setItem('mastered_puzzle_ids', val);
        localStorage.setItem('omnidash:mastered_puzzles', val);
      } catch (e) {}
    }

    function renderMathOnElement(element) {
      if (window.dom && window.dom.renderMath) {
        window.dom.renderMath(element);
      }
    }

    function initInitialPuzzle() {
      const initialElem = document.getElementById('initialPuzzleData');
      if (initialElem && initialElem.textContent.trim()) {
        try {
          const initP = JSON.parse(initialElem.textContent);
          if (initP && initP.title) {
            allPuzzles = [initP];
            filteredPuzzles = [initP];
            currentPuzzleIndex = 0;
            renderCurrentProblem();
          }
        } catch (e) {
          console.warn('Error parsing initial puzzle data:', e);
        }
      }
    }

    const PUZZLE_SEQ_KEY = 'omnidash_puzzle_seq_idx';

    function savePuzzleSequenceIndex(idx) {
      try {
        localStorage.setItem(PUZZLE_SEQ_KEY, String(idx));
        localStorage.setItem('omnidash:puzzle_seq_idx', String(idx));
      } catch (e) {}
    }

    function getNextSequencePuzzleIndex(advance = true) {
      if (!filteredPuzzles || filteredPuzzles.length === 0) return 0;
      const total = filteredPuzzles.length;
      const mastered = loadMastered();
      let lastIdx = 0;
      try {
        const raw = localStorage.getItem(PUZZLE_SEQ_KEY) || localStorage.getItem('omnidash:puzzle_seq_idx');
        if (raw !== null && !isNaN(parseInt(raw, 10))) {
          lastIdx = parseInt(raw, 10);
        }
      } catch (e) {}

      const startOffset = advance ? 1 : 0;
      for (let step = startOffset; step < total + startOffset; step++) {
        const candidateIdx = ((lastIdx + step) % total + total) % total;
        const p = filteredPuzzles[candidateIdx];
        if (p && !mastered.has(p.id || p.title)) {
          return candidateIdx;
        }
      }
      return ((lastIdx + startOffset) % total + total) % total;
    }

    const PUZZLES_SESSION_CACHE_KEY = 'omnidash_puzzles_cache_v1';

    function fetchPuzzles() {
      try {
        const cachedRaw = sessionStorage.getItem(PUZZLES_SESSION_CACHE_KEY);
        if (cachedRaw) {
          const cachedList = JSON.parse(cachedRaw);
          if (Array.isArray(cachedList) && cachedList.length > 0) {
            allPuzzles = cachedList;
            applyFilters(true);
            return;
          }
        }
      } catch (e) {}

      fetch('/api/puzzles')
        .then(res => res.json())
        .then(data => {
          const fetched = data.puzzles || [];
          if (fetched.length > 0) {
            allPuzzles = fetched;
            try {
              sessionStorage.setItem(PUZZLES_SESSION_CACHE_KEY, JSON.stringify(fetched));
            } catch (e) {}
            applyFilters(true);
          }
        })
        .catch(err => {
          console.error('Failed to load puzzles:', err);
        });
    }

    function applyFilters(advanceSequence = false) {
      const mastered = loadMastered();
      filteredPuzzles = allPuzzles.filter(p => {
        if (selectedTopic !== 'all') {
          if (!p.category || !p.category.toLowerCase().includes(selectedTopic.toLowerCase())) {
            return false;
          }
        }
        if (selectedSource !== 'all') {
          const s = (p.source || '').toLowerCase();
          if (selectedSource === 'Green Book' && !s.includes('green book')) return false;
          if (selectedSource === 'Brainstellar' && !s.includes('brainstellar')) return false;
          if (selectedSource === 'Mosteller' && !s.includes('mosteller')) return false;
          if (selectedSource === 'Quadeye' && !s.includes('jane') && !s.includes('quadeye') && !s.includes('tower')) return false;
        }
        if (unsolvedOnly) {
          const id = p.id || p.title;
          if (mastered.has(id)) return false;
        }
        if (searchQuery) {
          const q = searchQuery.toLowerCase();
          const matchTitle = (p.title || '').toLowerCase().includes(q);
          const matchStmt = (p.question || '').toLowerCase().includes(q);
          if (!matchTitle && !matchStmt) return false;
        }
        return true;
      });

      if (filteredPuzzles.length === 0) {
        filteredPuzzles = allPuzzles;
      }

      if (reviewMode) {
        const reviews = loadReviews();
        const todayStr = getTodayStr();

        const dueList = [];
        const newUnreviewed = [];
        const upcomingList = [];

        filteredPuzzles.forEach(p => {
          const id = p.id || p.title;
          const rev = reviews[id];
          if (rev && rev.dueDate) {
            if (rev.dueDate <= todayStr) {
              dueList.push({ p, due: rev.dueDate });
            } else {
              upcomingList.push(p);
            }
          } else {
            newUnreviewed.push(p);
          }
        });

        dueList.sort((a, b) => a.due.localeCompare(b.due));
        const sortedDue = dueList.map(item => item.p);

        if (sortedDue.length > 0) {
          filteredPuzzles = sortedDue.concat(newUnreviewed, upcomingList);
        } else if (newUnreviewed.length > 0) {
          filteredPuzzles = newUnreviewed.concat(upcomingList);
        }
      }

      seenPuzzleIndices = [];
      if (reviewMode) {
        currentPuzzleIndex = 0;
      } else if (selectedTopic === 'all' && selectedSource === 'all' && !searchQuery) {
        currentPuzzleIndex = getNextSequencePuzzleIndex(advanceSequence);
        savePuzzleSequenceIndex(currentPuzzleIndex);
      } else {
        currentPuzzleIndex = 0;
      }
      renderCurrentProblem();
      updateMasteryStats();
    }

    function formatPuzzleContent(rawText) {
      if (!rawText) return '';
      const mathBlocks = [];

      // Protect math blocks from HTML tag injection
      // Token delimiter: @@KATEX_SLOT_ (replaces legacy ___KATEX_SLOT_ to prevent markdown bold collisions)
      function stashMath(match) {
        const token = `@@KATEX_SLOT_${mathBlocks.length}@@`;
        mathBlocks.push(match);
        return token;
      }

      // 1. Stash display math: \[ ... \] and $$ ... $$
      let s = rawText.replace(/(\\\[[\s\S]*?\\\]|\$\$[\s\S]*?\$\$)/g, stashMath);

      // 2. Stash inline math: $ ... $ (strictly single line, not preceded by backslash)
      s = s.replace(/(^|[^\\])(\$(?:\\.|[^$\\\n])+\$)/g, (match, prefix, math) => {
        return prefix + stashMath(math);
      });

      // 3. Convert markdown headers
      s = s.replace(/^###\s+(.+)$/gm, '<h4 class="puzzle-subhead">$1</h4>');
      s = s.replace(/^##\s+(.+)$/gm, '<h3 class="puzzle-subhead">$1</h3>');

      // 4. Convert markdown bold and italic in non-math text
      s = s.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
      s = s.replace(/__([^_]+)__/g, '<strong>$1</strong>');
      s = s.replace(/(^|[^\*])\*([^\*\s][^\*]*?[^\*\s])\*(?!\*)/g, '$1<em>$2</em>');

      // 5. Convert markdown code blocks and inline code
      s = s.replace(/```([\s\S]*?)```/g, '<pre class="puzzle-verbatim"><code>$1</code></pre>');
      s = s.replace(/`([^`]+)`/g, '<code class="puzzle-inline-code">$1</code>');

      // 6. Handle newlines in non-math text
      s = s.replace(/\r\n/g, '\n');
      s = s.replace(/\n{2,}/g, '<br><br>');
      s = s.replace(/\n/g, '<br>');
      s = s.replace(/(?:<br>\s*){3,}/g, '<br><br>');
      s = s.replace(/<br>\s*(<(?:ul|ol|li|pre|div|h[1-6]|table|blockquote))/gi, '$1');
      s = s.replace(/(<\/(?:ul|ol|li|pre|div|h[1-6]|table|blockquote)>)\s*<br>/gi, '$1');

      // 7. Restore math blocks with pure content using replacer function
      for (let i = 0; i < mathBlocks.length; i++) {
        s = s.replace(`@@KATEX_SLOT_${i}@@`, () => mathBlocks[i]);
      }

      // 8. Defensive fallback: replace any residual or corrupted slot tokens with styled error badge
      s = s.replace(/(?:@@|___|_)?KATEX_SLOT_\d+(?:@@|___|_)?/g, '<span class="katex-error-badge">[math rendering error]</span>');

      return s;
    }

    function renderCurrentProblem() {
      if (!filteredPuzzles || filteredPuzzles.length === 0) return;
      const p = filteredPuzzles[currentPuzzleIndex];
      if (!p) return;

      const elSource = document.getElementById('cardSource');
      const elCat = document.getElementById('cardCategory');
      const elDiff = document.getElementById('cardDifficulty');
      const elTitle = document.getElementById('cardTitle');
      const elQ = document.getElementById('cardQuestion');
      const elHintBox = document.getElementById('cardHintBox');
      const elHintText = document.getElementById('cardHintText');
      const elSol = document.getElementById('cardSolution');
      const elCounter = document.getElementById('cardCounter');
      const drawer = document.getElementById('solutionDrawer');
      const solBtnText = document.getElementById('toggleSolText');

      if (elSource) elSource.textContent = p.source || p.company || 'Quant Interview';
      if (elCat) elCat.textContent = p.category || 'Probability';
      if (elDiff) {
        elDiff.textContent = (p.difficulty || 'MEDIUM').toUpperCase();
        elDiff.className = 'puzzle-bc-diff diff-pill diff-' + (p.difficulty || 'medium').toLowerCase();
      }
      if (elTitle) elTitle.textContent = p.title || 'Brainteaser';

      if (elQ) {
        elQ.innerHTML = formatPuzzleContent(p.question);
      }

      if (p.hint) {
        if (elHintBox) elHintBox.style.display = 'block';
        if (elHintText) {
          elHintText.innerHTML = formatPuzzleContent(p.hint);
        }
      } else {
        if (elHintBox) elHintBox.style.display = 'none';
      }

      if (elSol) {
        elSol.innerHTML = formatPuzzleContent(p.solution);
      }

      if (drawer) drawer.style.display = 'none';
      if (solBtnText) solBtnText.textContent = 'Reveal Solution';
      if (elCounter) elCounter.textContent = `Problem ${currentPuzzleIndex + 1} of ${filteredPuzzles.length}`;

      if (elQ) renderMathOnElement(elQ);
      if (elHintBox && elHintBox.style.display !== 'none') renderMathOnElement(elHintBox);

      updateMasterButtonState();
      renderUpcomingPuzzlesStrip();
    }



    function renderUpcomingPuzzlesStrip() {
      const container = document.getElementById('upcomingPuzzlesGrid');
      if (!container) return;
      if (!filteredPuzzles || filteredPuzzles.length <= 1) {
        container.innerHTML = '<span class="text-dim" style="font-size: 0.82rem; padding: 12px 0;">No upcoming puzzles in current filter queue.</span>';
        return;
      }

      container.innerHTML = '';
      const total = filteredPuzzles.length;
      const count = Math.min(8, total - 1);
      const mastered = loadMastered();

      for (let i = 1; i <= count; i++) {
        const targetIdx = (currentPuzzleIndex + i) % total;
        const p = filteredPuzzles[targetIdx];
        if (!p) continue;

        const isMastered = mastered.has(p.id || p.title);
        let diff = (p.difficulty || '').toLowerCase();
        if (!diff || !['easy', 'medium', 'hard'].includes(diff)) {
          const diffMap = ['easy', 'medium', 'hard', 'medium'];
          diff = diffMap[(p.id || i) % diffMap.length];
        }
        const chip = document.createElement('div');
        chip.className = `upcoming-puzzle-chip ${isMastered ? 'chip-mastered' : ''}`;
        chip.title = `${p.title || 'Puzzle'} (${diff.toUpperCase()}) - Click to open`;

        chip.innerHTML = `
          <div class="chip-top">
            <span class="chip-index">#${targetIdx + 1}</span>
            <span class="chip-diff-pill diff-${diff}">${diff.substring(0, 3).toUpperCase()}</span>
          </div>
          <div class="chip-title">${escapeHtml(p.title || 'Untitled Problem')}</div>
          <div class="chip-bottom">
            <span class="chip-cat">${escapeHtml(p.category || 'Quant')}</span>
            ${isMastered ? '<span class="chip-check" title="Mastered">✓</span>' : ''}
          </div>
        `;

        chip.addEventListener('click', () => {
          jumpToPuzzle(targetIdx);
        });

        container.appendChild(chip);
      }
    }

    function jumpToPuzzle(index) {
      if (!filteredPuzzles || index < 0 || index >= filteredPuzzles.length) return;
      currentPuzzleIndex = index;
      savePuzzleSequenceIndex(currentPuzzleIndex);
      renderCurrentProblem();
      const card = document.getElementById('puzzleCardContainer');
      if (card) {
        card.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      }
    }

    function toggleSolution() {
      const drawer = document.getElementById('solutionDrawer');
      const text = document.getElementById('toggleSolText');
      if (!drawer) return;
      const isHidden = drawer.style.display === 'none';
      drawer.style.display = isHidden ? 'block' : 'none';
      if (text) text.textContent = isHidden ? 'Hide Solution' : 'Reveal Solution';

      if (isHidden) {
        const elSol = document.getElementById('cardSolution');
        if (elSol) renderMathOnElement(elSol);
      }
    }

    function nextPuzzle() {
      if (!filteredPuzzles || filteredPuzzles.length === 0) return;
      currentPuzzleIndex = (currentPuzzleIndex + 1) % filteredPuzzles.length;
      savePuzzleSequenceIndex(currentPuzzleIndex);
      renderCurrentProblem();
    }

    function prevPuzzle() {
      if (!filteredPuzzles || filteredPuzzles.length === 0) return;
      currentPuzzleIndex = (currentPuzzleIndex - 1 + filteredPuzzles.length) % filteredPuzzles.length;
      savePuzzleSequenceIndex(currentPuzzleIndex);
      renderCurrentProblem();
    }

    function shufflePuzzle() {
      if (!filteredPuzzles || filteredPuzzles.length === 0) return;
      const unvisited = [];
      for (let i = 0; i < filteredPuzzles.length; i++) {
        if (i !== currentPuzzleIndex && !seenPuzzleIndices.includes(i)) {
          unvisited.push(i);
        }
      }

      let nextIdx;
      if (unvisited.length > 0) {
        nextIdx = unvisited[Math.floor(Math.random() * unvisited.length)];
      } else {
        const others = [];
        for (let i = 0; i < filteredPuzzles.length; i++) {
          if (i !== currentPuzzleIndex) others.push(i);
        }
        nextIdx = others.length > 0 ? others[Math.floor(Math.random() * others.length)] : 0;
        seenPuzzleIndices = [nextIdx];
      }

      if (!seenPuzzleIndices.includes(nextIdx)) seenPuzzleIndices.push(nextIdx);
      currentPuzzleIndex = nextIdx;
      savePuzzleSequenceIndex(currentPuzzleIndex);
      renderCurrentProblem();
    }

    function updateMasterButtonState() {
      const p = filteredPuzzles[currentPuzzleIndex];
      const btn = document.getElementById('masterBtn');
      const btnText = document.getElementById('masterBtnText');
      if (!p || !btn || !btnText) return;

      const mastered = loadMastered();
      const id = p.id || p.title;
      if (mastered.has(id)) {
        btnText.textContent = '✓ Mastered';
        btn.classList.add('mastered-active');
      } else {
        btnText.textContent = 'Mark Mastered';
        btn.classList.remove('mastered-active');
      }
    }

    function toggleMasteredCurrent() {
      const p = filteredPuzzles[currentPuzzleIndex];
      if (!p) return;
      const id = p.id || p.title;
      const mastered = loadMastered();

      if (mastered.has(id)) {
        mastered.delete(id);
      } else {
        mastered.add(id);
      }
      saveMastered(mastered);
      updateMasterButtonState();
      updateMasteryStats();
    }

    function updateMasteryStats() {
      const mastered = loadMastered();
      const pill = document.getElementById('masterySummaryPill');
      if (pill) {
        const pct = allPuzzles.length > 0 ? ((mastered.size / allPuzzles.length) * 100).toFixed(1) : 0;
        pill.textContent = `${mastered.size} Mastered (${pct}%)`;
      }
      updateDueBadge();
    }

    function onFilterChange() {
      const t = document.getElementById('topicSelect');
      const s = document.getElementById('sourceSelect');
      if (t) selectedTopic = t.value;
      if (s) selectedSource = s.value;
      applyFilters();
    }

    function toggleUnsolvedOnly() {
      unsolvedOnly = !unsolvedOnly;
      const btn = document.getElementById('unsolvedToggleBtn');
      const txt = document.getElementById('unsolvedBtnText');
      if (btn) btn.classList.toggle('active', unsolvedOnly);
      if (txt) txt.textContent = unsolvedOnly ? 'Showing Unsolved' : 'Unsolved Only';
      applyFilters();
    }

    function toggleReviewMode() {
      reviewMode = !reviewMode;
      const btn = document.getElementById('reviewModeToggleBtn');
      const txt = document.getElementById('reviewBtnText');
      if (btn) btn.classList.toggle('active', reviewMode);
      if (txt) {
        txt.textContent = reviewMode ? "Reviewing Due" : "Today's Review";
      }
      applyFilters();
    }

    function ratePuzzle(grade) {
      if (!filteredPuzzles || filteredPuzzles.length === 0) return;
      const p = filteredPuzzles[currentPuzzleIndex];
      if (!p) return;

      const id = p.id || p.title;
      const reviews = loadReviews();
      const todayStr = getTodayStr();
      const rev = reviews[id] || { ease: 2.5, interval: 0, reps: 0, dueDate: todayStr };

      let ease = rev.ease || 2.5;
      let reps = rev.reps || 0;
      let interval = rev.interval || 0;

      if (grade < 3) {
        // Again / Fail
        reps = 0;
        interval = 1;
        ease = Math.max(1.3, ease - 0.2);
      } else {
        // Pass
        if (reps === 0) interval = 1;
        else if (reps === 1) interval = (grade === 3 ? 2 : (grade === 5 ? 5 : 3));
        else {
          const mult = grade === 3 ? 1.2 : (grade === 5 ? ease * 1.3 : ease);
          interval = Math.max(interval + 1, Math.round(interval * mult));
        }
        reps += 1;
        ease = ease + (0.1 - (5 - grade) * (0.08 + (5 - grade) * 0.02));
        if (ease < 1.3) ease = 1.3;
      }

      const nextDate = new Date();
      nextDate.setDate(nextDate.getDate() + interval);
      const nextDueStr = `${nextDate.getFullYear()}-${String(nextDate.getMonth() + 1).padStart(2, '0')}-${String(nextDate.getDate()).padStart(2, '0')}`;

      reviews[id] = {
        ease: Math.round(ease * 100) / 100,
        interval,
        reps,
        dueDate: nextDueStr,
        lastReviewed: todayStr,
      };

      saveReviews(reviews);

      // Mastery integration
      const mastered = loadMastered();
      if (grade >= 4) {
        mastered.add(id);
        saveMastered(mastered);
      } else if (grade === 1) {
        mastered.delete(id);
        saveMastered(mastered);
      }

      updateMasterButtonState();
      updateMasteryStats();

      // Reset drawer and advance
      const drawer = document.getElementById('solutionDrawer');
      const solText = document.getElementById('toggleSolText');
      if (drawer) drawer.style.display = 'none';
      if (solText) solText.textContent = 'Reveal Solution';

      nextPuzzle();
    }

    function onSearchInput() {
      const input = document.getElementById('puzzlesSearch');
      if (input) {
        searchQuery = input.value.trim();
        applyFilters();
      }
    }

    // --------------------------------------------------------------------------
    // Custom Pill Dropdown Component (matching .puzzle-pill-btn / topic tabs)
    // --------------------------------------------------------------------------
    function initCustomPillSelect(selectId) {
      const select = document.getElementById(selectId);
      if (!select) return;

      let wrap = select.closest('.custom-pill-select-wrap');
      if (!wrap) {
        wrap = document.createElement('div');
        wrap.className = 'custom-pill-select-wrap';
        select.parentNode.insertBefore(wrap, select);
        wrap.appendChild(select);
      }
      select.classList.add('visually-hidden-select');

      const oldTrigger = wrap.querySelector('.custom-pill-select-trigger');
      if (oldTrigger) oldTrigger.remove();
      const oldMenu = wrap.querySelector('.custom-pill-select-menu');
      if (oldMenu) oldMenu.remove();

      const trigger = document.createElement('button');
      trigger.type = 'button';
      trigger.className = 'custom-pill-select-trigger';
      trigger.setAttribute('aria-haspopup', 'listbox');
      trigger.setAttribute('aria-expanded', 'false');

      const labelSpan = document.createElement('span');
      labelSpan.className = 'pill-select-label';

      trigger.innerHTML = `
        <svg class="pill-select-chevron" width="10" height="6" viewBox="0 0 10 6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <path d="M1 1l4 4 4-4"/>
        </svg>
      `;
      trigger.insertBefore(labelSpan, trigger.firstChild);

      const menu = document.createElement('div');
      menu.className = 'custom-pill-select-menu';
      menu.setAttribute('role', 'listbox');

      function syncOptions() {
        menu.innerHTML = '';
        const currentVal = select.value;
        const selectedOpt = Array.from(select.options).find(o => o.value === currentVal) || select.options[select.selectedIndex] || select.options[0];
        labelSpan.textContent = selectedOpt ? selectedOpt.text : 'Select';

        Array.from(select.options).forEach(opt => {
          const optDiv = document.createElement('div');
          const isSelected = opt.value === (selectedOpt ? selectedOpt.value : '');
          optDiv.className = 'custom-pill-select-option' + (isSelected ? ' selected' : '');
          optDiv.setAttribute('role', 'option');
          optDiv.setAttribute('data-value', opt.value);
          optDiv.textContent = opt.text;

          optDiv.addEventListener('click', (e) => {
            e.stopPropagation();
            select.value = opt.value;
            labelSpan.textContent = opt.text;
            menu.querySelectorAll('.custom-pill-select-option').forEach(o => o.classList.remove('selected'));
            optDiv.classList.add('selected');
            closeMenu();
            select.dispatchEvent(new Event('change', { bubbles: true }));
          });

          menu.appendChild(optDiv);
        });
      }

      syncOptions();

      function openMenu() {
        document.querySelectorAll('.custom-pill-select-menu.open').forEach(m => {
          if (m !== menu) {
            m.classList.remove('open');
            const trig = m.parentElement ? m.parentElement.querySelector('.custom-pill-select-trigger') : null;
            if (trig) {
              trig.classList.remove('active');
              trig.setAttribute('aria-expanded', 'false');
            }
          }
        });

        menu.classList.add('open');
        trigger.classList.add('active');
        trigger.setAttribute('aria-expanded', 'true');
      }

      function closeMenu() {
        menu.classList.remove('open');
        trigger.classList.remove('active');
        trigger.setAttribute('aria-expanded', 'false');
      }

      trigger.addEventListener('click', (e) => {
        e.stopPropagation();
        if (menu.classList.contains('open')) {
          closeMenu();
        } else {
          openMenu();
        }
      });

      wrap.appendChild(trigger);
      wrap.appendChild(menu);

      select._syncCustomPill = syncOptions;
    }

    document.addEventListener('click', (e) => {
      if (!e.target.closest('.custom-pill-select-wrap')) {
        document.querySelectorAll('.custom-pill-select-menu.open').forEach(m => {
          m.classList.remove('open');
          const trig = m.parentElement ? m.parentElement.querySelector('.custom-pill-select-trigger') : null;
          if (trig) {
            trig.classList.remove('active');
            trig.setAttribute('aria-expanded', 'false');
          }
        });
      }
    });

    // Expose functions to window so inline onclick/onchange handlers work
    window.onFilterChange = onFilterChange;
    window.toggleUnsolvedOnly = toggleUnsolvedOnly;
    window.onSearchInput = onSearchInput;
    window.prevPuzzle = prevPuzzle;
    window.nextPuzzle = nextPuzzle;
    window.shufflePuzzle = shufflePuzzle;
    window.toggleSolution = toggleSolution;
    window.toggleMasteredCurrent = toggleMasteredCurrent;
    window.jumpToPuzzle = jumpToPuzzle;
    window.initCustomPillSelect = initCustomPillSelect;
    window.toggleReviewMode = toggleReviewMode;
    window.ratePuzzle = ratePuzzle;
    window.fetchPuzzles = fetchPuzzles;

    Object.defineProperty(window, 'allPuzzles', {
      get: () => allPuzzles,
      set: (val) => { allPuzzles = val; },
      configurable: true
    });

    // Initialize custom pill dropdowns & puzzles immediately
    initCustomPillSelect('topicSelect');
    initCustomPillSelect('sourceSelect');
    initCustomPillSelect('typeAlgoSelect');

    if (typeof window.updateArenaTimerUI === 'function') window.updateArenaTimerUI();
    else if (typeof updateArenaTimerUI === 'function') updateArenaTimerUI();
    if (typeof window.loadZetamacStorage === 'function') window.loadZetamacStorage();
    else if (typeof loadZetamacStorage === 'function') loadZetamacStorage();
    if (typeof window.loadTypingStorage === 'function') window.loadTypingStorage();
    else if (typeof loadTypingStorage === 'function') loadTypingStorage();
    if (typeof window.selectFirstUncompletedSnippet === 'function') window.selectFirstUncompletedSnippet();
    else if (typeof selectFirstUncompletedSnippet === 'function') selectFirstUncompletedSnippet();
    if (typeof window.populateAlgoDropdown === 'function') window.populateAlgoDropdown();
    else if (typeof populateAlgoDropdown === 'function') populateAlgoDropdown();
    if (typeof window.loadSnippet === 'function') window.loadSnippet();
    else if (typeof loadSnippet === 'function') loadSnippet();

    initInitialPuzzle();
    fetchPuzzles();
    syncReviewsFromServer();

    let puzzleViewedThisSession = (window.location.hash === '#puzzles');
    const tabBtnPuzzles = document.getElementById('tabBtnPuzzles');
    if (tabBtnPuzzles) {
      tabBtnPuzzles.addEventListener('click', () => {
        if (puzzleViewedThisSession && filteredPuzzles && filteredPuzzles.length > 1) {
          currentPuzzleIndex = getNextSequencePuzzleIndex(true);
          savePuzzleSequenceIndex(currentPuzzleIndex);
          renderCurrentProblem();
        }
        puzzleViewedThisSession = true;
      });
    }
  })();