/**
 * OmniDash Command Palette (Ctrl+K / Cmd+K)
 * Fast keyboard-driven command navigation and control center.
 * 100% offline, zero network dependencies, integrated with window.keyRegistry.
 */

(function () {
  let isOpen = false;
  let previousActiveElement = null;
  let selectedIndex = 0;
  let filteredCommands = [];

  const dom = {
    overlay: null,
    card: null,
    input: null,
    results: null,
    empty: null,
    escBtn: null,
  };

  const staticCommands = [
    {
      id: 'nav-dash',
      title: 'Dashboard',
      desc: 'Jump to academic schedule & mission control',
      category: 'Navigation',
      badge: 'View',
      action: () => { window.location.href = '/'; },
    },
    {
      id: 'nav-profile',
      title: 'Profile & CP Telemetry',
      desc: 'View Codeforces, LeetCode, and GitHub analytics',
      category: 'Navigation',
      badge: 'View',
      action: () => { window.location.href = '/profile'; },
    },
    {
      id: 'nav-arena',
      title: 'Quant & Systems Arena',
      desc: 'Unified speed arena & training grounds',
      category: 'Navigation',
      badge: 'View',
      action: () => { window.location.href = '/arena'; },
    },
    {
      id: 'nav-arena-timer',
      title: 'Arena: Focus Timer',
      desc: 'Open stopwatch and Pomodoro session logs',
      category: 'Arena',
      badge: 'Tab',
      action: () => {
        if (window.location.pathname === '/arena' && typeof window.switchArenaTab === 'function') {
          window.switchArenaTab('timer-view');
        } else {
          window.location.href = '/arena#timer';
        }
      },
    },
    {
      id: 'nav-arena-zetamac',
      title: 'Arena: Zetamac Mental Math',
      desc: '120-second high-intensity arithmetic sprint',
      category: 'Arena',
      badge: 'Tab',
      action: () => {
        if (window.location.pathname === '/arena' && typeof window.switchArenaTab === 'function') {
          window.switchArenaTab('zetamac-view');
        } else {
          window.location.href = '/arena#zetamac';
        }
      },
    },
    {
      id: 'nav-arena-typing',
      title: 'Arena: Speed Typing Practice',
      desc: 'Practice CP algorithms, cognitive models & systems',
      category: 'Arena',
      badge: 'Tab',
      action: () => {
        if (window.location.pathname === '/arena' && typeof window.switchArenaTab === 'function') {
          window.switchArenaTab('typing-view');
        } else {
          window.location.href = '/arena#typing';
        }
      },
    },
    {
      id: 'nav-arena-puzzles',
      title: 'Arena: Quant Interview Puzzles',
      desc: '315 curated probability and brainteaser puzzles',
      category: 'Arena',
      badge: 'Tab',
      action: () => {
        if (window.location.pathname === '/arena' && typeof window.switchArenaTab === 'function') {
          window.switchArenaTab('puzzles-view');
        } else {
          window.location.href = '/arena#puzzles';
        }
      },
    },
    {
      id: 'nav-arena-gauntlet',
      title: 'Arena: Interview Gauntlet',
      desc: 'Combined 3-stage timed rehearsal (Zetamac + Puzzle + Typing)',
      category: 'Arena',
      badge: 'Tab',
      action: () => {
        if (window.location.pathname === '/arena' && typeof window.switchArenaTab === 'function') {
          window.switchArenaTab('gauntlet-view');
        } else {
          window.location.href = '/arena#gauntlet';
        }
      },
    },
    {
      id: 'nav-vault',
      title: 'Personal Drive & Study Vault',
      desc: 'Browse lecture notes, syllabi, and C++ blueprints',
      category: 'Navigation',
      badge: 'View',
      action: () => { window.location.href = '/vault'; },
    },
    {
      id: 'nav-ref',
      title: 'System Reference & Shortcuts',
      desc: 'Keyboard cheat sheet and quick documentation',
      category: 'Navigation',
      badge: 'View',
      action: () => { window.location.href = '/reference'; },
    },
    {
      id: 'nav-roadmap',
      title: 'HFT Systems Engineering Roadmap',
      desc: 'View C++20 systems architecture project plan',
      category: 'Navigation',
      badge: 'Doc',
      action: () => { window.location.href = '/roadmap'; },
    },
    {
      id: 'nav-concepts',
      title: 'OS & C++ Core Concepts Syllabus',
      desc: 'View 60-day OS & system concepts syllabus',
      category: 'Navigation',
      badge: 'Doc',
      action: () => { window.location.href = '/concepts'; },
    },
    {
      id: 'action-zen',
      title: 'Toggle Zen Mode',
      desc: 'Distraction-free kiosk display (Z)',
      category: 'Actions',
      badge: 'Mode',
      action: () => {
        if (typeof window.toggleZenMode === 'function') {
          window.toggleZenMode();
        } else {
          const btn = document.getElementById('zenModeToggleBtn');
          if (btn) btn.click();
          else document.body.classList.toggle('zen-mode-active');
        }
      },
    },
    {
      id: 'action-timer-toggle',
      title: 'Start / Pause Focus Timer',
      desc: 'Toggle active stopwatch or session (Alt+P)',
      category: 'Actions',
      badge: 'Timer',
      action: () => {
        const btn = document.getElementById('navTimerToggleBtn') || document.getElementById('timerToggleBtn');
        if (btn) btn.click();
        else if (window.location.pathname !== '/arena') window.location.href = '/arena#timer';
      },
    },
    {
      id: 'action-timer-stop',
      title: 'End Focus Timer Session',
      desc: 'Stop and log current focus session (Alt+S)',
      category: 'Actions',
      badge: 'Timer',
      action: () => {
        const btn = document.getElementById('navTimerStopBtn') || document.getElementById('timerStopBtn');
        if (btn) btn.click();
      },
    },
    {
      id: 'action-ritual',
      title: 'Toggle Daily Ritual Tray',
      desc: 'Inspect and check off 4 daily core commitments (R)',
      category: 'Actions',
      badge: 'Ritual',
      action: () => {
        if (typeof window.toggleDailyRitualTray === 'function') {
          window.toggleDailyRitualTray();
        }
      },
    },
    {
      id: 'action-puzzle-daily',
      title: 'Open Today’s Quant Puzzle',
      desc: 'Jump directly to the pinned daily challenge',
      category: 'Arena',
      badge: 'Puzzle',
      action: () => {
        window.location.href = '/arena#puzzles';
      },
    },
  ];

  let dynamicCommands = [];

  function loadDynamicSources() {
    // 1. Try reading courses from page json script tag
    const coursesElem = document.getElementById('coursesData');
    if (coursesElem) {
      try {
        const courses = JSON.parse(coursesElem.textContent || '{}');
        appendCourseCommands(courses);
        return;
      } catch (e) {
        // Fallback to fetch
      }
    }

    // 2. Fetch courses from local API
    if (window.api && typeof window.api.get === 'function') {
      window.api.get('/api/courses')
        .then((res) => {
          if (res) {
            const courses = (typeof res === 'object') ? (res.courses || res.data || res) : {};
            appendCourseCommands(courses);
          }
        })
        .catch(() => {});
    }
  }

  function appendCourseCommands(courses) {
    const list = [];
    if (!courses || typeof courses !== 'object') return;
    Object.keys(courses).forEach((code) => {
      const c = courses[code];
      const name = typeof c === 'string' ? c : (c.name || code);
      const url = typeof c === 'object' && c.url ? c.url : null;
      list.push({
        id: `course-${code}`,
        title: `Course: ${code} - ${name}`,
        desc: url ? `Open portal: ${url}` : `Course details for ${code}`,
        category: 'Courses',
        badge: 'Link',
        action: () => {
          if (url) window.open(url, '_blank', 'noopener,noreferrer');
          else window.location.href = '/#courseLinksModal';
        },
      });
    });
    dynamicCommands = list;
  }

  function getAllCommands() {
    return [...staticCommands, ...dynamicCommands];
  }

  function scoreCommand(cmd, query) {
    if (!query) return 1;
    const q = query.toLowerCase();
    const t = cmd.title.toLowerCase();
    const d = (cmd.desc || '').toLowerCase();
    const c = (cmd.category || '').toLowerCase();

    if (t === q) return 1000;
    if (t.startsWith(q)) return 500;
    if (t.includes(' ' + q)) return 300;
    if (t.includes(q)) return 200;
    if (c.includes(q)) return 150;
    if (d.includes(q)) return 50;

    // Subsequence fuzzy match
    let pIdx = 0;
    for (let i = 0; i < t.length && pIdx < q.length; i++) {
      if (t[i] === q[pIdx]) pIdx++;
    }
    if (pIdx === q.length) return 20;

    return 0;
  }

  let ftsDebounceTimeout = null;
  let activeFtsQuery = '';

  function fetchFtsForPalette(query) {
    if (!query || query.length < 2) return;
    activeFtsQuery = query;

    clearTimeout(ftsDebounceTimeout);
    ftsDebounceTimeout = setTimeout(() => {
      fetch('/api/search?q=' + encodeURIComponent(query) + '&limit=5')
        .then(r => r.json())
        .then(data => {
          if (activeFtsQuery !== query) return;
          if (data && data.results && data.results.length > 0) {
            const ftsCmds = data.results.map(r => ({
              id: `fts-${r.scope}-${r.path}`,
              title: r.title || r.path,
              desc: (r.snippet || '').replace(/<[^>]+>/g, '') || r.path,
              category: r.scope === 'vault' ? 'Vault Notes' : 'Puzzles',
              badge: r.scope === 'vault' ? 'Note' : 'Puzzle',
              action: () => {
                close();
                if (r.scope === 'vault') {
                  window.location.href = `/drive?file=${encodeURIComponent(r.path)}`;
                } else {
                  window.location.href = r.path;
                }
              }
            }));

            const existingIds = new Set(filteredCommands.map(c => c.id));
            ftsCmds.forEach(cmd => {
              if (!existingIds.has(cmd.id)) {
                filteredCommands.push(cmd);
              }
            });
            renderResults();
          }
        })
        .catch(() => {});
    }, 150);
  }

  function filterCommands(query) {
    const all = getAllCommands();
    if (!query || !query.trim()) {
      filteredCommands = all;
      return;
    }
    const scored = [];
    all.forEach((cmd) => {
      const score = scoreCommand(cmd, query.trim());
      if (score > 0) {
        scored.push({ cmd, score });
      }
    });
    scored.sort((a, b) => b.score - a.score);
    filteredCommands = scored.map((s) => s.cmd);

    fetchFtsForPalette(query.trim());
  }

  function renderResults() {
    if (!dom.results) return;
    dom.results.innerHTML = '';

    if (filteredCommands.length === 0) {
      if (dom.empty) dom.empty.style.display = 'block';
      return;
    }

    if (dom.empty) dom.empty.style.display = 'none';

    if (selectedIndex >= filteredCommands.length) {
      selectedIndex = Math.max(0, filteredCommands.length - 1);
    }

    filteredCommands.forEach((cmd, idx) => {
      const li = document.createElement('li');
      li.className = `command-palette-item ${idx === selectedIndex ? 'selected' : ''}`;
      li.id = `palette-item-${idx}`;
      li.setAttribute('role', 'option');
      li.setAttribute('aria-selected', idx === selectedIndex ? 'true' : 'false');

      const main = document.createElement('div');
      main.className = 'command-palette-item-main';

      const title = document.createElement('span');
      title.className = 'command-palette-item-title';
      title.textContent = cmd.title;

      const desc = document.createElement('span');
      desc.className = 'command-palette-item-desc';
      desc.textContent = cmd.desc || '';

      main.appendChild(title);
      if (cmd.desc) main.appendChild(desc);

      const badge = document.createElement('span');
      badge.className = 'command-palette-item-badge';
      badge.textContent = cmd.badge || cmd.category || 'Cmd';

      li.appendChild(main);
      li.appendChild(badge);

      li.addEventListener('click', () => {
        executeCommand(cmd);
      });

      li.addEventListener('mouseenter', () => {
        selectedIndex = idx;
        updateSelectionHighlight();
      });

      dom.results.appendChild(li);
    });

    scrollSelectedIntoView();
  }

  function updateSelectionHighlight() {
    const items = dom.results.querySelectorAll('.command-palette-item');
    items.forEach((item, idx) => {
      const isSel = idx === selectedIndex;
      item.classList.toggle('selected', isSel);
      item.setAttribute('aria-selected', isSel ? 'true' : 'false');
    });
    scrollSelectedIntoView();
  }

  function scrollSelectedIntoView() {
    const selectedItem = dom.results.querySelector(`.command-palette-item:nth-child(${selectedIndex + 1})`);
    if (selectedItem) {
      selectedItem.scrollIntoView({ block: 'nearest' });
    }
  }

  function executeCommand(cmd) {
    close();
    try {
      if (typeof cmd.action === 'function') {
        cmd.action();
      }
    } catch (e) {
      console.error('Command execution failed:', e);
    }
  }

  function open() {
    if (isOpen) return;
    initDom();
    if (!dom.overlay) return;

    previousActiveElement = document.activeElement;
    isOpen = true;
    selectedIndex = 0;

    dom.overlay.classList.add('active');
    dom.overlay.classList.add('open');
    if (dom.input) {
      dom.input.value = '';
      dom.input.focus();
    }
    filterCommands('');
    renderResults();
  }

  function close() {
    if (!isOpen || !dom.overlay) return;
    isOpen = false;
    dom.overlay.classList.remove('active');
    dom.overlay.classList.remove('open');
    if (previousActiveElement && typeof previousActiveElement.focus === 'function') {
      previousActiveElement.focus();
    }
  }

  function toggle() {
    if (isOpen) close();
    else open();
  }

  function initDom() {
    if (dom.overlay) return;
    dom.overlay = document.getElementById('commandPaletteOverlay');
    dom.card = document.getElementById('commandPaletteCard');
    dom.input = document.getElementById('commandPaletteInput');
    dom.results = document.getElementById('commandPaletteResults');
    dom.empty = document.getElementById('commandPaletteEmpty');
    dom.escBtn = document.getElementById('commandPaletteEscBtn');

    if (!dom.overlay) return;

    dom.overlay.addEventListener('click', (e) => {
      if (e.target === dom.overlay) close();
    });

    if (dom.escBtn) {
      dom.escBtn.addEventListener('click', close);
    }

    if (dom.input) {
      dom.input.addEventListener('input', (e) => {
        selectedIndex = 0;
        filterCommands(e.target.value);
        renderResults();
      });

      dom.input.addEventListener('keydown', (e) => {
        if (e.key === 'ArrowDown') {
          e.preventDefault();
          if (filteredCommands.length > 0) {
            selectedIndex = (selectedIndex + 1) % filteredCommands.length;
            updateSelectionHighlight();
          }
        } else if (e.key === 'ArrowUp') {
          e.preventDefault();
          if (filteredCommands.length > 0) {
            selectedIndex = (selectedIndex - 1 + filteredCommands.length) % filteredCommands.length;
            updateSelectionHighlight();
          }
        } else if (e.key === 'Enter') {
          e.preventDefault();
          if (filteredCommands.length > 0 && filteredCommands[selectedIndex]) {
            executeCommand(filteredCommands[selectedIndex]);
          }
        } else if (e.key === 'Escape') {
          e.preventDefault();
          close();
        } else if (e.key === 'Tab') {
          // Focus trap inside input
          e.preventDefault();
        }
      });
    }
  }

  function init() {
    initDom();
    loadDynamicSources();

    // Register with window.keyRegistry
    if (window.keyRegistry && typeof window.keyRegistry.register === 'function') {
      window.keyRegistry.register({
        combo: 'ctrl+k',
        keys: ['ctrl+k', 'meta+k'],
        handler: () => {
          toggle();
          return false;
        },
        scope: 'global',
        priority: 100,
        description: 'Command Palette',
        category: 'Navigation',
        displayKey: 'Ctrl+K',
        preventDefault: true,
      });

      // Escape handler when palette is open
      window.keyRegistry.register({
        combo: 'escape',
        keys: ['escape'],
        when: () => isOpen,
        handler: () => {
          close();
          return false;
        },
        scope: 'global',
        priority: 101,
        description: 'Close Command Palette',
        category: 'Navigation',
        displayKey: 'Esc',
        preventDefault: true,
      });
    } else {
      // Fallback native event listener
      document.addEventListener('keydown', (e) => {
        if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
          e.preventDefault();
          toggle();
        } else if (e.key === 'Escape' && isOpen) {
          e.preventDefault();
          close();
        }
      });
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }

  window.commandPalette = {
    open,
    close,
    toggle,
    isOpen: () => isOpen,
  };
})();
