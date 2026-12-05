/**
 * OmniDash Event Bus.
 * Provides pub/sub messaging and bridges to standard document CustomEvents.
 */

(function () {
  const listeners = new Map();

  function on(event, handler) {
    if (typeof handler !== 'function') return;
    if (!listeners.has(event)) {
      listeners.set(event, new Set());
    }
    listeners.get(event).add(handler);
  }

  function off(event, handler) {
    if (!listeners.has(event)) return;
    listeners.get(event).delete(handler);
  }

  function emit(event, detail = {}) {
    // 1. Direct bus listeners
    if (listeners.has(event)) {
      listeners.get(event).forEach((fn) => {
        try {
          fn(detail);
        } catch (e) {
          console.error(`Error in event listener for ${event}:`, e);
        }
      });
    }

    // 2. Dispatch CustomEvent for backwards compatibility
    try {
      const customEvent = new CustomEvent(event, { detail, bubbles: true });
      document.dispatchEvent(customEvent);
    } catch (e) {
      // Ignore if document is not available
    }
  }

  const bus = {
    on,
    off,
    emit,
  };

  window.bus = bus;
})();
