/**
 * OmniDash Centralized Ticker Service.
 * Single requestAnimationFrame loop with visibilitychange management and throttling.
 */

(function () {
  const subscribers = new Set();
  let rafId = null;
  let fallbackInterval = null;
  let lastTick = performance.now();

  function tick(now) {
    subscribers.forEach((sub) => {
      if (now - sub.lastRun >= sub.interval) {
        sub.lastRun = now;
        try {
          sub.fn(now);
        } catch (e) {
          console.error('Ticker subscriber error:', e);
        }
      }
    });

    if (!document.hidden && subscribers.size > 0) {
      rafId = requestAnimationFrame(tick);
    } else {
      rafId = null;
    }
  }

  function start() {
    if (document.hidden) {
      if (rafId) {
        cancelAnimationFrame(rafId);
        rafId = null;
      }
      if (!fallbackInterval && subscribers.size > 0) {
        fallbackInterval = setInterval(() => {
          tick(performance.now());
        }, 1000);
      }
    } else {
      if (fallbackInterval) {
        clearInterval(fallbackInterval);
        fallbackInterval = null;
      }
      if (!rafId && subscribers.size > 0) {
        lastTick = performance.now();
        rafId = requestAnimationFrame(tick);
      }
    }
  }

  function stop() {
    if (rafId) {
      cancelAnimationFrame(rafId);
      rafId = null;
    }
    if (fallbackInterval) {
      clearInterval(fallbackInterval);
      fallbackInterval = null;
    }
  }

  document.addEventListener('visibilitychange', () => {
    if (document.hidden) {
      start();
    } else {
      start();
    }
  });

  function subscribe(fn, intervalMs = 1000) {
    const sub = {
      fn,
      interval: intervalMs,
      lastRun: 0,
    };
    subscribers.add(sub);
    start();
    return () => unsubscribe(fn);
  }

  function unsubscribe(fn) {
    for (const sub of subscribers) {
      if (sub.fn === fn) {
        subscribers.delete(sub);
        break;
      }
    }
    if (subscribers.size === 0) {
      stop();
    }
  }

  window.ticker = {
    subscribe,
    unsubscribe,
    start,
    stop,
  };
})();
