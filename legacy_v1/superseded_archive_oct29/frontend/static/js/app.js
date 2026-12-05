/**
 * Minimalist Kiosk & Mobile Dashboard Client (Phase 2)
 * Features:
 * - Live IST Clock & active slot detection
 * - Minimal weekend status
 * - Course click-to-open links & course links manager modal
 * - System vitals live updater (CPU, RAM, Uptime)
 * - Codeforces gamification stats & streak tracker
 * - Academic Deadlines interactive tracker (add, toggle, delete)
 * - Mobile navigation (Timetable, Contests, Deadlines)
 * - Live contest ticking countdowns & auto-refresh
 */

(function () {
  "use strict";

  // Slot timing definitions (minutes from midnight IST)
  const SLOTS = [
    { id: "slot-0", label: "08:00", start: 8 * 60, end: 8 * 60 + 55 },
    { id: "slot-1", label: "09:00", start: 9 * 60, end: 9 * 60 + 55 },
    { id: "slot-2", label: "10:00", start: 10 * 60, end: 10 * 60 + 55 },
    { id: "slot-3", label: "11:05", start: 11 * 60 + 5, end: 12 * 60 },
    { id: "slot-4", label: "12:05", start: 12 * 60 + 5, end: 13 * 60 },
    { id: "slot-5", label: "13:00", start: 13 * 60, end: 14 * 60, isLunch: true },
    { id: "slot-6", label: "14:00", start: 14 * 60, end: 14 * 60 + 55 },
    { id: "slot-7", label: "15:00", start: 15 * 60, end: 15 * 60 + 55 },
    { id: "slot-8", label: "16:00", start: 16 * 60, end: 17 * 60 },
    { id: "slot-9", label: "17:00", start: 17 * 60, end: 18 * 60 },
  ];

  const DAYS_ORDER = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
  const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"];

  const PAGE_RELOAD_INTERVAL = 300;
  let secondsUntilReload = PAGE_RELOAD_INTERVAL;

  // Local state
  let timetableGridData = [];
  let coursesData = {};
  let activePlatformFilter = "all";

  // Simulation params
  const urlParams = new URLSearchParams(window.location.search);
  const simDay = urlParams.get("day");
  const simTime = urlParams.get("time");

  const getISTDate = window.getISTDate || function () {
    const now = new Date();
    const utcTime = now.getTime() + now.getTimezoneOffset() * 60000;
    return new Date(utcTime + 5.5 * 3600000);
  };

  let lastClockStr = "";
  let lastDayStr = "";
  let lastDateStr = "";

  function updateClock() {
    const ist = getISTDate();
    const pad = (n) => String(n).padStart(2, "0");

    const hours = pad(ist.getHours());
    const minutes = pad(ist.getMinutes());
    const seconds = pad(ist.getSeconds());
    const clockStr = `${hours}:${minutes}:${seconds}`;

    const clockElem = document.getElementById("digitalClock");
    if (clockElem && clockStr !== lastClockStr) {
      clockElem.textContent = clockStr;
      lastClockStr = clockStr;
    }

    const dayName = DAYS_ORDER[ist.getDay()];
    const dateNum = ist.getDate();
    const monthNames = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    const monthName = monthNames[ist.getMonth()];
    const year = ist.getFullYear();
    const fullDateStr = `${dateNum} ${monthName} ${year}`;

    const dateDayElem = document.getElementById("dateDay");
    const dateFullElem = document.getElementById("dateFull");
    if (dateDayElem && dayName !== lastDayStr) {
      dateDayElem.textContent = dayName;
      lastDayStr = dayName;
    }
    if (dateFullElem && fullDateStr !== lastDateStr) {
      dateFullElem.textContent = fullDateStr;
      lastDateStr = fullDateStr;
    }

    updateTimetableState(ist);
    updateContestCountdowns(ist);
    updateDashboardGreeting(ist);

    secondsUntilReload--;
    const reloadTimerElem = document.getElementById("reloadTimer");
    if (reloadTimerElem) {
      const rm = Math.floor(secondsUntilReload / 60);
      const rs = pad(secondsUntilReload % 60);
      reloadTimerElem.textContent = `${rm}:${rs}`;
    }

    if (secondsUntilReload <= 0) {
      secondsUntilReload = PAGE_RELOAD_INTERVAL;
      silentBackgroundSync();
    }
  }

  function silentBackgroundSync() {
    // Background non-blocking sync to keep dashboard live with 0 DOM flicker
    fetch("/api/deadlines")
      .then((r) => r.json())
      .then((dls) => {
        if (Array.isArray(dls)) renderDeadlines(dls);
      })
      .catch(() => {});

    fetch("/api/contests")
      .then((r) => r.json())
      .then(updateContestsDisplay)
      .catch(() => {});

    loadInboxCandidates();
  }

  function updateContestsDisplay(data) {
    if (!data) return;
    if (data.platform_counts) {
      const cf = document.getElementById("cntNumCF");
      const cc = document.getElementById("cntNumCC");
      const ac = document.getElementById("cntNumAC");
      if (cf) cf.textContent = data.platform_counts.codeforces ?? 0;
      if (cc) cc.textContent = data.platform_counts.codechef ?? 0;
      if (ac) ac.textContent = data.platform_counts.atcoder ?? 0;
    }
    if (data.cache_info && data.cache_info.last_updated_ist) {
      const lu = document.getElementById("contestsLastUpdated");
      if (lu) lu.textContent = data.cache_info.last_updated_ist;
    }
  }
  window.updateContestsDisplay = updateContestsDisplay;

  function updateDashboardGreeting(ist) {
    const greetingEl = document.getElementById("dashboardGreeting");
    if (!greetingEl) return;
    const hour = ist.getHours();
    let text = "Good evening.";
    if (hour >= 5 && hour < 12) text = "Good morning.";
    else if (hour >= 12 && hour < 17) text = "Good afternoon.";
    greetingEl.textContent = text;
  }

  /**
   * Minimal active slot detection.
   */
  function updateTimetableState(ist) {
    let dayName = DAYS_ORDER[ist.getDay()];
    let currentMinutes = ist.getHours() * 60 + ist.getMinutes();

    if (simDay) dayName = simDay;
    if (simTime && simTime.includes(":")) {
      const [sh, sm] = simTime.split(":").map(Number);
      currentMinutes = sh * 60 + sm;
    }

    document.querySelectorAll(".current-day-header").forEach((el) => el.classList.remove("current-day-header"));
    document.querySelectorAll(".current-day-cell").forEach((el) => el.classList.remove("current-day-cell"));
    document.querySelectorAll(".active-slot-time").forEach((el) => el.classList.remove("active-slot-time"));
    document.querySelectorAll(".active-live-cell").forEach((el) => el.classList.remove("active-live-cell"));
    document.querySelectorAll(".live-now-tag").forEach((el) => el.remove());

    const isWeekday = WEEKDAYS.includes(dayName);
    const statusPill = document.getElementById("liveStatusPill");

    // Minimal Weekend notice
    if (!isWeekday) {
      if (statusPill) {
        statusPill.classList.remove("od-tag", "od-tag--live");
        statusPill.innerHTML = `
          <span class="live-pulse-dot" style="background:#71717a; box-shadow:none;"></span>
          <span>Weekend</span>
        `;
      }
      return;
    }

    const dayHeader = document.querySelector(`th[data-day="${dayName}"]`);
    if (dayHeader) dayHeader.classList.add("current-day-header");

    document.querySelectorAll(`.tt-cell[data-day="${dayName}"]`).forEach((cell) => {
      cell.classList.add("current-day-cell");
    });

    let activeSlot = null;
    let nextSlot = null;

    for (let i = 0; i < SLOTS.length; i++) {
      const slot = SLOTS[i];
      if (currentMinutes >= slot.start && currentMinutes < slot.end) {
        activeSlot = slot;
        break;
      }
      if (currentMinutes < slot.start && !nextSlot) {
        nextSlot = slot;
      }
    }

    if (activeSlot) {
      const timeCell = document.querySelector(`.time-slot-label[data-slot="${activeSlot.id}"]`);
      if (timeCell) timeCell.classList.add("active-slot-time");

      const activeCell = document.querySelector(`.tt-cell[data-day="${dayName}"][data-slot="${activeSlot.id}"]`);
      if (activeCell) {
        activeCell.classList.add("active-live-cell");
        const tag = document.createElement("span");
        tag.className = "live-now-tag";
        tag.textContent = "NOW";
        activeCell.appendChild(tag);

        const course = activeCell.querySelector(".cell-course")?.textContent.trim() || "";
        const cellType = activeCell.dataset.cellType || "";

        if (activeSlot.isLunch || cellType === "LUNCH") {
          if (statusPill) {
            statusPill.innerHTML = `
              <span class="live-pulse-dot" style="background:#fbbf24;"></span>
              <span><strong>Lunch</strong> • 13:00</span>
            `;
          }
        } else if (cellType === "EMPTY" || !course) {
          if (statusPill) {
            statusPill.innerHTML = `
              <span class="live-pulse-dot" style="background:#71717a; box-shadow:none;"></span>
              <span>Free Period</span>
            `;
          }
        } else {
          if (statusPill) {
            statusPill.innerHTML = `
              <span class="live-pulse-dot"></span>
              <span><strong>Now:</strong> ${course}</span>
            `;
          }
        }
      }
    } else {
      if (currentMinutes < SLOTS[0].start) {
        const minsLeft = SLOTS[0].start - currentMinutes;
        if (statusPill) {
          statusPill.innerHTML = `<span>Starts in ${formatMinutes(minsLeft)}</span>`;
        }
      } else if (currentMinutes >= SLOTS[SLOTS.length - 1].end) {
        if (statusPill) {
          statusPill.innerHTML = `<span>Classes ended</span>`;
        }
      } else if (nextSlot) {
        const nextCell = document.querySelector(`.tt-cell[data-day="${dayName}"][data-slot="${nextSlot.id}"]`);
        const nextCourse = nextCell?.querySelector(".cell-course")?.textContent.trim() || "Next Class";
        const minsToNext = nextSlot.start - currentMinutes;
        if (statusPill) {
          statusPill.innerHTML = `<span>Next: <strong>${nextCourse}</strong> in ${formatMinutes(minsToNext)}</span>`;
        }
      }
    }
  }

  function formatMinutes(mins) {
    if (mins < 60) return `${mins}m`;
    const h = Math.floor(mins / 60);
    const m = mins % 60;
    return m > 0 ? `${h}h ${m}m` : `${h}h`;
  }



  /**
   * Contest Countdowns
   */
  function updateContestCountdowns(ist) {
    const currentEpoch = Math.floor(ist.getTime() / 1000);
    const pad = (n) => String(n).padStart(2, "0");

    document.querySelectorAll(".contest-item").forEach((card) => {
      const startEpoch = parseInt(card.dataset.startEpoch, 10);
      const durationSeconds = parseInt(card.dataset.durationSeconds, 10) || 7200;
      const countdownElem = card.querySelector(".contest-countdown");
      if (!countdownElem || isNaN(startEpoch)) return;

      const diff = startEpoch - currentEpoch;
      countdownElem.classList.remove("starts-urgent", "starts-soon", "starts-critical", "is-running");
      card.classList.remove("is-ongoing", "is-ended");

      if (diff > 0) {
        const days = Math.floor(diff / 86400);
        const hours = Math.floor((diff % 86400) / 3600);
        const mins = Math.floor((diff % 3600) / 60);
        const secs = diff % 60;

        if (diff <= 900) {
          countdownElem.classList.add("starts-critical");
          countdownElem.textContent = `${pad(mins)}m ${pad(secs)}s`;
        } else if (diff <= 3600) {
          countdownElem.classList.add("starts-soon");
          countdownElem.textContent = `${pad(mins)}m ${pad(secs)}s`;
        } else if (diff <= 86400) {
          countdownElem.classList.add("starts-urgent");
          countdownElem.textContent = `${pad(hours)}h ${pad(mins)}m`;
        } else if (days > 0) {
          countdownElem.textContent = `${days}d ${pad(hours)}h`;
        } else {
          countdownElem.textContent = `${pad(hours)}h ${pad(mins)}m`;
        }
      } else if (diff <= 0 && diff > -durationSeconds) {
        card.classList.add("is-ongoing");
        countdownElem.classList.add("is-running");
        const remaining = durationSeconds + diff;
        const rmH = Math.floor(remaining / 3600);
        const rmM = Math.floor((remaining % 3600) / 60);
        const rmS = remaining % 60;
        if (rmH > 0) {
          countdownElem.textContent = `LIVE • ${rmH}h ${pad(rmM)}m left`;
        } else {
          countdownElem.textContent = `LIVE • ${pad(rmM)}m ${pad(rmS)}s left`;
        }
      } else {
        card.classList.add("is-ended");
        countdownElem.textContent = "Ended";
      }
    });
  }

  // Course Click Handler
  window.handleCourseClick = function (courseCode) {
    const info = coursesData[courseCode];
    if (info && info.url) {
      const u = String(info.url).trim();
      if (/^https?:\/\//i.test(u)) {
        window.open(u, "_blank", "noopener,noreferrer");
      } else {
        openModal("courseLinksModal");
      }
    } else {
      openModal("courseLinksModal");
    }
  };

  // Course Links Modal Manager - Batch update to prevent race conditions
  window.saveCourseLinks = function () {
    const inputs = document.querySelectorAll(".course-url-input");
    const updatedCourses = {};
    inputs.forEach((input) => {
      const code = input.dataset.code;
      const url = input.value.trim();
      if (code) {
        updatedCourses[code] = url;
      }
    });

    const saveBtn = document.querySelector("#courseLinksModal .modal-btn-primary");
    if (saveBtn) {
      saveBtn.disabled = true;
      saveBtn.textContent = "Saving...";
    }

    fetch("/api/courses", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ courses: updatedCourses }),
    })
      .then((r) => {
        if (!r.ok) throw new Error("Failed to save course links");
        return r.json();
      })
      .then(() => {
        closeModal("courseLinksModal");
        window.location.reload();
      })
      .catch((err) => {
        console.error("Error saving course links:", err);
        alert("Failed to save links. Please try again.");
        if (saveBtn) {
          saveBtn.disabled = false;
          saveBtn.textContent = "Save Links";
        }
      });
  };



  // Phone Quick-Capture Action (Mission E3)
  window.submitQuickCapture = function () {
    const input = document.getElementById("quickCaptureInput");
    const feedback = document.getElementById("quickCaptureFeedback");
    const submitBtn = document.getElementById("btnSubmitQuickCapture");
    if (!input || !input.value.trim()) return;

    const val = input.value.trim();
    if (submitBtn) submitBtn.disabled = true;

    fetch("/api/quick-capture", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: val }),
    })
      .then((res) => res.json())
      .then((data) => {
        if (data.status === "success") {
          showToast(data.message || "Captured successfully!");
          if (feedback) {
            feedback.style.display = "block";
            feedback.style.background = "rgba(16, 185, 129, 0.15)";
            feedback.style.color = "#10b981";
            feedback.textContent = `✓ ${data.message}`;
          }
          input.value = "";
          setTimeout(() => {
            closeModal("quickCaptureModal");
            if (feedback) feedback.style.display = "none";
            window.location.reload();
          }, 700);
        } else {
          if (feedback) {
            feedback.style.display = "block";
            feedback.style.background = "rgba(239, 68, 68, 0.15)";
            feedback.style.color = "#ef4444";
            feedback.textContent = `✗ ${data.message || "Capture failed"}`;
          }
        }
      })
      .catch((err) => {
        console.error("Quick capture error:", err);
        if (feedback) {
          feedback.style.display = "block";
          feedback.style.background = "rgba(239, 68, 68, 0.15)";
          feedback.style.color = "#ef4444";
          feedback.textContent = "✗ Network error submitting capture";
        }
      })
      .finally(() => {
        if (submitBtn) submitBtn.disabled = false;
      });
  };



  // System Vitals Live Polling (every 3s)
  function pollSystemVitals() {
    fetch("/api/vitals")
      .then((r) => r.json())
      .then((v) => {
        if (v && v.uptime) {
          const el = document.getElementById("navVitalUptime");
          if (el) el.textContent = v.uptime;
        }
      })
      .catch(() => {});
  }

  // Deadlines Interactive CRUD
  window.toggleDeadline = function (dlId) {
    fetch(`/api/deadlines/${dlId}/toggle`, { method: "POST" })
      .then((r) => r.json())
      .then((data) => {
        if (data.deadlines) {
          renderDeadlines(data.deadlines);
        } else {
          fetch("/api/deadlines")
            .then((r) => r.json())
            .then((dls) => {
              if (Array.isArray(dls)) renderDeadlines(dls);
            });
        }
        showToast("Event updated");
      })
      .catch((err) => {
        console.error("Failed to toggle deadline", err);
      });
  };

  window.deleteDeadline = function (dlId) {
    fetch(`/api/deadlines/${dlId}`, { method: "DELETE" })
      .then((r) => r.json())
      .then((data) => {
        if (data.deadlines) {
          renderDeadlines(data.deadlines);
        } else {
          fetch("/api/deadlines")
            .then((r) => r.json())
            .then((dls) => {
              if (Array.isArray(dls)) renderDeadlines(dls);
            });
        }
        showToast("Event removed");
      })
      .catch((err) => {
        console.error("Failed to delete deadline", err);
      });
  };

  window.submitNewDeadline = function () {
    const titleInput = document.getElementById("dlTitleInput");
    const courseSelect = document.getElementById("dlCourseSelect");
    const dueDateInput = document.getElementById("dlDueDateInput");

    const title = titleInput ? titleInput.value.trim() : "";
    const course = courseSelect ? courseSelect.value : "";
    const due_date = dueDateInput ? dueDateInput.value : "";

    if (!title) {
      alert("Please enter an event title");
      if (titleInput) titleInput.focus();
      return;
    }

    if (!due_date) {
      alert("Please select a date and time for the event");
      if (dueDateInput) dueDateInput.focus();
      return;
    }

    const submitBtn = document.querySelector("#addDeadlineModal .modal-btn-primary");
    if (submitBtn) {
      submitBtn.disabled = true;
      submitBtn.textContent = "Adding...";
    }

    fetch("/api/deadlines", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title, course, due_date }),
    })
      .then(async (r) => {
        const data = await r.json();
        if (!r.ok || data.status === "error") {
          throw new Error(data.message || "Failed to add event");
        }
        return data;
      })
      .then((data) => {
        if (data.deadlines) {
          renderDeadlines(data.deadlines);
        } else {
          fetch("/api/deadlines")
            .then((r) => r.json())
            .then((dls) => {
              if (Array.isArray(dls)) renderDeadlines(dls);
            });
        }
        closeModal("addDeadlineModal");
        if (titleInput) titleInput.value = "";
        if (dueDateInput) dueDateInput.value = "";
        showToast("Event added successfully");
      })
      .catch((err) => {
        alert(err.message || "Could not add event");
      })
      .finally(() => {
        if (submitBtn) {
          submitBtn.disabled = false;
          submitBtn.textContent = "Add Event";
        }
      });
  };

  function renderDeadlines(deadlines) {
    const container = document.getElementById("deadlinesContainer");
    const badge = document.getElementById("deadlinesCountBadge");
    if (!container) return;

    if (!deadlines || deadlines.length === 0) {
      if (badge) badge.textContent = "0";
      container.innerHTML = `<div class="no-items-card"><p>No events</p></div>`;
      return;
    }

    const active = deadlines.filter((d) => !d.completed);
    const RETENTION_DAYS = 120;
    const cutoffMs = Date.now() - (RETENTION_DAYS * 24 * 60 * 60 * 1000);
    const completed = deadlines.filter((d) => {
      if (!d.completed) return false;
      const compDate = d.completed_at || d.due_date;
      if (!compDate) return true;
      const t = new Date(compDate).getTime();
      return isNaN(t) || t >= cutoffMs;
    });

    if (badge) badge.textContent = active.length;

    // Check if completed drawer was previously open to preserve user state
    const prevDrawer = document.getElementById("completedDeadlinesDrawer");
    const wasOpen = prevDrawer ? prevDrawer.open : false;

    // Sort active ascending by due date (nearest deadline first)
    active.sort((a, b) => {
      const dueA = a.due_date || "9999-99-99T99:99";
      const dueB = b.due_date || "9999-99-99T99:99";
      return dueA.localeCompare(dueB);
    });

    // Sort completed descending by due date (most recently completed first)
    completed.sort((a, b) => {
      const dueA = a.due_date || "9999-99-99T99:99";
      const dueB = b.due_date || "9999-99-99T99:99";
      return dueB.localeCompare(dueA);
    });

    let html = `<div class="active-deadlines-group" id="activeDeadlinesGroup">`;

    if (active.length > 0) {
      html += active
        .map((dl) => `
          <div class="deadline-item" data-id="${escapeHtml(dl.id)}">
            <label class="custom-check-label" title="Mark as Completed">
              <input type="checkbox" class="deadline-checkbox" onchange="toggleDeadline('${escapeHtml(dl.id)}')">
              <span class="custom-check-box"><svg class="custom-check-svg" viewBox="0 0 16 16" fill="none"><path class="custom-check-path" d="M3.5 8L6.2 10.8L12.5 4.5"/></svg></span>
            </label>
            <div class="deadline-info">
              <div class="deadline-title-line">
                ${dl.course ? `<span class="deadline-course-tag">${escapeHtml(dl.course)}</span>` : ''}
                <span class="deadline-title">${escapeHtml(dl.title)}</span>
              </div>
              <span class="deadline-due" data-due="${escapeHtml(dl.due_date || '')}">${dl.due_date ? formatDueDate(dl.due_date) : 'No date'}</span>
            </div>
            <span class="event-countdown" data-due="${escapeHtml(dl.due_date || '')}"></span>
            <button class="delete-dl-btn" onclick="deleteDeadline('${escapeHtml(dl.id)}')" title="Delete">✕</button>
          </div>
        `)
        .join("");
    } else if (completed.length === 0) {
      html += `<div class="no-items-card"><p>No events</p></div>`;
    } else {
      html += `<div class="all-caught-up-card"><span>All active events completed!</span></div>`;
    }

    html += `</div>`;

    if (completed.length > 0) {
      html += `
        <details class="completed-deadlines-accordion" id="completedDeadlinesDrawer" ${wasOpen ? 'open' : ''}>
          <summary class="completed-deadlines-trigger">
            <span>Completed (${completed.length})</span>
            <span class="completed-retention-pill" title="Events stay in completed list for 120 days">120d window</span>
          </summary>
          <div class="completed-deadlines-list">
            ${completed
              .map((dl) => `
                <div class="deadline-item is-done" data-id="${escapeHtml(dl.id)}">
                  <label class="custom-check-label" title="Mark as Incomplete">
                    <input type="checkbox" class="deadline-checkbox" checked onchange="toggleDeadline('${escapeHtml(dl.id)}')">
                    <span class="custom-check-box"><svg class="custom-check-svg" viewBox="0 0 16 16" fill="none"><path class="custom-check-path" d="M3.5 8L6.2 10.8L12.5 4.5"/></svg></span>
                  </label>
                  <div class="deadline-info">
                    <div class="deadline-title-line">
                      ${dl.course ? `<span class="deadline-course-tag">${escapeHtml(dl.course)}</span>` : ''}
                      <span class="deadline-title">${escapeHtml(dl.title)}</span>
                    </div>
                    <span class="deadline-due" data-due="${escapeHtml(dl.due_date || '')}">${dl.due_date ? formatDueDate(dl.due_date) : 'No date'}</span>
                  </div>
                  <button class="delete-dl-btn" onclick="deleteDeadline('${escapeHtml(dl.id)}')" title="Delete">✕</button>
                </div>
              `)
              .join("")}
          </div>
        </details>
      `;
    }

    container.innerHTML = html;
    updateEventCountdowns();
    syncContestButtonStates(deadlines);
  }

  function normalizeTitle(s) {
    if (!s) return "";
    return String(s)
      .replace(/&amp;/g, "&")
      .replace(/&quot;/g, '"')
      .replace(/&#39;/g, "'")
      .replace(/\s+/g, " ")
      .trim()
      .toLowerCase();
  }

  function syncContestButtonStates(deadlines) {
    if (!Array.isArray(deadlines)) return;
    const scheduledTitles = new Set(
      deadlines
        .filter((d) => d && d.title)
        .map((d) => normalizeTitle(d.title))
    );

    document.querySelectorAll(".contest-item").forEach((card) => {
      const rawName = card.dataset.name || card.querySelector(".contest-link")?.textContent || "";
      const contestName = normalizeTitle(rawName);
      const btn = card.querySelector(".contest-add-btn");
      if (!btn) return;

      if (scheduledTitles.has(contestName)) {
        btn.disabled = true;
        btn.textContent = "✓ Added";
        btn.classList.add("od-btn--success");
        btn.title = "Already scheduled in Events";
      } else {
        btn.disabled = false;
        btn.textContent = "+ Event";
        btn.classList.remove("od-btn--success");
        btn.title = "Add to Events";
        if (!btn.getAttribute("onclick")) {
          btn.setAttribute("onclick", "addContestToDeadlines(this, event)");
        }
      }
    });
  }

  function formatDueDate(isoStr) {
    if (!isoStr) return "";
    try {
      const d = new Date(isoStr);
      if (isNaN(d.getTime())) return isoStr;
      const day = d.toLocaleDateString("en-GB", { timeZone: "Asia/Kolkata", day: "numeric", month: "short" });
      const time = d.toLocaleTimeString("en-US", { timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit" });
      return `${day} • ${time}`;
    } catch {
      return isoStr;
    }
  }

  // ============================================================================
  // Gmail Inbox Event Connector (Phase 6)
  // ============================================================================
  function escapeHtml(str) {
    if (!str) return "";
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");
  }

  let inboxState = {
    connected: false,
    configured: false,
    email: "garvmehta441@gmail.com",
    mode: "none",
    lastSynced: null,
    items: [],
  };

  function updateEmailStatusUI() {
    const dot = document.getElementById("emailStatusDot");
    const label = document.getElementById("emailStatusLabel");
    const badge = document.getElementById("emailStatusBadge");
    const subTitle = document.getElementById("inboxSubTitle");

    if (inboxState.connected) {
      if (dot) dot.style.background = "#22c55e";
      if (label) label.textContent = "Synced";
      if (badge) badge.title = `Connected to ${inboxState.email} (${inboxState.mode.toUpperCase()})`;
      if (subTitle) subTitle.textContent = `Event candidates detected from ${inboxState.email}`;
    } else {
      if (dot) dot.style.background = "var(--text-faint)";
      if (label) label.textContent = "Inbox";
      if (badge) badge.title = `Click to connect ${inboxState.email}`;
      if (subTitle) subTitle.textContent = `Connect ${inboxState.email} to scan forwarded academic events`;
    }
  }

  function loadInboxCandidates() {
    fetch("/api/inbox")
      .then((r) => r.json())
      .then((data) => {
        if (!data || data.status !== "ok") return;
        inboxState.connected = !!data.connected;
        inboxState.configured = !!data.configured;
        inboxState.email = data.email_address || "garvmehta441@gmail.com";
        inboxState.mode = data.mode || "none";
        inboxState.lastSynced = data.last_synced;
        inboxState.items = data.items || [];

        updateEmailStatusUI();
        renderInboxPanel(inboxState.items);
      })
      .catch(() => {});
  }

  window.openEmailConfigModal = function () {
    fetch("/api/inbox/config")
      .then((r) => r.json())
      .then((data) => {
        if (data) {
          inboxState.connected = !!data.connected;
          inboxState.configured = !!data.configured;
          inboxState.email = data.email_address || "garvmehta441@gmail.com";
          inboxState.mode = data.mode || "none";
          inboxState.lastSynced = data.last_synced;
        }
        renderModalState();
      })
      .catch(() => {
        renderModalState();
      });

    function renderModalState() {
      const emailInput = document.getElementById("emailConfigEmail");
      const pwInput = document.getElementById("emailConfigPassword");
      const dot = document.getElementById("modalEmailStatusDot");
      const heading = document.getElementById("modalEmailStatusHeading");
      const details = document.getElementById("modalEmailStatusDetails");
      const disconnectBtn = document.getElementById("modalDisconnectBtn");
      const feedback = document.getElementById("emailConfigFeedback");

      if (emailInput) emailInput.value = inboxState.email;
      if (pwInput) pwInput.value = "";
      if (feedback) {
        feedback.style.display = "none";
        feedback.textContent = "";
      }

      if (inboxState.connected) {
        if (dot) dot.style.background = "#22c55e";
        if (heading) heading.textContent = `Connected (${inboxState.mode.toUpperCase()})`;
        const syncText = inboxState.lastSynced ? ` • Synced: ${new Date(inboxState.lastSynced).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}` : "";
        if (details) details.textContent = `${inboxState.email}${syncText}`;
        if (disconnectBtn) disconnectBtn.style.display = "inline-block";
      } else {
        if (dot) dot.style.background = "var(--text-faint)";
        if (heading) heading.textContent = "Not Connected";
        if (details) details.textContent = `Target: ${inboxState.email}`;
        if (disconnectBtn) disconnectBtn.style.display = "none";
      }

      if (typeof window.openModal === "function") {
        window.openModal("emailConfigModal");
      }
    }
  };

  window.submitEmailConfig = function () {
    const emailInput = document.getElementById("emailConfigEmail");
    const pwInput = document.getElementById("emailConfigPassword");
    const saveBtn = document.getElementById("modalSaveEmailBtn");
    const feedback = document.getElementById("emailConfigFeedback");

    const email = (emailInput ? emailInput.value : "").trim();
    const appPassword = (pwInput ? pwInput.value : "").trim();

    if (!appPassword) {
      if (feedback) {
        feedback.style.display = "block";
        feedback.style.background = "rgba(239, 68, 68, 0.15)";
        feedback.style.color = "#ef4444";
        feedback.style.border = "1px solid rgba(239, 68, 68, 0.3)";
        feedback.textContent = "Please enter your 16-character Google App Password.";
      }
      return;
    }

    if (saveBtn) {
      saveBtn.disabled = true;
      saveBtn.textContent = "Verifying...";
    }
    if (feedback) {
      feedback.style.display = "block";
      feedback.style.background = "rgba(59, 130, 246, 0.15)";
      feedback.style.color = "#60a5fa";
      feedback.style.border = "1px solid rgba(59, 130, 246, 0.3)";
      feedback.textContent = "Testing IMAP SSL connection to imap.gmail.com:993...";
    }

    fetch("/api/inbox/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email: email, app_password: appPassword }),
    })
      .then((r) => r.json())
      .then((data) => {
        if (saveBtn) {
          saveBtn.disabled = false;
          saveBtn.textContent = "Connect & Test";
        }
        if (data.status === "ok") {
          if (pwInput) pwInput.value = "";
          if (feedback) {
            feedback.style.display = "block";
            feedback.style.background = "rgba(34, 197, 94, 0.15)";
            feedback.style.color = "#22c55e";
            feedback.style.border = "1px solid rgba(34, 197, 94, 0.3)";
            feedback.textContent = "✓ Connected successfully! Sync complete.";
          }
          loadInboxCandidates();
          setTimeout(() => {
            if (typeof window.closeModal === "function") {
              window.closeModal("emailConfigModal");
            }
          }, 1200);
        } else {
          if (feedback) {
            feedback.style.display = "block";
            feedback.style.background = "rgba(239, 68, 68, 0.15)";
            feedback.style.color = "#ef4444";
            feedback.style.border = "1px solid rgba(239, 68, 68, 0.3)";
            feedback.textContent = data.message || "Failed to connect to Gmail.";
          }
        }
      })
      .catch((err) => {
        if (saveBtn) {
          saveBtn.disabled = false;
          saveBtn.textContent = "Connect & Test";
        }
        if (feedback) {
          feedback.style.display = "block";
          feedback.style.background = "rgba(239, 68, 68, 0.15)";
          feedback.style.color = "#ef4444";
          feedback.style.border = "1px solid rgba(239, 68, 68, 0.3)";
          feedback.textContent = `Connection error: ${err.message || err}`;
        }
      });
  };

  window.disconnectEmail = function () {
    if (!confirm("Are you sure you want to disconnect this email account? Stored credentials will be removed.")) {
      return;
    }
    fetch("/api/inbox/disconnect", { method: "POST" })
      .then((r) => r.json())
      .then((data) => {
        loadInboxCandidates();
        if (typeof window.openEmailConfigModal === "function") {
          window.openEmailConfigModal();
        }
      })
      .catch((err) => console.error("Disconnect email error:", err));
  };

  window.togglePasswordVisibility = function (inputId) {
    const el = document.getElementById(inputId);
    if (!el) return;
    el.type = el.type === "password" ? "text" : "password";
  };

  let activePreviewItem = null;

  function formatCandidateDateDisplay(dateStr) {
    if (!dateStr) return "No date detected";
    try {
      const d = new Date(dateStr);
      if (isNaN(d.getTime())) return dateStr;
      return d.toLocaleString("en-IN", {
        timeZone: "Asia/Kolkata",
        day: "numeric",
        month: "short",
        hour: "numeric",
        minute: "numeric",
        hour12: true,
      }) + " IST";
    } catch (e) {
      return dateStr;
    }
  }

  function cleanSubjectForShortTitle(subj) {
    if (!subj) return "Academic Event";
    let s = subj.replace(/^(Fwd:\s*|Fw:\s*|Re:\s*|\[.*?\]\s*)+/gi, "").trim();
    if (s.length > 60) {
      s = s.substring(0, 57) + "...";
    }
    return s;
  }

  function renderInboxPanel(items) {
    const section = document.getElementById("section-inbox");
    if (!section) return;

    section.style.display = "block";
    const badge = document.getElementById("inboxBadgeCount");
    const emptyState = document.getElementById("inboxEmptyState");
    const container = document.getElementById("inboxListContainer");

    if (!items || items.length === 0) {
      if (badge) badge.textContent = "0";
      if (emptyState) emptyState.style.display = "block";
      if (container) container.innerHTML = "";
      return;
    }

    if (emptyState) emptyState.style.display = "none";
    if (badge) badge.textContent = items.length;
    if (!container) return;

    container.innerHTML = items
      .map((item) => {
        const courseTag = item.course
          ? `<span class="od-tag" style="background: var(--surface-2); font-weight: 600; color: var(--text); font-size: 11px; border-radius: 0;">${escapeHtml(item.course)}</span>`
          : "";
        const categoryTag = item.category && item.category !== "academic"
          ? `<span class="od-tag" style="background: transparent; border: 1px solid var(--line); font-size: 10px; text-transform: uppercase; color: var(--accent); padding: 1px 5px; border-radius: 0;">${escapeHtml(item.category)}</span>`
          : "";
        const formattedDate = item.guessed_date ? `due ${escapeHtml(formatDueDate(item.guessed_date))}` : `<span style="color: var(--amber); font-weight: 500;">date required</span>`;
        return `
          <div class="inbox-item-row od-panel--quiet" data-id="${item.id}">
            <div style="min-width: 0; flex: 1; cursor: pointer;" onclick="previewInboxEmail('${item.id}', event)" title="Click to preview email">
              <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 3px;">
                ${courseTag}
                ${categoryTag}
                <span style="font-weight: 600; font-size: 13px; color: var(--text); overflow: hidden; text-overflow: ellipsis; white-space: nowrap;" title="${escapeHtml(item.subject)}">${escapeHtml(item.subject)}</span>
              </div>
              <div style="font-size: 11.5px; color: var(--text-dim); font-family: var(--font-mono); overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">
                <span>${escapeHtml(item.sender || 'Email')}</span> · <span>${formattedDate}</span>
              </div>
            </div>
            <div style="display: flex; gap: 6px; flex-shrink: 0; align-items: center;">
              <button class="od-btn od-btn--ghost" onclick="previewInboxEmail('${item.id}', event)" title="Preview Email" style="min-height: 26px; padding: 0 8px; font-size: 11px; border-radius: 0;">Preview</button>
              <button class="od-btn od-btn--primary" onclick="openInboxEditModal('${item.id}', event)" title="Edit and Add to Schedule" style="min-height: 26px; padding: 0 10px; font-size: 11px; white-space: nowrap; border-radius: 0;">+ Schedule</button>
              <button class="od-btn od-btn--ghost" onclick="window.dismissInboxItem('${item.id}', event)" title="Dismiss" style="min-height: 26px; padding: 0 6px; font-size: 11px; line-height: 1; border-radius: 0;">✕</button>
            </div>
          </div>
        `;
      })
      .join("");
  }

  let currentInboxViewMode = "formatted";

  function linkifyPlainText(text) {
    if (!text) return "";
    const escaped = escapeHtml(text);
    const urlRegex = /(https?:\/\/[^\s<>'"]+)/gi;
    return escaped.replace(urlRegex, (url) => {
      let cleanUrl = url;
      let trailing = "";
      while (cleanUrl.length > 0 && /[.,;:)\]}>]$/.test(cleanUrl)) {
        trailing = cleanUrl.slice(-1) + trailing;
        cleanUrl = cleanUrl.slice(0, -1);
      }
      return `<a href="${cleanUrl}" target="_blank" rel="noopener noreferrer" class="email-link">${cleanUrl}</a>${trailing}`;
    });
  }

  window.toggleInboxViewMode = function (mode) {
    currentInboxViewMode = mode;
    updateInboxPreviewBodyDisplay();
  };

  function updateInboxPreviewBodyDisplay() {
    if (!activePreviewItem) return;
    const snpEl = document.getElementById("inboxPreviewSnippet");
    const formattedBtn = document.getElementById("inboxViewFormattedBtn");
    const plainBtn = document.getElementById("inboxViewPlainBtn");
    if (!snpEl) return;

    const hasHtml = Boolean(activePreviewItem.html_body && activePreviewItem.html_body.trim());

    if (formattedBtn && plainBtn) {
      if (!hasHtml) {
        formattedBtn.style.opacity = "0.35";
        formattedBtn.style.pointerEvents = "none";
        formattedBtn.title = "No formatted HTML available for this email";
      } else {
        formattedBtn.style.opacity = "1";
        formattedBtn.style.pointerEvents = "auto";
        formattedBtn.removeAttribute("title");
      }

      if (currentInboxViewMode === "formatted" && hasHtml) {
        formattedBtn.style.background = "var(--surface-2)";
        formattedBtn.style.fontWeight = "600";
        plainBtn.style.background = "transparent";
        plainBtn.style.fontWeight = "normal";
      } else {
        plainBtn.style.background = "var(--surface-2)";
        plainBtn.style.fontWeight = "600";
        if (formattedBtn) {
          formattedBtn.style.background = "transparent";
          formattedBtn.style.fontWeight = "normal";
        }
      }
    }

    if (currentInboxViewMode === "formatted" && hasHtml) {
      snpEl.style.whiteSpace = "normal";
      snpEl.innerHTML = activePreviewItem.html_body;
    } else {
      snpEl.style.whiteSpace = "pre-wrap";
      const textContent = (activePreviewItem.body && activePreviewItem.body.trim())
        ? activePreviewItem.body
        : (activePreviewItem.snippet || "(No email preview content available)");
      snpEl.innerHTML = linkifyPlainText(textContent);
    }
  }

  window.previewInboxEmail = function (id, evt) {
    if (evt) {
      evt.preventDefault();
      evt.stopPropagation();
    }
    const localItem = (inboxState.items || []).find((x) => x.id === id);
    if (localItem) {
      populateAndShowPreview(localItem);
    }

    // Always fetch enriched details (attachments + html_body) if not yet present
    if (!localItem || localItem.html_body === undefined || localItem.attachments === undefined) {
      fetch(`/api/inbox/${id}`)
        .then((r) => r.json())
        .then((data) => {
          if (data.status === "ok" && data.item) {
            const idx = (inboxState.items || []).findIndex((x) => x.id === id);
            if (idx !== -1) inboxState.items[idx] = data.item;
            if (activePreviewItem && activePreviewItem.id === id) {
              populateAndShowPreview(data.item);
            }
          }
        })
        .catch(() => {});
    }
  };

  function populateAndShowPreview(item) {
    activePreviewItem = item;
    const subEl = document.getElementById("inboxPreviewSubject");
    const sndEl = document.getElementById("inboxPreviewSender");
    const catEl = document.getElementById("inboxPreviewCategory");
    const confEl = document.getElementById("inboxPreviewConfidence");
    const crsEl = document.getElementById("inboxPreviewCourse");
    const dueEl = document.getElementById("inboxPreviewDueDate");
    const attContainer = document.getElementById("inboxPreviewAttachmentsContainer");
    const attCount = document.getElementById("inboxPreviewAttachmentsCount");
    const attList = document.getElementById("inboxPreviewAttachmentsList");

    if (subEl) subEl.textContent = item.subject || "No Subject";
    if (sndEl) sndEl.textContent = item.sender || "Unknown Sender";
    if (catEl) {
      catEl.textContent = item.category || "academic";
      catEl.style.display = item.category ? "inline-block" : "none";
    }
    if (confEl) {
      confEl.textContent = `[${(item.confidence || "medium").toUpperCase()}]`;
    }
    if (crsEl) {
      crsEl.textContent = item.course || "GENERAL";
      crsEl.style.display = item.course ? "inline-block" : "none";
    }
    if (dueEl) dueEl.textContent = formatCandidateDateDisplay(item.guessed_date);

    // Render Attachments
    const attachments = Array.isArray(item.attachments) ? item.attachments : [];
    if (attContainer && attCount && attList) {
      if (attachments.length > 0) {
        attCount.textContent = attachments.length;
        attList.innerHTML = attachments
          .map((att) => {
            const fname = escapeHtml(att.filename || "attachment");
            const fsize = escapeHtml(att.size_str || (att.size ? `${Math.round(att.size / 1024)} KB` : ""));
            const downloadUrl = `/api/inbox/${encodeURIComponent(item.id)}/attachment/${att.idx}`;
            return `
              <div class="inbox-attachment-item" style="display: flex; justify-content: space-between; align-items: center; padding: 6px 10px; background: rgba(255,255,255,0.03); border: 1px solid var(--line);">
                <div style="display: flex; align-items: center; gap: 8px; min-width: 0;">
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="var(--accent)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="flex-shrink: 0;">
                    <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path>
                    <polyline points="14 2 14 8 20 8"></polyline>
                  </svg>
                  <div style="min-width: 0; display: flex; flex-direction: column;">
                    <span style="font-size: 12px; font-weight: 500; color: var(--text); overflow: hidden; text-overflow: ellipsis; white-space: nowrap;" title="${fname}">${fname}</span>
                    <span style="font-size: 10px; color: var(--text-dim); font-family: var(--font-mono);">${fsize}</span>
                  </div>
                </div>
                <div style="display: flex; align-items: center; gap: 6px; flex-shrink: 0;">
                  <a href="${downloadUrl}" download="${fname}" class="od-btn od-btn--ghost" style="padding: 3px 8px; font-size: 11px; text-decoration: none; border-radius: 0;" title="Download to device">
                    ⬇ Download
                  </a>
                  <button type="button" class="od-btn od-btn--secondary" onclick="saveAttachmentToVaultDirectly('${escapeHtml(item.id)}', ${att.idx}, this)" style="padding: 3px 8px; font-size: 11px; border-radius: 0;" title="Save directly to external 300GB HDD Class Work folder">
                    + Save to Vault
                  </button>
                </div>
              </div>
            `;
          })
          .join("");
        attContainer.style.display = "flex";
      } else {
        attContainer.style.display = "none";
        attList.innerHTML = "";
      }
    }

    // Default to formatted HTML if available, otherwise plain text
    if (item.html_body && item.html_body.trim()) {
      currentInboxViewMode = "formatted";
    } else {
      currentInboxViewMode = "plain";
    }
    updateInboxPreviewBodyDisplay();

    openModal("inboxPreviewModal");
  }

  window.saveAttachmentToVaultDirectly = function (itemId, attIdx, btn) {
    if (!btn) return;
    const originalText = btn.innerHTML;
    btn.disabled = true;
    btn.innerHTML = `<span style="display: inline-block; animation: spin 1s infinite linear;">↻</span> Saving...`;

    fetch(`/api/inbox/${encodeURIComponent(itemId)}/attachment/${attIdx}/save-to-vault`, {
      method: "POST",
      headers: { "Content-Type": "application/json" }
    })
      .then((r) => r.json())
      .then((data) => {
        if (data.status === "ok") {
          btn.innerHTML = `✓ In Vault`;
          btn.style.color = "var(--green, #22c55e)";
          btn.style.borderColor = "var(--green, #22c55e)";
          if (typeof showToast === "function") {
            showToast(`Saved to ${data.vault_path}`, "success");
          }
        } else {
          btn.disabled = false;
          btn.innerHTML = originalText;
          if (typeof showToast === "function") {
            showToast(data.message || "Failed to save to vault", "error");
          }
        }
      })
      .catch((err) => {
        btn.disabled = false;
        btn.innerHTML = originalText;
        if (typeof showToast === "function") {
          showToast("Error saving attachment to vault", "error");
        }
      });
  };

  window.dismissInboxFromPreview = function () {
    if (!activePreviewItem) return;
    const id = activePreviewItem.id;
    closeModal("inboxPreviewModal");
    window.dismissInboxItem(id);
  };

  window.openEditScheduleFromPreview = function () {
    if (!activePreviewItem) return;
    const item = activePreviewItem;
    closeModal("inboxPreviewModal");
    window.openInboxEditModal(item.id);
  };

  window.openInboxEditModal = function (id, evt) {
    if (evt) {
      evt.preventDefault();
      evt.stopPropagation();
    }
    let item = (inboxState.items || []).find((x) => x.id === id);
    if (!item && activePreviewItem && activePreviewItem.id === id) {
      item = activePreviewItem;
    }

    if (!item) {
      fetch(`/api/inbox/${id}`)
        .then((r) => r.json())
        .then((data) => {
          if (data.status === "ok" && data.item) {
            setupEditModalFields(data.item);
          }
        })
        .catch(() => {});
      return;
    }

    setupEditModalFields(item);
  };

  function setupEditModalFields(item) {
    const idInput = document.getElementById("inboxEditItemId");
    const titleInput = document.getElementById("inboxEditTitle");
    const courseInput = document.getElementById("inboxEditCourse");
    const dueInput = document.getElementById("inboxEditDueDate");
    const origSubj = document.getElementById("inboxEditOriginalSubject");
    const feedback = document.getElementById("inboxEditFeedback");

    if (idInput) idInput.value = item.id;
    if (titleInput) titleInput.value = cleanSubjectForShortTitle(item.subject);
    if (courseInput) courseInput.value = item.course || "ACAD";
    if (origSubj) origSubj.textContent = item.subject || "";
    if (feedback) {
      feedback.style.display = "none";
      feedback.textContent = "";
    }

    if (dueInput) {
      let val = "";
      if (item.guessed_date) {
        const d = new Date(item.guessed_date);
        if (!isNaN(d.getTime())) {
          const yr = d.getFullYear();
          const mo = String(d.getMonth() + 1).padStart(2, "0");
          const da = String(d.getDate()).padStart(2, "0");
          const hr = String(d.getHours()).padStart(2, "0");
          const mi = String(d.getMinutes()).padStart(2, "0");
          val = `${yr}-${mo}-${da}T${hr}:${mi}`;
        }
      }
      dueInput.value = val;
    }

    openModal("inboxEditScheduleModal");
  }

  window.submitInboxEditSchedule = function (evt) {
    if (evt) evt.preventDefault();
    const idInput = document.getElementById("inboxEditItemId");
    const titleInput = document.getElementById("inboxEditTitle");
    const courseInput = document.getElementById("inboxEditCourse");
    const dueInput = document.getElementById("inboxEditDueDate");
    const feedback = document.getElementById("inboxEditFeedback");
    const btn = document.getElementById("btnConfirmInboxEdit");

    if (!idInput || !idInput.value) return;
    const id = idInput.value;
    const title = titleInput ? titleInput.value.trim() : "";
    const course = courseInput ? courseInput.value.trim().toUpperCase() : "ACAD";
    const rawDueDate = dueInput ? dueInput.value : "";

    if (!title) {
      if (feedback) {
        feedback.style.display = "block";
        feedback.style.color = "#ff5555";
        feedback.textContent = "Please provide an event title.";
      }
      return;
    }

    if (!rawDueDate) {
      if (feedback) {
        feedback.style.display = "block";
        feedback.style.color = "#ff5555";
        feedback.textContent = "Please select a due date and time.";
      }
      return;
    }

    const dueIso = rawDueDate.length === 16 ? `${rawDueDate}:00+05:30` : rawDueDate;

    if (btn) {
      btn.disabled = true;
      btn.textContent = "Scheduling...";
    }

    fetch(`/api/inbox/${id}/save`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title: title,
        course: course,
        due_date: dueIso,
      }),
    })
      .then((r) => r.json())
      .then((data) => {
        if (btn) {
          btn.disabled = false;
          btn.textContent = "Confirm & Add Event";
        }
        if (data.status === "ok") {
          closeModal("inboxEditScheduleModal");
          loadInboxCandidates();
          fetch("/api/deadlines")
            .then((r) => r.json())
            .then((dls) => {
              if (Array.isArray(dls)) renderDeadlines(dls);
            });
          if (typeof showToast === "function") showToast("Event saved to schedule");
        } else {
          if (feedback) {
            feedback.style.display = "block";
            feedback.style.color = "#ff5555";
            feedback.textContent = data.message || "Failed to save event";
          }
        }
      })
      .catch((err) => {
        if (btn) {
          btn.disabled = false;
          btn.textContent = "Confirm & Add Event";
        }
        console.error("Save inbox item failed", err);
      });
  };

  window.saveInboxItem = function (id) {
    window.openInboxEditModal(id);
  };

  window.dismissInboxItem = function (id, evt) {
    if (evt) {
      evt.preventDefault();
      evt.stopPropagation();
    }
    fetch(`/api/inbox/${id}/dismiss`, { method: "POST" })
      .then((r) => r.json())
      .then((data) => {
        if (data.status === "ok") {
          loadInboxCandidates();
          if (typeof showToast === "function") showToast("Inbox candidate dismissed");
        }
      })
      .catch((err) => console.error("Dismiss inbox item failed", err));
  };

  window.syncInboxGmail = function () {
    const btn = document.getElementById("inboxSyncBtn");
    const spinner = document.getElementById("inboxSyncSpinner");
    const label = document.getElementById("inboxSyncLabel");
    const modalBtn = document.getElementById("modalSyncNowBtn");
    const feedback = document.getElementById("emailConfigFeedback");

    if (btn) btn.disabled = true;
    if (spinner) spinner.style.display = "inline-block";
    if (label) label.textContent = "Syncing...";
    if (modalBtn) {
      modalBtn.disabled = true;
      modalBtn.textContent = "Syncing...";
    }

    fetch("/api/inbox/sync", { method: "POST" })
      .then((r) => r.json())
      .then((data) => {
        if (btn) btn.disabled = false;
        if (spinner) spinner.style.display = "none";
        if (label) label.textContent = "Sync";
        if (modalBtn) {
          modalBtn.disabled = false;
          modalBtn.textContent = "Sync Now";
        }
        if (data.status === "ok") {
          if (feedback) {
            feedback.style.display = "block";
            feedback.style.background = "rgba(34, 197, 94, 0.15)";
            feedback.style.color = "#22c55e";
            feedback.style.border = "1px solid rgba(34, 197, 94, 0.3)";
            feedback.textContent = `✓ ${data.message || "Synced successfully."}`;
          }
          loadInboxCandidates();
          const count = (data.candidates && data.candidates.length) || (data.count !== undefined ? data.count : 0);
          const msg = count > 0 ? `✓ Inbox synced: ${count} event candidates` : "✓ Inbox synced: up to date";
          if (typeof showToast === "function") showToast(msg);
        } else {
          if (feedback) {
            feedback.style.display = "block";
            feedback.style.background = "rgba(239, 68, 68, 0.15)";
            feedback.style.color = "#ef4444";
            feedback.style.border = "1px solid rgba(239, 68, 68, 0.3)";
            feedback.textContent = data.message || "Email sync failed. Please check your credentials.";
          }
          if (typeof showToast === "function") showToast(data.message || "Email sync failed", "error");
        }
      })
      .catch((err) => {
        if (btn) btn.disabled = false;
        if (spinner) spinner.style.display = "none";
        if (label) label.textContent = "Sync";
        if (modalBtn) {
          modalBtn.disabled = false;
          modalBtn.textContent = "Sync Now";
        }
        if (feedback) {
          feedback.style.display = "block";
          feedback.style.background = "rgba(239, 68, 68, 0.15)";
          feedback.style.color = "#ef4444";
          feedback.style.border = "1px solid rgba(239, 68, 68, 0.3)";
          feedback.textContent = `Sync error: ${err.message || err}`;
        }
        if (typeof showToast === "function") showToast("Error connecting to email", "error");
      });
  };

  // Live countdown updater for events
  function updateEventCountdowns() {
    const countdownEls = document.querySelectorAll(".event-countdown[data-due]");
    const now = new Date();
    countdownEls.forEach((el) => {
      const item = el.closest(".deadline-item");
      if (item && item.classList.contains("is-done")) {
        el.textContent = "";
        el.classList.remove("is-overdue", "is-urgent");
        item.classList.remove("is-overdue");
        return;
      }
      const due = el.getAttribute("data-due");
      if (!due) { el.textContent = ""; return; }
      const dueDate = new Date(due);
      if (isNaN(dueDate.getTime())) { el.textContent = ""; return; }

      const diffMs = dueDate - now;

      if (diffMs <= 0) {
        // Overdue
        el.textContent = "OVERDUE";
        el.classList.add("is-overdue");
        el.classList.remove("is-urgent");
        if (item) item.classList.add("is-overdue");
      } else {
        el.classList.remove("is-overdue");
        if (item) item.classList.remove("is-overdue");
        const totalMins = Math.floor(diffMs / 60000);
        const days = Math.floor(totalMins / 1440);
        const hrs = Math.floor((totalMins % 1440) / 60);
        const mins = totalMins % 60;

        let parts = [];
        if (days > 0) parts.push(`${days}d`);
        if (hrs > 0) parts.push(`${hrs}h`);
        parts.push(`${mins}m`);
        el.textContent = parts.join(" ");

        // Urgent if less than 24 hours
        if (diffMs < 86400000) {
          el.classList.add("is-urgent");
        } else {
          el.classList.remove("is-urgent");
        }
      }
    });
  }

  // Tick event countdowns every 30 seconds
  updateEventCountdowns();
  if (window.ticker) {
    window.ticker.subscribe(updateEventCountdowns, 30000);
  } else {
    setInterval(updateEventCountdowns, 30000);
  }

  // CP Handle setup & Live CF Stats
  let lastSolvedToday = null;

  function updateCfDisplay(data) {
    if (!data || data.error) return;

    const streakEl = document.getElementById("cfStreakVal");
    if (streakEl && data.streak_days !== undefined) {
      streakEl.textContent = `${data.streak_days}d streak`;
    }

    const dailyEl = document.getElementById("cfDailyVal");
    if (dailyEl && data.solved_today !== undefined && data.target_today !== undefined) {
      const newText = `${data.solved_today}/${data.target_today} today`;
      if (dailyEl.textContent !== newText) {
        dailyEl.textContent = newText;
        if (lastSolvedToday !== null && data.solved_today > lastSolvedToday) {
          const pill = dailyEl.closest(".gamer-daily-pill");
          if (pill) {
            pill.classList.add("pulse-glow");
            setTimeout(() => pill.classList.remove("pulse-glow"), 3000);
          }
        }
      }
      lastSolvedToday = data.solved_today;
    }

    const rankPill = document.querySelector(".cf-rank-pill");
    if (rankPill && data.rank) {
      rankPill.textContent = data.rank;
      rankPill.className = `cf-rank-pill rank-${data.rank.toLowerCase()}`;
    }

    const handleName = document.querySelector(".cf-handle-name");
    if (handleName && data.handle) {
      handleName.textContent = data.handle;
    }

    const ratingVal = document.querySelector(".cf-rating-val");
    if (ratingVal && data.rating !== undefined) {
      ratingVal.textContent = `(${data.rating})`;
    }

    const lvlBadge = document.querySelector(".level-badge");
    if (lvlBadge && data.level) {
      lvlBadge.textContent = `LVL ${data.level}`;
    }

    const xpFill = document.querySelector(".xp-bar-fill");
    if (xpFill && data.xp_current !== undefined) {
      const pct = Math.min(100, Math.round(((data.xp_current % 100) / 100) * 100));
      xpFill.style.width = `${pct}%`;
    }

    const xpLabel = document.querySelector(".xp-label");
    if (xpLabel && data.total_solved !== undefined) {
      xpLabel.textContent = `${data.total_solved} solved ↗`;
    }

    if (data.solved_today !== undefined) {
      syncCpCommitmentWithStats(data.solved_today);
    }
  }

  function pollCfStats(force = false) {
    const url = force ? "/api/cf-stats?force=1" : "/api/cf-stats";
    fetch(url)
      .then((r) => r.json())
      .then((data) => {
        updateCfDisplay(data);
      })
      .catch(() => {});
  }

  window.syncCfStats = function () {
    const btn = document.getElementById("cfSyncBtn");
    let icon = btn ? btn.querySelector(".sync-svg-icon, svg") : null;
    if (btn && !icon) {
      btn.innerHTML = `<svg class="sync-svg-icon sync-icon" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
        <path d="M21.5 2v6h-6M2.5 22v-6h6M2 11.5a10 10 0 0 1 18.8-4.3M22 12.5a10 10 0 0 1-18.8 4.2"/>
      </svg>`;
      icon = btn.querySelector("svg");
    }

    if (btn) btn.disabled = true;
    if (icon) icon.classList.add("spinning");

    fetch("/api/refresh-cf", { method: "POST" })
      .then(() => fetch("/api/cf-stats"))
      .then((r) => r.json())
      .then((data) => {
        updateCfDisplay(data);
      })
      .catch((err) => {
        console.error("Sync error:", err);
      })
      .finally(() => {
        if (btn) btn.disabled = false;
        if (icon) icon.classList.remove("spinning");
      });
  };

  window.saveCfHandle = function () {
    const input = document.getElementById("cfHandleInput");
    if (!input) return;
    const handle = input.value.trim();
    if (!handle) return;

    fetch("/api/cf-handle", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ handle: handle }),
    })
      .then((r) => r.json())
      .then(() => {
        window.location.reload();
      });
  };

  window.promptCfHandle = function () {
    const cur = prompt("Enter your Codeforces Handle (e.g. garvmehta991):");
    if (cur !== null && cur.trim()) {
      fetch("/api/cf-handle", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ handle: cur.trim() }),
      })
        .then((r) => r.json())
        .then(() => {
          window.location.reload();
        });
    }
  };

  // Trigger Contest Background Refresh
  window.triggerContestRefresh = function () {
    const btn = document.getElementById("refreshBtn");
    if (btn) {
      btn.disabled = true;
      btn.textContent = "Syncing...";
    }
    fetch("/api/refresh-contests", { method: "POST" })
      .then((r) => r.json())
      .then(() => {
        setTimeout(() => {
          window.location.reload();
        }, 1200);
      })
      .catch(() => {
        if (btn) {
          btn.disabled = false;
          btn.textContent = "Sync Now";
        }
      });
  };

  // Dynamic platform count updater
  function updatePlatformCountBadges() {
    let cf = 0, cc = 0, ac = 0;
    document.querySelectorAll(".contest-item").forEach((card) => {
      const plat = card.dataset.platform;
      if (plat === "codeforces") cf++;
      else if (plat === "codechef") cc++;
      else if (plat === "atcoder") ac++;
    });
    const cfEl = document.getElementById("cntNumCF");
    const ccEl = document.getElementById("cntNumCC");
    const acEl = document.getElementById("cntNumAC");
    if (cfEl) cfEl.textContent = cf;
    if (ccEl) ccEl.textContent = cc;
    if (acEl) acEl.textContent = ac;
  }

  // Directly add contest to Event Manager (Deadlines)
  window.addContestToDeadlines = function (btn, evt) {
    if (evt) {
      evt.preventDefault();
      evt.stopPropagation();
    }
    const card = btn.closest(".contest-item");
    if (!card) return;

    const name = card.dataset.name || card.querySelector(".contest-link")?.textContent?.trim() || "Contest";
    const plat = (card.dataset.platform || "CONTEST").toUpperCase();
    const epochSec = parseInt(card.dataset.startEpoch, 10);

    let dueIso = "";
    if (epochSec && !isNaN(epochSec)) {
      const dt = new Date(epochSec * 1000);
      dueIso = dt.toISOString();
    } else {
      dueIso = new Date().toISOString();
    }

    btn.disabled = true;
    btn.textContent = "Adding...";

    fetch("/api/deadlines", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title: name,
        course: plat,
        due_date: dueIso,
      }),
    })
      .then((r) => r.json())
      .then((data) => {
        if (data.status === "success" || data.deadline) {
          btn.disabled = true;
          btn.textContent = "✓ Added";
          btn.classList.add("od-btn--success");
          btn.title = "Already scheduled in Events";
          if (Array.isArray(data.deadlines)) {
            renderDeadlines(data.deadlines);
          } else {
            fetch("/api/deadlines")
              .then((r) => r.json())
              .then((dls) => {
                if (Array.isArray(dls)) renderDeadlines(dls);
              });
          }
          if (data.already_exists) {
            if (typeof showToast === "function") showToast("Contest already in Events");
          } else {
            if (typeof showToast === "function") showToast(`Added ${plat} contest to Events`);
          }
        } else {
          btn.disabled = false;
          btn.textContent = "+ Event";
          if (typeof showToast === "function") showToast(data.message || "Failed to add contest");
        }
      })
      .catch((err) => {
        btn.disabled = false;
        btn.textContent = "+ Event";
        console.error("Add contest to deadlines failed", err);
      });
  };

  // Modals
  window.openModal = function (modalId) {
    const m = document.getElementById(modalId);
    if (m) {
      m.classList.add("active");
      const firstInput = m.querySelector("input:not([type=hidden]), select, textarea");
      if (firstInput) {
        setTimeout(() => firstInput.focus(), 60);
      }
    }
  };

  window.closeModal = function (modalId) {
    const m = document.getElementById(modalId);
    if (m) {
      m.classList.remove("active");
      if (modalId === "addDeadlineModal") {
        const titleInput = document.getElementById("dlTitleInput");
        const dueDateInput = document.getElementById("dlDueDateInput");
        if (titleInput) titleInput.value = "";
        if (dueDateInput) dueDateInput.value = "";
      }
    }
  };

  // Toast Notification System
  function showToast(message, type = "success") {
    let container = document.getElementById("kioskToastContainer");
    if (!container) {
      container = document.createElement("div");
      container.id = "kioskToastContainer";
      container.className = "kiosk-toast-container";
      document.body.appendChild(container);
    }
    const toast = document.createElement("div");
    toast.className = `kiosk-toast toast-${type}`;
    toast.innerHTML = `<span class="toast-icon">${type === 'success' ? '✓' : 'ℹ'}</span><span class="toast-msg">${message}</span>`;
    container.appendChild(toast);

    requestAnimationFrame(() => {
      toast.classList.add("toast-show");
    });

    setTimeout(() => {
      toast.classList.remove("toast-show");
      toast.classList.add("toast-hide");
      setTimeout(() => toast.remove(), 250);
    }, 2500);
  }
  window.showToast = showToast;

  // Setup platform filter buttons
  function setupPlatformFilters() {
    updatePlatformCountBadges();
    document.querySelectorAll(".filter-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".filter-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        activePlatformFilter = btn.dataset.platform;

        document.querySelectorAll(".contest-item").forEach((card) => {
          const plat = card.dataset.platform;
          card.style.display = (activePlatformFilter === "all" || plat === activePlatformFilter) ? "flex" : "none";
        });
      });
    });
  }



  // ==========================================================================
  // Intern Season Countdown
  // ==========================================================================
  function initInternCountdown() {
    const warRoom = document.getElementById("internWarRoom");
    if (!warRoom) return;

    function tick() {
      const targetStr = warRoom.dataset.targetDate || "2027-08-01T00:00:00+05:30";
      const targetTime = new Date(targetStr).getTime();
      const now = new Date().getTime();
      const diff = Math.max(0, targetTime - now);

      const days = Math.floor(diff / (1000 * 60 * 60 * 24));
      const hours = Math.floor((diff % (1000 * 60 * 60 * 24)) / (1000 * 60 * 60));
      const mins = Math.floor((diff % (1000 * 60 * 60)) / (1000 * 60));
      const secs = Math.floor((diff % (1000 * 60)) / 1000);

      const elDays = document.getElementById("warRoomDays");
      const elHours = document.getElementById("warRoomHours");
      const elMins = document.getElementById("warRoomMins");
      const elSecs = document.getElementById("warRoomSecs");

      if (elDays) elDays.textContent = String(days).padStart(3, "0");
      if (elHours) elHours.textContent = String(hours).padStart(2, "0");
      if (elMins) elMins.textContent = String(mins).padStart(2, "0");
      if (elSecs) elSecs.textContent = String(secs).padStart(2, "0");

      const digitsWrap = document.querySelector(".countdown-digits-wrap");
      if (digitsWrap) {
        if (days === 0 && diff > 0) {
          digitsWrap.classList.add("is-urgent");
        } else {
          digitsWrap.classList.remove("is-urgent");
        }
      }
    }

    tick();
    if (window.ticker) {
      window.ticker.subscribe(tick, 1000);
    } else {
      setInterval(tick, 1000);
    }
  }

  // ==========================================================================
  // Daily Ritual & Commitments (Delegated to GlobalTimer)
  // ==========================================================================
  function updateCommitmentsUI() {
    if (window.GlobalTimer && typeof window.GlobalTimer.syncRitualTrayUI === "function") {
      window.GlobalTimer.syncRitualTrayUI();
    }
  }
  window.updateCommitmentsUI = updateCommitmentsUI;

  window.scrollToDailyPuzzle = function (e) {
    if (e) e.preventDefault();
    const puzzleCard = document.getElementById("puzzleWidgetCard");
    if (puzzleCard) {
      puzzleCard.scrollIntoView({ behavior: "smooth", block: "center" });
      puzzleCard.classList.add("puzzle-highlight-pulse");
      setTimeout(() => puzzleCard.classList.remove("puzzle-highlight-pulse"), 2500);
    }
  };

  function syncCpCommitmentWithStats(solvedToday) {
    if (typeof solvedToday === "number" && solvedToday >= 3 && window.GlobalTimer) {
      const data = window.GlobalTimer.loadRitualCommitments();
      if (!data.cp) {
        data.cp = true;
        window.GlobalTimer.saveRitualCommitments(data);
        window.GlobalTimer.syncRitualTrayUI();
      }
    }
  }

  // Init
  document.addEventListener("DOMContentLoaded", () => {
    const ttElem = document.getElementById("timetableData");
    if (ttElem) {
      try { timetableGridData = JSON.parse(ttElem.textContent); } catch (e) {}
    }

    const cElem = document.getElementById("coursesData");
    if (cElem) {
      try { coursesData = JSON.parse(cElem.textContent); } catch (e) {}
    }

    setupPlatformFilters();

    // Custom Circular Checkbox SVG Injector
    if (typeof window.injectCustomCheckboxes === 'function') {
      window.injectCustomCheckboxes();
    }

    // War Room Features
    initInternCountdown();
    updateCommitmentsUI();

    // Modal backdrop click and keydown handling
    document.querySelectorAll(".modal-overlay").forEach((overlay) => {
      overlay.addEventListener("click", (e) => {
        if (e.target === overlay) {
          overlay.classList.remove("active");
        }
      });
    });

    if (window.keyRegistry) {
      window.keyRegistry.register({
        combo: "escape",
        priority: 75,
        scope: "modal",
        handler: () => {
          let consumed = false;
          if (typeof window.closeDailyRitualTray === "function") {
            const rt = document.getElementById("dailyRitualTray");
            if (rt && rt.classList.contains("open")) {
              window.closeDailyRitualTray();
              consumed = true;
            }
          }
          const activeModals = document.querySelectorAll(".modal-overlay.active, .modal-overlay.open");
          if (activeModals.length > 0) {
            activeModals.forEach((m) => {
              m.classList.remove("active", "open");
            });
            consumed = true;
          }
          return consumed;
        }
      });
    } else {
      window.addEventListener("keydown", (e) => {
        if (e.key === "Escape") {
          if (typeof window.closeDailyRitualTray === "function") {
            window.closeDailyRitualTray();
          }
          document.querySelectorAll(".modal-overlay.active, .modal-overlay.open").forEach((m) => {
            m.classList.remove("active", "open");
          });
        }
      });
    }

    const addDlModal = document.getElementById("addDeadlineModal");
    if (addDlModal) {
      addDlModal.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && !e.shiftKey) {
          e.preventDefault();
          window.submitNewDeadline();
        }
      });
    }

    const qcModal = document.getElementById("quickCaptureModal");
    if (qcModal) {
      qcModal.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && !e.shiftKey) {
          e.preventDefault();
          window.submitQuickCapture();
        }
      });
    }

    function initDailyQuote() {
      const quoteBlock = document.getElementById("countdownQuoteBlock");
      const quoteEl = document.getElementById("dailyQuoteText");
      const authorEl = document.getElementById("dailyQuoteAuthor");
      if (!quoteEl || !authorEl) return;

      function updateQuoteDisplay(text, author, animate = false) {
        if (!text) return;
        const cleanText = text.replace(/^"|"$/g, "").trim();
        const cleanAuthor = (author || "Unknown").replace(/^—\s*/, "").trim();

        if (animate && quoteBlock) {
          quoteBlock.style.transition = "opacity 0.2s ease";
          quoteBlock.style.opacity = "0.3";
          setTimeout(() => {
            quoteEl.textContent = `"${cleanText}"`;
            authorEl.textContent = `— ${cleanAuthor}`;
            quoteBlock.style.opacity = "1";
          }, 180);
        } else {
          quoteEl.textContent = `"${cleanText}"`;
          authorEl.textContent = `— ${cleanAuthor}`;
        }
      }

      function fetchDailyQuote(forceRefresh = false) {
        if (quoteBlock && forceRefresh) quoteBlock.classList.add("is-loading");
        const url = forceRefresh ? "/api/quote/refresh" : "/api/quote";
        const method = forceRefresh ? "POST" : "GET";

        fetch(url, {
          method: method,
          headers: { "Accept": "application/json" }
        })
          .then((r) => r.ok ? r.json() : null)
          .then((data) => {
            if (data && data.text) {
              updateQuoteDisplay(data.text, data.author, forceRefresh);
              try {
                localStorage.setItem("omnidash_cached_quote", JSON.stringify({
                  text: data.text,
                  author: data.author,
                  date: data.date || new Date().toISOString().slice(0, 10)
                }));
              } catch (_) {}
            }
          })
          .catch(() => {
            try {
              const cached = JSON.parse(localStorage.getItem("omnidash_cached_quote"));
              if (cached && cached.text && !quoteEl.textContent.trim()) {
                updateQuoteDisplay(cached.text, cached.author, false);
              }
            } catch (_) {}
          })
          .finally(() => {
            if (quoteBlock) quoteBlock.classList.remove("is-loading");
          });
      }

      // Sync with server daily quote
      fetchDailyQuote(false);

      // Interactive on-click refresh: clicking the quote block gets a brand new quote
      if (quoteBlock && !quoteBlock._hasQuoteListener) {
        quoteBlock._hasQuoteListener = true;
        quoteBlock.style.cursor = "pointer";
        quoteBlock.setAttribute("title", "Daily Quote • Click to get a new quote");
        quoteBlock.addEventListener("click", () => {
          fetchDailyQuote(true);
        });
        quoteBlock.addEventListener("keydown", (e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            fetchDailyQuote(true);
          }
        });
      }

      window.refreshDailyQuote = () => fetchDailyQuote(true);
    }

    // Ensure comfortable scroll bounds for right side column lists on desktop
    function syncDashboardColumnHeights() {
      const sideCol = document.querySelector(".dashboard-side-column");
      const dlList = document.getElementById("deadlinesContainer");
      const cntList = document.getElementById("contestsListContainer");
      if (!sideCol) return;

      sideCol.style.height = "";
      sideCol.style.maxHeight = "";

      if (window.innerWidth <= 768) {
        if (dlList) dlList.style.maxHeight = "";
        if (cntList) cntList.style.maxHeight = "";
        return;
      }

      if (dlList) {
        dlList.style.maxHeight = "300px";
        dlList.style.overflowY = "auto";
      }
      if (cntList) {
        cntList.style.maxHeight = "480px";
        cntList.style.overflowY = "auto";
      }
    }

    syncDashboardColumnHeights();
    window.addEventListener("resize", syncDashboardColumnHeights);
    if (typeof ResizeObserver !== "undefined") {
      const ttEl = document.getElementById("section-timetable");
      if (ttEl) {
        new ResizeObserver(syncDashboardColumnHeights).observe(ttEl);
      }
    }

  let eventSource = null;
  let sseConnected = false;

  function initEventStream() {
    if (!window.EventSource) return;

    try {
      eventSource = new EventSource("/api/stream");

      eventSource.onopen = function () {
        sseConnected = true;
      };

      eventSource.addEventListener("vitals", function (e) {
        try {
          const v = JSON.parse(e.data);
          if (v && v.uptime) {
            const el = document.getElementById("navVitalUptime");
            if (el) el.textContent = v.uptime;
          }
          if (window.bus) window.bus.emit("stream:vitals", v);
        } catch (err) {}
      });

      eventSource.addEventListener("cfstats", function (e) {
        try {
          const data = JSON.parse(e.data);
          updateCfDisplay(data);
          if (window.bus) window.bus.emit("stream:cfstats", data);
        } catch (err) {}
      });

      eventSource.addEventListener("contests", function (e) {
        try {
          const data = JSON.parse(e.data);
          updateContestsDisplay(data);
          if (window.bus) window.bus.emit("stream:contests", data);
        } catch (err) {}
      });

      eventSource.addEventListener("ritual", function (e) {
        try {
          const data = JSON.parse(e.data);
          if (window.GlobalTimer && typeof window.GlobalTimer.syncRitualTrayUI === "function") {
            window.GlobalTimer.syncRitualTrayUI();
          }
          if (window.bus) window.bus.emit("stream:ritual", data);
        } catch (err) {}
      });

      eventSource.addEventListener("timersummary", function (e) {
        try {
          const data = JSON.parse(e.data);
          if (window.bus) window.bus.emit("stream:timersummary", data);
        } catch (err) {}
      });

      eventSource.onerror = function () {
        sseConnected = false;
      };
    } catch (err) {
      console.warn("EventSource init failed", err);
      sseConnected = false;
    }
  }

    initDailyQuote();
    updateClock();
    if (window.ticker) {
      window.ticker.subscribe(updateClock, 1000);
    } else {
      setInterval(updateClock, 1000);
    }

    // Initial first-paint fetch and live SSE stream subscription
    pollSystemVitals();
    pollCfStats(false);
    loadInboxCandidates();
    initEventStream();

    // 60s fallback poll (runs if SSE is disconnected OR tab was hidden)
    const fallbackPoll = () => {
      if (!sseConnected || document.hidden) {
        pollSystemVitals();
        pollCfStats(false);
      }
    };
    if (window.ticker) {
      window.ticker.subscribe(fallbackPoll, 60000);
    } else {
      setInterval(fallbackPoll, 60000);
    }
  });
})();
