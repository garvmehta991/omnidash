/**
 * OmniDash Namespaced LocalStorage Registry & Migration Utility.
 * Provides unified omnidash:* key storage with version tracking and automatic migration.
 */

(function () {
  const PREFIX = 'omnidash:';
  const STORAGE_VERSION = 1;
  const MIGRATION_FLAG = 'omnidash:schema_version';

  const MIGRATION_MAP = {
    'kiosk_global_timer_state': 'omnidash:timer_state',
    'kiosk_timer_sessions_backup_v1': 'omnidash:timer_sessions_backup',
    'kiosk_drive_view_mode': 'omnidash:vault_view_mode',
    'garv_arena_type_v2': 'omnidash:arena_type',
    'garv_arena_math_v2': 'omnidash:arena_math',
    'garv_arena_math_tool_v3': 'omnidash:arena_math_tool',
    'mastered_puzzle_ids': 'omnidash:mastered_puzzles',
    'omnidash_puzzle_seq_idx': 'omnidash:puzzle_seq_idx',
    'puzzle_reviews': 'omnidash:puzzle_reviews',
  };

  function normalizeKey(key) {
    if (key.startsWith(PREFIX)) return key;
    if (MIGRATION_MAP[key]) return MIGRATION_MAP[key];
    if (key.startsWith('commitments_')) return PREFIX + key;
    return PREFIX + key;
  }

  function get(key, defaultValue = null) {
    try {
      const fullKey = normalizeKey(key);
      let raw = localStorage.getItem(fullKey);

      // Fallback check on legacy key if not found under new key
      if (raw === null && key !== fullKey) {
        const legacyRaw = localStorage.getItem(key);
        if (legacyRaw !== null) {
          raw = legacyRaw;
          // Migrate immediately
          localStorage.setItem(fullKey, raw);
          if (key !== 'mastered_puzzle_ids' && key !== 'omnidash_puzzle_seq_idx') {
            localStorage.removeItem(key);
          }
        }
      }

      if (raw === null || raw === undefined) return defaultValue;
      return JSON.parse(raw);
    } catch (e) {
      // In case item was raw unquoted string
      try {
        const val = localStorage.getItem(normalizeKey(key));
        return val !== null ? val : defaultValue;
      } catch (err) {
        return defaultValue;
      }
    }
  }

  function set(key, value) {
    try {
      const fullKey = normalizeKey(key);
      const serialized = typeof value === 'string' ? JSON.stringify(value) : JSON.stringify(value);
      localStorage.setItem(fullKey, serialized);
      return true;
    } catch (e) {
      console.warn('Storage set failed:', e);
      return false;
    }
  }

  function remove(key) {
    try {
      const fullKey = normalizeKey(key);
      localStorage.removeItem(fullKey);
      if (key !== fullKey) {
        localStorage.removeItem(key);
      }
      return true;
    } catch (e) {
      return false;
    }
  }

  function migrateLegacyKeys() {
    try {
      const currentVersion = parseInt(localStorage.getItem(MIGRATION_FLAG) || '0', 10);
      if (currentVersion >= STORAGE_VERSION) return;

      // 1. Direct map migrations
      for (const [oldKey, newKey] of Object.entries(MIGRATION_MAP)) {
        const oldVal = localStorage.getItem(oldKey);
        if (oldVal !== null) {
          if (localStorage.getItem(newKey) === null) {
            localStorage.setItem(newKey, oldVal);
          }
          if (oldKey !== 'mastered_puzzle_ids' && oldKey !== 'omnidash_puzzle_seq_idx') {
            localStorage.removeItem(oldKey);
          }
        }
      }

      // 2. Commitments migrations
      for (let i = 0; i < localStorage.length; i++) {
        const k = localStorage.key(i);
        if (k && k.startsWith('commitments_') && !k.startsWith(PREFIX)) {
          const val = localStorage.getItem(k);
          localStorage.setItem(PREFIX + k, val);
          localStorage.removeItem(k);
        }
      }

      localStorage.setItem(MIGRATION_FLAG, String(STORAGE_VERSION));
    } catch (e) {
      console.warn('Storage migration failed:', e);
    }
  }

  // Run migration on load
  migrateLegacyKeys();

  window.storage = {
    get,
    set,
    remove,
    normalizeKey,
    migrate: migrateLegacyKeys,
    version: STORAGE_VERSION,
  };
})();
