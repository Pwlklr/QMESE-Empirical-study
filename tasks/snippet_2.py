from collections import OrderedDict
from dataclasses import dataclass
from typing import Any


@dataclass
class CacheStats:
    """Telemetry counters for cache lookups and lifecycle events."""

    hits: int = 0
    misses: int = 0
    evictions: int = 0
    expirations: int = 0

    @property
    def hit_rate(self) -> float:
        """Return cache hit ratio in [0.0, 1.0], or 0.0 if no lookups occurred."""
        total = self.hits + self.misses
        if total == 0:
            return 0.0
        return self.hits / total


@dataclass
class _CacheEntry:
    value: Any
    expires_at: float | None


class TTLCache:
    """In-memory LRU cache with optional per-entry Time-To-Live (TTL) expiration.

    Specification:
    1. Capacity & Initialization:
       - `max_size` must be a positive integer (> 0); otherwise raises ValueError.
       - `default_ttl`, if provided (not None), must be positive (> 0); otherwise raises ValueError.
       - Timestamps (`now`) are monotonically non-decreasing floats in seconds.
    2. Expiration Semantics:
       - An entry with `expires_at` is considered expired when `now >= expires_at`.
       - Entries with `expires_at is None` never expire.
    3. Insertion & Updates (`set`):
       - `ttl` overrides `self.default_ttl` for that entry (must be > 0 if not None).
       - Updating an existing `key` replaces its value and expiration timestamp in-place,
         marks it as most-recently-used (MRU), and does NOT trigger an eviction.
       - Inserting a new `key` when at `max_size` first purges any entries already expired
         at `now`. If the cache is still at `max_size`, it evicts the least-recently-used
         (LRU) entry and increments `stats.evictions`.
    4. Lookups (`get` vs `peek`):
       - `get(key, now, default=None)`:
         * Missing key -> increments `stats.misses` and returns `default`.
         * Expired key -> removes entry, increments both `stats.expirations` and
           `stats.misses`, and returns `default`.
         * Live key -> marks entry as MRU, increments `stats.hits`, and returns value.
       - `peek(key, now, default=None)`:
         * Returns the live value without modifying LRU order, internal storage, or stats.
         * Returns `default` if missing or expired at `now`.
    5. Maintenance (`purge_expired`, `delete`, `keys`):
       - `purge_expired(now)` removes all entries expired at `now`, increments
         `stats.expirations` by the number removed, and returns that count.
       - `delete(key)` removes `key` if present and returns True, else False.
       - `keys(now)` returns non-expired keys ordered from least-recently-used to
         most-recently-used.
    """

    def __init__(self, max_size: int, default_ttl: float | None = None) -> None:
        if max_size <= 0:
            raise ValueError("max_size must be positive")
        if default_ttl is not None and default_ttl <= 0:
            raise ValueError("default_ttl must be positive")

        self.max_size = int(max_size)
        self.default_ttl = float(default_ttl) if default_ttl is not None else None
        self._entries: OrderedDict[str, _CacheEntry] = OrderedDict()
        self.stats = CacheStats()

    @staticmethod
    def _is_expired(entry: _CacheEntry, now: float) -> bool:
        return entry.expires_at is not None and now >= entry.expires_at

    def purge_expired(self, now: float) -> int:
        """Remove all entries expired at `now` and return the count removed."""
        expired_keys = [
            key for key, entry in self._entries.items() if self._is_expired(entry, now)
        ]
        for key in expired_keys:
            del self._entries[key]
        self.stats.expirations += len(expired_keys)
        return len(expired_keys)

    def set(self, key: str, value: Any, now: float, ttl: float | None = None) -> None:
        """Insert or update `key` with `value` at timestamp `now`."""
        if ttl is not None and ttl <= 0:
            raise ValueError("ttl must be positive")

        effective_ttl = float(ttl) if ttl is not None else self.default_ttl
        expires_at = (float(now) + effective_ttl) if effective_ttl is not None else None

        if key in self._entries:
            self._entries[key] = _CacheEntry(value=value, expires_at=expires_at)
            self._entries.move_to_end(key, last=True)
            return

        if len(self._entries) >= self.max_size:
            self.purge_expired(now)
            if len(self._entries) >= self.max_size:
                self._entries.popitem(last=False)
                self.stats.evictions += 1

        self._entries[key] = _CacheEntry(value=value, expires_at=expires_at)

    def get(self, key: str, now: float, default: Any = None) -> Any:
        """Retrieve `value` for `key` if present and unexpired, updating LRU order."""
        entry = self._entries.get(key)
        if entry is None:
            self.stats.misses += 1
            return default

        if self._is_expired(entry, now):
            del self._entries[key]
            self.stats.expirations += 1
            self.stats.misses += 1
            return default

        self._entries.move_to_end(key, last=True)
        self.stats.hits += 1
        return entry.value

    def peek(self, key: str, now: float, default: Any = None) -> Any:
        """Inspect `value` for `key` without changing LRU order or telemetry counters."""
        entry = self._entries.get(key)
        if entry is None or self._is_expired(entry, now):
            return default
        return entry.value

    def delete(self, key: str) -> bool:
        """Delete `key` from cache if present."""
        if key in self._entries:
            del self._entries[key]
            return True
        return False

    def keys(self, now: float) -> list[str]:
        """Return active (unexpired) keys from least-recently-used to most-recently-used."""
        return [
            key for key, entry in self._entries.items() if not self._is_expired(entry, now)
        ]

    def __len__(self) -> int:
        return len(self._entries)


if __name__ == "__main__":
    cache = TTLCache(max_size=2, default_ttl=10.0)
    cache.set("user:1", {"name": "Alice"}, now=1.0)
    cache.set("user:2", {"name": "Bob"}, now=2.0)
    print("Get user:1 @ 3.0:", cache.get("user:1", now=3.0))
    cache.set("user:3", {"name": "Charlie"}, now=4.0)  # Evicts user:2 (LRU)
    print("Active keys @ 4.0:", cache.keys(now=4.0))
    print("Stats:", cache.stats)