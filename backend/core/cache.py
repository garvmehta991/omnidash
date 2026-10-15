"""
OmniDash Core Cache Utilities.
Provides thread-safe TTL caching with per-key fetched_at and invalidation.
"""

import threading
import time
from typing import Any, Dict, Optional, Tuple


class TTLCache:
    """
    Thread-safe in-memory cache with per-key TTL expiration.
    Tracks fetched_at epoch timestamps and values.
    """

    def __init__(self, default_ttl: float = 300.0):
        self.default_ttl = default_ttl
        self._cache: Dict[str, Tuple[Any, float, float]] = {}  # key -> (value, fetched_at, ttl)
        self._lock = threading.Lock()

    def get(self, key: str, default: Any = None) -> Any:
        with self._lock:
            if key not in self._cache:
                return default
            val, fetched_at, ttl = self._cache[key]
            if time.time() - fetched_at > ttl:
                del self._cache[key]
                return default
            return val

    def get_with_meta(self, key: str) -> Optional[Tuple[Any, float]]:
        """Returns (value, fetched_at) if valid and unexpired, else None."""
        with self._lock:
            if key not in self._cache:
                return None
            val, fetched_at, ttl = self._cache[key]
            if time.time() - fetched_at > ttl:
                del self._cache[key]
                return None
            return val, fetched_at

    def set(self, key: str, value: Any, ttl: Optional[float] = None) -> None:
        effective_ttl = self.default_ttl if ttl is None else ttl
        with self._lock:
            self._cache[key] = (value, time.time(), effective_ttl)

    def invalidate(self, key: Optional[str] = None) -> None:
        with self._lock:
            if key is None:
                self._cache.clear()
            else:
                self._cache.pop(key, None)

    def is_valid(self, key: str) -> bool:
        with self._lock:
            if key not in self._cache:
                return False
            _, fetched_at, ttl = self._cache[key]
            return (time.time() - fetched_at) <= ttl

    def get_fetched_at(self, key: str) -> Optional[float]:
        with self._lock:
            if key in self._cache:
                return self._cache[key][1]
            return None
