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
  let selectedMobileDay = "Today";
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

  let lastGreetingMinute = -1;
  function updateDashboardGreeting(ist) {
    const greetingEl = document.getElementById("dashboardGreeting");
    if (!greetingEl) return;

    const curMin = ist.getHours() * 60 + ist.getMinutes();
    if (curMin === lastGreetingMinute) return;
    lastGreetingMinute = curMin;

    const hour = ist.getHours();
    let streakDays = 0;
    const streakEl = document.getElementById("commitmentsStreakDays");
    if (streakEl) {
      const match = streakEl.textContent.match(/(\d+)/);
      if (match) streakDays = parseInt(match[1], 10);
    }

    const variants = [];

    if (streakDays >= 7) {
      variants.push(
        `${streakDays}-day streak. Pure mechanical discipline. Keep the chain unbroken.`,
        `${streakDays} days without missing a sprint. The compound interest is stacking.`
      );
    } else if (streakDays >= 3) {
      variants.push(
        `Day ${streakDays} streak. The momentum is real — don't blow it now.`,
        `${streakDays}-day rhythm established. Execute the 4 sprints.`
      );
    }

    if (hour >= 0 && hour < 5) {
      variants.push(
        "Either you're building an exchange or your sleep schedule is cooked.",
        "Nothing good happens after 2 AM, except zero-latency code.",
        "Late-night terminal session. Don't push straight to prod."
      );
    } else if (hour >= 5 && hour < 12) {
      variants.push(
        "Caffeine loaded. Time to pretend we enjoy DP state transitions.",
        "The market is indifferent to your feelings. Your compiler is too.",
        "Morning session. Clear the memory buffer and get after it."
      );
    } else if (hour >= 12 && hour < 17) {
      variants.push(
        "Midday slump. Push through before the brain fog catches up.",
        "Optimal memory bandwidth achieved. Don't waste it on tab hopping.",
        "Afternoon engineering block. High focus, zero distractions."
      );
    } else {
      variants.push(
        "Evening sprint. Close out the 4 rituals before dinner calls.",
        "The clock is ticking. One more clean AC won't hurt.",
        "Nightfall protocols active. Lock in the daily quota."
      );
    }

    const seed = (ist.getDate() * 24 + hour) % variants.length;
    greetingEl.textContent = variants[seed];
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
          const todayLogs = (window.attendanceSummary && window.attendanceSummary.today_logs) || {};
          const isAttended = todayLogs[course + "_" + activeSlot.id] === "attended";

          if (isAttended) {
            activeCell.classList.add("is-slot-attended");
          } else {
            activeCell.classList.remove("is-slot-attended");
          }

          let attBadge = activeCell.querySelector(".live-cell-att-badge");
          if (!attBadge) {
            attBadge = document.createElement("button");
            attBadge.className = `live-cell-att-badge ${isAttended ? 'is-attended' : ''}`;
            attBadge.textContent = isAttended ? "✓" : "+";
            attBadge.title = isAttended ? "Attended (click to toggle)" : "Log Attendance";
            attBadge.onclick = (e) => {
              e.stopPropagation();
              window.toggleCurrentSlotAttendance(course, activeSlot.id);
            };
            activeCell.appendChild(attBadge);
          } else {
            attBadge.className = `live-cell-att-badge ${isAttended ? 'is-attended' : ''}`;
            attBadge.textContent = isAttended ? "✓" : "+";
            attBadge.title = isAttended ? "Attended (click to toggle)" : "Log Attendance";
          }

          if (statusPill) {
            statusPill.innerHTML = `
              <span class="live-pulse-dot"></span>
              <span><strong>Now:</strong> ${course}</span>
              <button class="live-att-btn ${isAttended ? 'is-attended' : ''}" onclick="event.stopPropagation(); window.toggleCurrentSlotAttendance('${course}', '${activeSlot.id}')" title="Tap to toggle attendance for current class">
                ${isAttended ? '✓ Attended' : '+ Mark Attended'}
              </button>
            `;
          }
        }
      }

      document.querySelectorAll(".day-feed-card").forEach((card) => {
        if (card.dataset.slotId === activeSlot.id && (selectedMobileDay === "Today" || selectedMobileDay === dayName)) {
          card.classList.add("active-slot-feed");
        } else {
          card.classList.remove("active-slot-feed");
        }
      });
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
   * Mobile Day Timeline Feed
   */
  function renderMobileDayFeed() {
    const feedContainer = document.getElementById("mobileDayFeed");
    const gridWrap = document.getElementById("tableGridWrap");
    if (!feedContainer || !timetableGridData.length) return;

    if (selectedMobileDay === "Grid") {
      feedContainer.style.display = "none";
      if (gridWrap) {
        gridWrap.style.display = "block";
        gridWrap.classList.remove("mobile-table-hidden");
      }
      return;
    }

    feedContainer.style.display = "flex";
    if (gridWrap) {
      gridWrap.style.display = "none";
      gridWrap.classList.add("mobile-table-hidden");
    }

    const ist = getISTDate();
    let todayName = DAYS_ORDER[ist.getDay()];
    if (simDay) todayName = simDay;

    let targetDay = selectedMobileDay;
    if (targetDay === "Today") {
      targetDay = WEEKDAYS.includes(todayName) ? todayName : "Monday";
    }

    let cardsHtml = "";

    timetableGridData.forEach((row) => {
      const slot = row.slot;
      const cell = row.cells[targetDay] || { type: "EMPTY" };
      const courseInfo = coursesData[cell.course] || {};
      const courseUrl = courseInfo.url || "";

      if (slot.is_lunch || cell.type === "LUNCH") {
        cardsHtml += `
          <div class="day-feed-lunch" data-slot-id="${slot.slot_id}">
            <span>LUNCH</span>
            <span class="day-feed-time">${slot.time}</span>
          </div>
        `;
      } else if (cell.type === "EMPTY" || !cell.course) {
        cardsHtml += `
          <div class="day-feed-empty" data-slot-id="${slot.slot_id}">
            <span>Free</span>
            <span class="day-feed-time">${slot.time}</span>
          </div>
        `;
      } else {
        const tagClass = `tag-${cell.badge_color || "lecture"}`;
        cardsHtml += `
          <div class="day-feed-card" data-slot-id="${slot.slot_id}" ${courseUrl ? `onclick="window.open('${courseUrl}', '_blank')"` : ""}>
            <div class="day-feed-header">
              <div style="display:flex; align-items:center; gap:8px;">
                <span class="cell-tag ${tagClass}">${cell.type}</span>
                <span class="day-feed-course">${cell.course}</span>
                ${courseUrl ? '<span class="cell-link-icon" style="margin-left:0;">↗</span>' : ''}
              </div>
              <span class="day-feed-time">${slot.time}</span>
            </div>
            ${cell.room ? `<div class="day-feed-meta"><span class="cell-room">${cell.room}</span></div>` : ""}
          </div>
        `;
      }
    });

    feedContainer.innerHTML = cardsHtml;
    updateTimetableState(ist);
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
      window.open(info.url, "_blank");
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

  // Attendance Tracker Actions
  window.toggleCurrentSlotAttendance = function (courseCode, slotId) {
    fetch("/api/attendance/toggle", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ course_code: courseCode, slot_id: slotId }),
    })
      .then((res) => res.json())
      .then((data) => {
        if (data.status === "success") {
          window.attendanceSummary = data.summary;
          const isAtt = data.record && data.record.status === "attended";
          showToast(isAtt ? `Marked ${courseCode} attended (${data.course_stats.percentage}%)` : `Toggled ${courseCode} attendance`);
          updateAttendanceUI(data.summary);
          updateTimetableLiveHighlight();
        }
      })
      .catch((err) => console.error("Toggle attendance error:", err));
  };

  window.quickLogAttendance = function (courseCode, status = "attended") {
    fetch("/api/attendance/log", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ course_code: courseCode, status: status }),
    })
      .then((res) => res.json())
      .then((data) => {
        if (data.status === "success") {
          window.attendanceSummary = data.summary;
          showToast(`Logged ${courseCode} ${status} (${data.course_stats.percentage}%)`);
          updateAttendanceUI(data.summary);
          updateTimetableLiveHighlight();
        }
      })
      .catch((err) => console.error("Quick log attendance error:", err));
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

  function updateAttendanceUI(summary) {
    if (!summary) return;
    const topBadge = document.getElementById("topAttOverallPill");
    if (topBadge && summary.overall) {
      topBadge.textContent = `${summary.overall.percentage}%`;
      topBadge.style.color = summary.overall.percentage < 75 ? "#ef4444" : summary.overall.has_warnings ? "#f59e0b" : "#10b981";
    }

    const modalBadge = document.getElementById("modalOverallAttBadge");
    if (modalBadge && summary.overall) {
      modalBadge.textContent = `Overall: ${summary.overall.percentage}% (${summary.overall.attended}/${summary.overall.total})`;
      modalBadge.style.color = summary.overall.percentage < 75 ? "#ef4444" : summary.overall.has_warnings ? "#f59e0b" : "#10b981";
    }

    // Update modal list items
    const rows = document.querySelectorAll(".att-modal-row");
    rows.forEach((row) => {
      const cCode = row.dataset.course;
      const cData = summary.courses && summary.courses[cCode];
      if (cData) {
        const pctEl = row.querySelector(".att-pct-val");
        if (pctEl) {
          pctEl.textContent = `${cData.percentage}%`;
          pctEl.style.color = cData.status === "critical" ? "#ef4444" : cData.status === "warning" ? "#f59e0b" : "#10b981";
        }
        const barFill = row.querySelector(".att-bar-fill");
        if (barFill) {
          barFill.style.width = `${Math.min(cData.percentage, 100)}%`;
          barFill.style.background = cData.status === "critical" ? "#ef4444" : cData.status === "warning" ? "#f59e0b" : "#10b981";
        }
        const heldEl = row.querySelector(".att-held-text");
        if (heldEl) heldEl.textContent = `Held: ${cData.attended}/${cData.total}`;
        const missEl = row.querySelector(".att-miss-text");
        if (missEl) {
          if (cData.status === "critical") {
            missEl.textContent = `Must attend next ${cData.must_attend}`;
            missEl.style.color = "#ef4444";
          } else {
            missEl.textContent = `Can miss: ${cData.can_miss}`;
            missEl.style.color = cData.status === "warning" ? "#f59e0b" : "var(--text-dim)";
          }
        }
      }
    });

    // Update pills row on dashboard
    const pillsRow = document.getElementById("attendancePillsRow");
    if (pillsRow && summary.courses) {
      let pillsHtml = "";
      Object.values(summary.courses).forEach((c) => {
        let tagHtml = "";
        if (c.status === "critical") tagHtml = `<span class="att-pill-tag att-tag-crit">CRIT</span>`;
        else if (c.status === "warning") tagHtml = `<span class="att-pill-tag att-tag-warn">WARN</span>`;
        else if (c.total > 0) tagHtml = `<span class="att-pill-tag att-tag-miss">+${c.can_miss}</span>`;

        pillsHtml += `
          <span class="att-pill att-pill--${c.status}" onclick="openModal('attendanceModal')" title="${c.name}: ${c.attended}/${c.total} held. ${c.status === 'critical' ? `Must attend next ${c.must_attend}!` : `Can miss: ${c.can_miss}`}">
            <span class="att-pill-code">${c.code}</span>
            <span class="att-pill-pct">${c.percentage}%</span>
            ${tagHtml}
          </span>
        `;
      });
      pillsRow.innerHTML = pillsHtml;
    }
  }
  window.updateAttendanceUI = updateAttendanceUI;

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
          <div class="deadline-item" data-id="${dl.id}">
            <label class="custom-check-label" title="Mark as Completed">
              <input type="checkbox" class="deadline-checkbox" onchange="toggleDeadline('${dl.id}')">
              <span class="custom-check-box"><svg class="custom-check-svg" viewBox="0 0 16 16" fill="none"><path class="custom-check-path" d="M3.5 8L6.2 10.8L12.5 4.5"/></svg></span>
            </label>
            <div class="deadline-info">
              <div class="deadline-title-line">
                ${dl.course ? `<span class="deadline-course-tag">${dl.course}</span>` : ''}
                <span class="deadline-title">${dl.title}</span>
              </div>
              <span class="deadline-due" data-due="${dl.due_date || ''}">${dl.due_date ? formatDueDate(dl.due_date) : 'No date'}</span>
            </div>
            <span class="event-countdown" data-due="${dl.due_date || ''}"></span>
            <button class="delete-dl-btn" onclick="deleteDeadline('${dl.id}')" title="Delete">✕</button>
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
                <div class="deadline-item is-done" data-id="${dl.id}">
                  <label class="custom-check-label" title="Mark as Incomplete">
                    <input type="checkbox" class="deadline-checkbox" checked onchange="toggleDeadline('${dl.id}')">
                    <span class="custom-check-box"><svg class="custom-check-svg" viewBox="0 0 16 16" fill="none"><path class="custom-check-path" d="M3.5 8L6.2 10.8L12.5 4.5"/></svg></span>
                  </label>
                  <div class="deadline-info">
                    <div class="deadline-title-line">
                      ${dl.course ? `<span class="deadline-course-tag">${dl.course}</span>` : ''}
                      <span class="deadline-title">${dl.title}</span>
                    </div>
                    <span class="deadline-due" data-due="${dl.due_date || ''}">${dl.due_date ? formatDueDate(dl.due_date) : 'No date'}</span>
                  </div>
                  <button class="delete-dl-btn" onclick="deleteDeadline('${dl.id}')" title="Delete">✕</button>
                </div>
              `)
              .join("")}
          </div>
        </details>
      `;
    }

    container.innerHTML = html;
    updateEventCountdowns();
  }

  function formatDueDate(isoStr) {
    if (!isoStr) return "";
    try {
      const d = new Date(isoStr);
      if (isNaN(d.getTime())) return isoStr;
      const day = d.toLocaleDateString("en-GB", { day: "numeric", month: "short" });
      const time = d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
      return `${day} • ${time}`;
    } catch {
      return isoStr;
    }
  }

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

  // Mobile section navigation (Timetable vs Contests vs Deadlines)
  function setupMobileSectionNav() {
    const tabs = document.querySelectorAll(".nav-tab");
    tabs.forEach((tab) => {
      tab.addEventListener("click", () => {
        tabs.forEach((t) => t.classList.remove("active"));
        tab.classList.add("active");

        const targetId = tab.dataset.target;
        const timetable = document.getElementById("section-timetable");
        const contests = document.getElementById("section-contests");
        const deadlines = document.getElementById("section-deadlines");

        [timetable, contests, deadlines].forEach((el) => {
          if (el) el.classList.add("mobile-hidden");
        });

        const activeEl = document.getElementById(targetId);
        if (activeEl) activeEl.classList.remove("mobile-hidden");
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

  function setupMobileDaySelector() {
    document.querySelectorAll(".day-pill").forEach((pill) => {
      pill.addEventListener("click", () => {
        document.querySelectorAll(".day-pill").forEach((p) => p.classList.remove("active"));
        pill.classList.add("active");
        selectedMobileDay = pill.dataset.day;
        renderMobileDayFeed();
      });
    });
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

    setupMobileSectionNav();
    setupMobileDaySelector();
    setupPlatformFilters();

    // Custom Circular Checkbox SVG Injector
    if (typeof window.injectCustomCheckboxes === 'function') {
      window.injectCustomCheckboxes();
    }

    // War Room Features
    initInternCountdown();
    updateCommitmentsUI();

    if (window.innerWidth <= 768) {
      renderMobileDayFeed();
    }

    window.addEventListener("resize", () => {
      if (window.innerWidth <= 768) {
        renderMobileDayFeed();
      } else {
        const feed = document.getElementById("mobileDayFeed");
        const grid = document.getElementById("tableGridWrap");
        if (feed) feed.style.display = "none";
        if (grid) grid.style.display = "block";
      }
    });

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

    const DAILY_QUOTES = [
      { text: "Simplicity is prerequisite for reliability.", author: "Edsger W. Dijkstra" },
      { text: "Talk is cheap. Show me the code.", author: "Linus Torvalds" },
      { text: "Premature optimization is the root of all evil.", author: "Donald Knuth" },
      { text: "In God we trust. All others must bring data.", author: "W. Edwards Deming" },
      { text: "The purpose of computing is insight, not numbers.", author: "Richard Hamming" },
      { text: "First, solve the problem. Then, write the code.", author: "John Johnson" },
      { text: "Make it work, make it right, make it fast.", author: "Kent Beck" },
      { text: "Any fool can write code that a computer can understand. Good programmers write code that humans can understand.", author: "Martin Fowler" },
      { text: "An algorithm must be seen to be believed.", author: "Donald Knuth" },
      { text: "The fastest code is the code that never runs.", author: "Robert Galanakis" },
      { text: "Details matter, it's worth waiting to get it right.", author: "Steve Jobs" },
      { text: "Mathematical reasoning combines intuition and ingenuity.", author: "Alan Turing" },
      { text: "The best way to predict the future is to invent it.", author: "Alan Kay" },
      { text: "Information is the resolution of uncertainty.", author: "Claude Shannon" },
      { text: "Discipline is choosing between what you want now and what you want most.", author: "Abraham Lincoln" },
      { text: "Luck is what happens when preparation meets opportunity.", author: "Seneca" },
      { text: "We are what we repeatedly do. Excellence is a habit.", author: "Will Durant" },
      { text: "Latency is the mind-killer. Precision is the craft.", author: "HFT Proverb" },
      { text: "Controlling complexity is the essence of computer programming.", author: "Brian W. Kernighan" }
    ];

    function initDailyQuote() {
      const quoteEl = document.getElementById("dailyQuoteText");
      const authorEl = document.getElementById("dailyQuoteAuthor");
      if (!quoteEl || !authorEl) return;

      const now = new Date();
      const start = new Date(now.getFullYear(), 0, 0);
      const diff = now - start;
      const oneDay = 1000 * 60 * 60 * 24;
      const dayOfYear = Math.floor(diff / oneDay);
      const selected = DAILY_QUOTES[dayOfYear % DAILY_QUOTES.length];

      quoteEl.textContent = `"${selected.text}"`;
      authorEl.textContent = `— ${selected.author}`;

      // Optionally attempt live fetch if online
      if (navigator.onLine) {
        fetch("https://api.quotable.io/quotes/random?tags=technology|wisdom|mathematics")
          .then(r => r.ok ? r.json() : null)
          .then(data => {
            if (data && data[0] && data[0].content) {
              quoteEl.textContent = `"${data[0].content}"`;
              authorEl.textContent = `— ${data[0].author}`;
            }
          })
          .catch(() => {});
      }
    }

    // Lock right side column (Events + Contests) height to exact natural Timetable height on desktop
    function syncDashboardColumnHeights() {
      const tt = document.getElementById("section-timetable");
      const sideCol = document.querySelector(".dashboard-side-column");
      const dlList = document.getElementById("deadlinesContainer");
      const cntList = document.getElementById("contestsListContainer");
      if (!tt || !sideCol) return;

      if (window.innerWidth <= 768) {
        sideCol.style.height = "";
        sideCol.style.maxHeight = "";
        if (dlList) dlList.style.maxHeight = "";
        if (cntList) cntList.style.maxHeight = "";
        return;
      }

      const ttHeight = tt.offsetHeight;
      if (ttHeight > 200) {
        sideCol.style.height = `${ttHeight}px`;
        sideCol.style.maxHeight = `${ttHeight}px`;
        if (dlList) {
          dlList.style.maxHeight = `${Math.round(ttHeight * 0.36)}px`;
        }
        if (cntList) {
          cntList.style.maxHeight = "none";
          cntList.style.flex = "1 1 0";
          cntList.style.minHeight = "0";
        }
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
    const attDataScript = document.getElementById("attendanceSummaryData");
    if (attDataScript) {
      try {
        window.attendanceSummary = JSON.parse(attDataScript.textContent);
        updateAttendanceUI(window.attendanceSummary);
      } catch (e) {
        console.error("Failed to parse attendanceSummaryData:", e);
      }
    }
    updateClock();
    if (window.ticker) {
      window.ticker.subscribe(updateClock, 1000);
    } else {
      setInterval(updateClock, 1000);
    }

    // Initial first-paint fetch and live SSE stream subscription
    pollSystemVitals();
    pollCfStats(false);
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
