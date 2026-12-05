/**
 * OmniDash v2 Scoped Keyboard Engine (KeyRegistry 2.0).
 * Prevents keybinding collisions using a modal scope stack.
 */

export type ScopeName = 'global' | 'arena' | 'reader' | 'modal' | 'zen';

export interface ShortcutDefinition {
  id: string;
  keys: string[]; // e.g. ['Alt', '1'] or ['['] or ['Control', 'k']
  scope?: ScopeName;
  description: string;
  handler: (e: KeyboardEvent) => boolean | void; // return true to stop propagation
}

class ScopedKeyboardRegistry {
  private scopeStack: ScopeName[] = ['global'];
  private shortcuts: Map<string, ShortcutDefinition> = new Map();
  private listenersAttached = false;

  constructor() {
    this.init();
  }

  private init() {
    if (typeof window === 'undefined' || this.listenersAttached) return;
    window.addEventListener('keydown', this.handleKeyDown.bind(this), true);
    this.listenersAttached = true;
  }

  public pushScope(scope: ScopeName) {
    this.scopeStack.push(scope);
    window.dispatchEvent(new CustomEvent('omnidash:scope-change', { detail: scope }));
  }

  public popScope(scope?: ScopeName) {
    if (this.scopeStack.length > 1) {
      if (scope) {
        const idx = this.scopeStack.lastIndexOf(scope);
        if (idx !== -1) this.scopeStack.splice(idx, 1);
      } else {
        this.scopeStack.pop();
      }
      const active = this.getActiveScope();
      window.dispatchEvent(new CustomEvent('omnidash:scope-change', { detail: active }));
    }
  }

  public getActiveScope(): ScopeName {
    return this.scopeStack[this.scopeStack.length - 1];
  }

  public register(shortcut: ShortcutDefinition) {
    this.shortcuts.set(shortcut.id, shortcut);
  }

  public unregister(id: string) {
    this.shortcuts.delete(id);
  }

  private handleKeyDown(e: KeyboardEvent) {
    const target = e.target as HTMLElement | null;
    const isInput = Boolean(
      target &&
        (target.tagName === 'INPUT' ||
          target.tagName === 'TEXTAREA' ||
          target.tagName === 'SELECT' ||
          target.isContentEditable ||
          target.closest('[contenteditable]'))
    );

    const activeScope = this.getActiveScope();

    for (const sc of this.shortcuts.values()) {
      // Scope filter: shortcut scope must either be 'global' or match activeScope
      if (sc.scope && sc.scope !== 'global' && sc.scope !== activeScope) {
        continue;
      }

      // If typing in input, suppress single-key shortcuts without modifier
      if (isInput && !e.altKey && !e.ctrlKey && !e.metaKey) {
        continue;
      }

      if (this.matchesKeyCombination(e, sc.keys)) {
        const handled = sc.handler(e);
        if (handled !== false) {
          e.preventDefault();
          e.stopPropagation();
          return;
        }
      }
    }
  }

  private matchesKeyCombination(e: KeyboardEvent, keys: string[]): boolean {
    const hasAlt = keys.includes('Alt');
    const hasCtrl = keys.includes('Control') || keys.includes('Ctrl');
    const hasMeta = keys.includes('Meta') || keys.includes('Cmd');
    const hasShift = keys.includes('Shift');

    if (hasAlt !== e.altKey) return false;
    if (hasCtrl !== e.ctrlKey) return false;
    if (hasMeta !== e.metaKey) return false;

    // Filter out modifier names to find the primary key
    const primaryKeys = keys.filter(k => !['Alt', 'Control', 'Ctrl', 'Meta', 'Cmd', 'Shift'].includes(k));
    if (primaryKeys.length === 0) return hasShift === e.shiftKey;

    const expectedKey = primaryKeys[0].toLowerCase();
    const actualKey = e.key.toLowerCase();

    // Allow '?' to match Shift+/ (where e.key is '?' and e.shiftKey is true) regardless of explicit 'Shift' token
    if (expectedKey === '?' && (actualKey === '?' || (e.shiftKey && actualKey === '/'))) {
      return true;
    }

    if (hasShift !== e.shiftKey) return false;
    return actualKey === expectedKey;
  }
}

export const keyRegistry = new ScopedKeyboardRegistry();
