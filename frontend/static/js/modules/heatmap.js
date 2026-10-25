/**
 * OmniDash Focus Analytics Heatmap (Mission 12)
 * Renders a 365-day SVG calendar heatmap of daily focus time aggregated from SQLite.
 * Refreshes via live SSE stream event 'timersummary'.
 */

(function () {
  const container = document.getElementById('focusHeatmapGrid');
  if (!container) return;

  function renderHeatmap(summary) {
    if (!summary || !Array.isArray(summary.days)) return;

    // Update header stats
    const weekEl = document.getElementById('heatmapWeekMinutes');
    const streakEl = document.getElementById('heatmapStreak');
    const totalEl = document.getElementById('heatmapTotalHours');

    if (weekEl) {
      const mins = Math.round(summary.this_week_minutes || 0);
      weekEl.textContent = mins >= 60 ? `${Math.floor(mins / 60)}h ${mins % 60}m` : `${mins}m`;
    }
    if (streakEl) {
      streakEl.textContent = `${summary.streak_days || 0}d`;
    }
    if (totalEl) {
      totalEl.textContent = `${summary.total_hours || 0}h`;
    }

    // Update telemetry sidebar widgets if present
    const activeDaysEl = document.getElementById('focusActiveDays');
    const dailyAvgEl = document.getElementById('focusDailyAvg');
    const totalSessionsEl = document.getElementById('focusTotalSessions');
    const bestStreakEl = document.getElementById('focusBestStreak');
    const goalTextEl = document.getElementById('focusWeeklyGoalText');
    const goalFillEl = document.getElementById('focusWeeklyGoalFill');

    let activeDays = 0;
    let totalMinutesFromDays = 0;
    let curStreak = 0;
    let maxStreak = 0;

    if (Array.isArray(summary.days)) {
      summary.days.forEach((d) => {
        const mins = d ? (d.minutes || 0) : 0;
        if (mins > 0) {
          activeDays++;
          totalMinutesFromDays += mins;
          curStreak++;
          if (curStreak > maxStreak) maxStreak = curStreak;
        } else {
          curStreak = 0;
        }
      });
    }

    if (activeDaysEl) activeDaysEl.textContent = `${activeDays}`;
    if (dailyAvgEl) {
      const avg = activeDays > 0 ? Math.round(totalMinutesFromDays / activeDays) : 0;
      dailyAvgEl.textContent = avg >= 60 ? `${Math.floor(avg / 60)}h ${avg % 60}m` : `${avg}m`;
    }
    if (totalSessionsEl) {
      totalSessionsEl.textContent = `${summary.total_sessions || 0}`;
    }
    if (bestStreakEl) {
      bestStreakEl.textContent = `${Math.max(maxStreak, summary.streak_days || 0)}d`;
    }
    if (goalTextEl && goalFillEl) {
      const targetHours = 20;
      const targetMins = targetHours * 60;
      const currentMins = summary.this_week_minutes || 0;
      const currentHours = (currentMins / 60).toFixed(1);
      const pct = Math.min(100, Math.round((currentMins / targetMins) * 100));
      goalTextEl.textContent = `${currentHours}h / ${targetHours}h (${pct}%)`;
      goalFillEl.style.width = `${pct}%`;
    }

    // Days data
    const days = summary.days;
    if (days.length === 0) return;

    // Dimensions
    const cellSize = 12;
    const cellGap = 3;
    const leftPad = 28;
    const topPad = 18;

    // Organize days into weeks (Monday=0 ... Sunday=6)
    const weeks = [];
    let currentWeek = [];

    const firstDate = new Date(days[0].date + 'T00:00:00');
    let firstDow = (firstDate.getDay() + 6) % 7; // Monday = 0

    // Pad first week if it doesn't start on Monday
    for (let i = 0; i < firstDow; i++) {
      currentWeek.push(null);
    }

    days.forEach((day) => {
      currentWeek.push(day);
      if (currentWeek.length === 7) {
        weeks.push(currentWeek);
        currentWeek = [];
      }
    });
    if (currentWeek.length > 0) {
      while (currentWeek.length < 7) {
        currentWeek.push(null);
      }
      weeks.push(currentWeek);
    }

    const svgWidth = leftPad + (weeks.length * (cellSize + cellGap)) + 10;
    const svgHeight = topPad + (7 * (cellSize + cellGap)) + 4;

    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', `0 0 ${svgWidth} ${svgHeight}`);
    svg.setAttribute('width', '100%');
    svg.setAttribute('height', 'auto');
    svg.setAttribute('class', 'heatmap-svg');

    // Day labels on left (Mon, Wed, Fri)
    const dayLabels = [
      { text: 'Mon', row: 0 },
      { text: 'Wed', row: 2 },
      { text: 'Fri', row: 4 },
    ];
    dayLabels.forEach((dl) => {
      const text = document.createElementNS('http://www.w3.org/2000/svg', 'text');
      text.setAttribute('x', '0');
      text.setAttribute('y', `${topPad + (dl.row * (cellSize + cellGap)) + 9}`);
      text.setAttribute('class', 'heatmap-axis-text');
      text.textContent = dl.text;
      svg.appendChild(text);
    });

    // Month labels along top
    const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    let lastMonth = -1;

    weeks.forEach((week, wIdx) => {
      const firstValidDay = week.find((d) => d !== null);
      if (firstValidDay) {
        const dObj = new Date(firstValidDay.date + 'T00:00:00');
        const m = dObj.getMonth();
        if (m !== lastMonth && dObj.getDate() <= 14) {
          lastMonth = m;
          const mText = document.createElementNS('http://www.w3.org/2000/svg', 'text');
          mText.setAttribute('x', `${leftPad + (wIdx * (cellSize + cellGap))}`);
          mText.setAttribute('y', '11');
          mText.setAttribute('class', 'heatmap-axis-text');
          mText.textContent = months[m];
          svg.appendChild(mText);
        }
      }

      // Render cells in week
      week.forEach((day, rIdx) => {
        if (!day) return;

        const rect = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
        rect.setAttribute('x', `${leftPad + (wIdx * (cellSize + cellGap))}`);
        rect.setAttribute('y', `${topPad + (rIdx * (cellSize + cellGap))}`);
        rect.setAttribute('width', `${cellSize}`);
        rect.setAttribute('height', `${cellSize}`);
        rect.setAttribute('rx', '2');
        rect.setAttribute('ry', '2');

        const mins = day.minutes || 0;
        let level = 0;
        if (mins > 0 && mins < 25) level = 1;
        else if (mins >= 25 && mins < 50) level = 2;
        else if (mins >= 50 && mins < 100) level = 3;
        else if (mins >= 100) level = 4;

        rect.setAttribute('class', `heatmap-cell level-${level}`);
        rect.setAttribute('data-date', day.date);
        rect.setAttribute('data-minutes', mins);
        rect.setAttribute('data-sessions', day.sessions || 0);

        const title = document.createElementNS('http://www.w3.org/2000/svg', 'title');
        title.textContent = `${mins} min on ${day.date} (${day.sessions || 0} session${day.sessions === 1 ? '' : 's'})`;
        rect.appendChild(title);

        svg.appendChild(rect);
      });
    });

    container.innerHTML = '';
    container.appendChild(svg);

    // Scroll to right end (latest date)
    const wrap = document.getElementById('heatmapScrollWrap');
    if (wrap) {
      wrap.scrollLeft = wrap.scrollWidth;
    }
  }

  function fetchSummary() {
    const handleSummary = (res) => {
      const summary = res ? (res.summary || (res.data && res.data.summary) || res) : null;
      if (summary && summary.days) {
        renderHeatmap(summary);
      }
    };

    if (window.api && typeof window.api.get === 'function') {
      window.api.get('/api/timer/summary?range=365d')
        .then(handleSummary)
        .catch((err) => {
          console.warn('Failed to load focus heatmap:', err);
        });
    } else {
      fetch('/api/timer/summary?range=365d')
        .then((r) => r.json())
        .then(handleSummary)
        .catch(() => {});
    }
  }

  // Subscribe to timer session events and SSE stream
  if (window.bus && typeof window.bus.on === 'function') {
    window.bus.on('stream:timersummary', (summary) => {
      if (summary) renderHeatmap(summary);
    });
    window.bus.on('stream:ritual', () => {
      fetchSummary();
    });
    window.bus.on('kiosk-timer-session-saved', () => {
      fetchSummary();
    });
    window.bus.on('kiosk-timer-session-deleted', () => {
      fetchSummary();
    });
  }

  // If on profile page where app.js is not loaded, connect SSE for live timer summary
  if (typeof window !== 'undefined' && window.EventSource && !window._profileEventSource && window.location && window.location.pathname === '/profile') {
    try {
      const es = new EventSource('/api/stream');
      window._profileEventSource = es;
      es.addEventListener('timersummary', (e) => {
        try {
          const data = JSON.parse(e.data);
          if (data) renderHeatmap(data);
        } catch (err) {}
      });
      es.addEventListener('ritual', () => {
        fetchSummary();
      });
    } catch (e) {}
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', fetchSummary);
  } else {
    fetchSummary();
  }

  window.focusHeatmap = {
    render: renderHeatmap,
    refresh: fetchSummary,
  };
})();
