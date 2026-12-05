/**
 * OmniDash Time & IST Date Utilities.
 */

(function () {
  function getISTDate(date = new Date()) {
    const utc = date.getTime() + (date.getTimezoneOffset() * 60000);
    return new Date(utc + (3600000 * 5.5));
  }

  function getISTDateString(date = new Date()) {
    const ist = getISTDate(date);
    const y = ist.getFullYear();
    const m = String(ist.getMonth() + 1).padStart(2, '0');
    const d = String(ist.getDate()).padStart(2, '0');
    return `${y}-${m}-${d}`;
  }

  function pad(n) {
    return String(Math.floor(n)).padStart(2, '0');
  }

  function formatDuration(ms, style = 'digital') {
    const totalSecs = Math.max(0, Math.floor(ms / 1000));
    const hours = Math.floor(totalSecs / 3600);
    const mins = Math.floor((totalSecs % 3600) / 60);
    const secs = totalSecs % 60;
    const tenths = Math.floor((ms % 1000) / 100);

    if (style === 'stopwatch') {
      if (hours > 0) {
        return `${pad(hours)}:${pad(mins)}:${pad(secs)}.${tenths}`;
      }
      return `${pad(mins)}:${pad(secs)}.${tenths}`;
    }

    if (style === 'human') {
      if (hours > 24) {
        const days = Math.floor(hours / 24);
        const remHours = hours % 24;
        return remHours > 0 ? `${days}d ${remHours}h` : `${days}d`;
      }
      if (hours > 0) {
        return mins > 0 ? `${hours}h ${mins}m` : `${hours}h`;
      }
      if (mins > 0) {
        return `${mins}m ${secs}s`;
      }
      return `${secs}s`;
    }

    // Default 'digital'
    if (hours > 0) {
      return `${pad(hours)}:${pad(mins)}:${pad(secs)}`;
    }
    return `${pad(mins)}:${pad(secs)}`;
  }

  function formatCountdown(targetEpochMs) {
    const now = Date.now();
    const diffMs = targetEpochMs - now;
    if (diffMs <= 0) {
      return {
        isPast: true,
        days: 0,
        hours: 0,
        minutes: 0,
        seconds: 0,
        formatted: '00d 00h 00m 00s',
      };
    }

    const totalSecs = Math.floor(diffMs / 1000);
    const days = Math.floor(totalSecs / 86400);
    const hours = Math.floor((totalSecs % 86400) / 3600);
    const minutes = Math.floor((totalSecs % 3600) / 60);
    const seconds = totalSecs % 60;

    return {
      isPast: false,
      days,
      hours,
      minutes,
      seconds,
      formatted: `${days}d ${pad(hours)}h ${pad(minutes)}m ${pad(seconds)}s`,
    };
  }

  const timeUtil = {
    getISTDate,
    getISTDateString,
    formatDuration,
    formatCountdown,
  };

  window.timeUtil = timeUtil;
  window.getISTDate = getISTDate;
  window.formatDuration = formatDuration;
})();
