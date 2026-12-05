/**
 * OmniDash Centralized Keyboard Shortcut Registry.
 * Consolidates global keydown listeners into a scoped, prioritized registry.
 * Generates help modal docs directly from registrations.
 */

(function () {
  const bindings = [];
  const scopeStack = ['global'];

  function pushScope(scopeName) {
    if (scopeName && typeof scopeName === 'string') {
      scopeStack.push(scopeName);
      if (window.OmniStore && typeof window.OmniStore.dispatch === 'function') {
        window.OmniStore.dispatch('SET_ACTIVE_MODAL', scopeName);
      }
    }
  }

  function popScope(scopeName) {
    if (scopeStack.length > 1) {
      if (scopeName) {
        const idx = scopeStack.lastIndexOf(scopeName);
        if (idx !== -1) scopeStack.splice(idx, 1);
      } else {
        scopeStack.pop();
      }
      if (window.OmniStore && typeof window.OmniStore.dispatch === 'function') {
        const top = getActiveScope();
        window.OmniStore.dispatch('SET_ACTIVE_MODAL', top === 'global' ? null : top);
      }
    }
  }

  function getActiveScope() {
    return scopeStack[scopeStack.length - 1] || 'global';
  }

  function normalizeKey(key) {
    if (!key) return '';
    let k = key.trim().toLowerCase();
    if (k === ' ' || k === 'spacebar') return 'space';
    if (k === 'esc') return 'escape';
    return k;
  }

  function normalizeComboFromEvent(e) {
    const parts = [];
    if (e.ctrlKey) parts.push('ctrl');
    if (e.altKey) parts.push('alt');
    if (e.shiftKey && (e.key.length > 1 || e.ctrlKey || e.altKey || e.metaKey || (e.key >= 'A' && e.key <= 'Z'))) {
      parts.push('shift');
    }
    if (e.metaKey) parts.push('meta');

    let key = e.key;
    if (key === ' ') key = 'space';
    else if (key.length === 1) key = key.toLowerCase();
    else key = key.toLowerCase();

    parts.push(key);
    return parts.join('+');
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

  function register(options) {
    const {
      combo,
      keys,
      handler,
      scope = 'global',
      priority = 0,
      when = null,
      description = '',
      category = 'General',
      displayKey = '',
      preventDefault = true,
    } = options;

    if (typeof handler !== 'function') return () => {};

    const rawCombos = [];
    if (Array.isArray(keys)) {
      rawCombos.push(...keys);
    } else if (typeof keys === 'string') {
      rawCombos.push(keys);
    }
    if (combo) {
      rawCombos.push(combo);
    }

    if (rawCombos.length === 0) return () => {};

    const normalizedCombos = rawCombos.map((c) =>
      c
        .split('+')
        .map((k) => normalizeKey(k))
        .join('+')
    );

    const entry = {
      combos: normalizedCombos,
      handler,
      scope,
      priority,
      when,
      description,
      category,
      displayKey: displayKey || rawCombos[0],
      preventDefault,
    };

    bindings.push(entry);
    bindings.sort((a, b) => b.priority - a.priority);

    return () => {
      const idx = bindings.indexOf(entry);
      if (idx !== -1) bindings.splice(idx, 1);
    };
  }

  function handleKeydown(e) {
    const currentCombo = normalizeComboFromEvent(e);
    const rawKey = e.key.toLowerCase();
    const isInput = isInputActive();
    const hasModifier = e.ctrlKey || e.metaKey || e.altKey;
    const activeScope = getActiveScope();

    for (const binding of bindings) {
      // Scope Isolation: If a modal/reader scope is active, only bindings registered
      // with scope 'all' or matching the active scope can execute.
      if (activeScope !== 'global' && binding.scope !== 'all' && binding.scope !== activeScope) {
        continue;
      }

      const matched = binding.combos.some((c) => {
        if (c === currentCombo) return true;
        // Never match an unmodified single-key shortcut if a modifier key (Ctrl, Meta, Alt) is pressed!
        if (!hasModifier) {
          if (!c.includes('+') && c === rawKey) return true;
          if (c === 'space' && (e.code === 'Space' || e.key === ' ')) return true;
          if (c === 'escape' && (e.key === 'Escape' || e.code === 'Escape')) return true;
        } else {
          // Escape can close modals even with accidental modifier
          if (c === 'escape' && (e.key === 'Escape' || e.code === 'Escape')) return true;
        }
        return false;
      });

      if (!matched) continue;

      // In text input, skip unless explicitly allowed or key is Escape / Alt / Ctrl chord
      if (isInput && !e.altKey && !e.ctrlKey && !e.metaKey && e.key !== 'Escape') {
        continue;
      }

      if (binding.when && !binding.when(e)) {
        continue;
      }

      if (binding.preventDefault) {
        e.preventDefault();
      }

      try {
        const result = binding.handler(e);
        // If handler explicitly returned false or stopped propagation, stop cascade
        if (result !== undefined && result !== null && !result) {
          e.stopPropagation();
          break;
        }
        // Consumed by default
        e.stopPropagation();
        break;
      } catch (err) {
        console.error('KeyRegistry handler error:', err);
      }
    }
  }

  function getHelpCategories() {
    const categories = {};
    bindings.forEach((b) => {
      if (!b.description) return;
      const cat = b.category || 'General';
      if (!categories[cat]) categories[cat] = [];
      // Deduplicate by description
      if (!categories[cat].some((item) => item.description === b.description)) {
        categories[cat].push({
          keyDisplay: b.displayKey,
          description: b.description,
          scope: b.scope,
        });
      }
    });
    return categories;
  }

  function renderHelpModalRows() {
    const categories = getHelpCategories();
    let html = '';
    for (const [categoryName, items] of Object.entries(categories)) {
      html += `<div class="global-help-section-title">${categoryName.toUpperCase()}</div>`;
      html += `<div class="global-help-list">`;
      for (const item of items) {
        html += `
          <div class="global-help-row">
            <span class="global-help-action">${item.description}</span>
            <span class="global-help-keys"><kbd class="global-help-key">${item.keyDisplay}</kbd></span>
          </div>`;
      }
      html += `</div>`;
    }
    return html;
  }

  document.addEventListener('keydown', handleKeydown, false);

  window.keyRegistry = {
    register,
    isInputActive,
    bindings,
    pushScope,
    popScope,
    getActiveScope,
    getHelpCategories,
    renderHelpModalRows,
  };
})();
