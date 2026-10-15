/**
 * OmniDash Centralized Keyboard Shortcut Registry.
 * Consolidates global keydown listeners into a scoped, prioritized registry.
 */

(function () {
  const bindings = [];

  function normalizeCombo(e) {
    const parts = [];
    if (e.ctrlKey) parts.push('Ctrl');
    if (e.altKey) parts.push('Alt');
    if (e.shiftKey && e.key.length > 1) parts.push('Shift');
    if (e.metaKey) parts.push('Meta');

    let key = e.key;
    if (key === ' ') key = 'Space';
    else if (key.length === 1) key = key.toLowerCase();
    parts.push(key);

    return parts.join('+');
  }

  function register(options) {
    const {
      combo,
      handler,
      scope = 'global',
      priority = 0,
      when = null,
      description = '',
    } = options;

    if (!combo || typeof handler !== 'function') return () => {};

    const entry = {
      combo: combo.toLowerCase(),
      handler,
      scope,
      priority,
      when,
      description,
    };

    bindings.push(entry);
    bindings.sort((a, b) => b.priority - a.priority);

    return () => {
      const idx = bindings.indexOf(entry);
      if (idx !== -1) bindings.splice(idx, 1);
    };
  }

  function isInputActive() {
    const active = document.activeElement;
    if (!active) return false;
    const tag = active.tagName.toLowerCase();
    return (
      tag === 'input' ||
      tag === 'textarea' ||
      tag === 'select' ||
      active.isContentEditable
    );
  }

  function handleKeydown(e) {
    const currentCombo = normalizeCombo(e).toLowerCase();

    for (const binding of bindings) {
      if (binding.combo === currentCombo || binding.combo === e.key.toLowerCase()) {
        // If typing in input and shortcut is not an Escape or Alt/Ctrl chord, ignore
        if (isInputActive() && !e.altKey && !e.ctrlKey && !e.metaKey && e.key !== 'Escape') {
          continue;
        }

        if (binding.when && !binding.when(e)) {
          continue;
        }

        const result = binding.handler(e);
        if (result === false) {
          e.preventDefault();
          e.stopPropagation();
          break;
        }
      }
    }
  }

  document.addEventListener('keydown', handleKeydown, false);

  window.keyRegistry = {
    register,
    isInputActive,
    bindings,
  };
})();
