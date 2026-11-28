from collections import OrderedDict
from dataclasses import dataclass
from math import isfinite
from numbers import Real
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
        """Return hit ratio, or 0.0 if no lookups occurred."""
        total = self.hits + self.misses
        return self.hits / total if total else 0.0


@dataclass
class _CacheEntry:
    value: Any
    expires_at: float | None


class TTLCache:
    """In-memory LRU cache with optional per-entry TTL expiration."""

    def __init__(
        self,
        max_size: int,
        default_ttl: float | None = None,
    ) -> None:
        if (
            isinstance(max_size, bool)
            or not isinstance(max_size, int)
            or max_size <= 0
        ):
            raise ValueError("max_size must be a positive integer")

        self.max_size = max_size
        self.default_ttl = (
            self._validate_ttl(default_ttl)
            if default_ttl is not None
            else None
        )

        self._entries: OrderedDict[str, _CacheEntry] = OrderedDict()
        self.stats = CacheStats()

    @staticmethod
    def _validate_time(value: float) -> float:
        if isinstance(value, bool) or not isinstance(value, Real):
            raise ValueError("now must be a finite number")

        result = float(value)

        if not isfinite(result):
            raise ValueError("now must be a finite number")

        return result

    @staticmethod
    def _validate_ttl(value: float) -> float:
        if isinstance(value, bool) or not isinstance(value, Real):
            raise ValueError("ttl must be a positive finite number")

        result = float(value)

        if not isfinite(result) or result <= 0:
            raise ValueError("ttl must be a positive finite number")

        return result

    @staticmethod
    def _is_expired(entry: _CacheEntry, now: float) -> bool:
        return (
            entry.expires_at is not None
            and now >= entry.expires_at
        )

    def purge_expired(self, now: float) -> int:
        """Remove expired entries and return the number removed."""
        now = self._validate_time(now)

        expired_keys = [
            key
            for key, entry in self._entries.items()
            if self._is_expired(entry, now)
        ]

        for key in expired_keys:
            del self._entries[key]

        count = len(expired_keys)
        self.stats.expirations += count

        return count

    def set(
        self,
        key: str,
        value: Any,
        now: float,
        ttl: float | None = None,
    ) -> None:
        """Insert or update a key, maintaining fixed-window TTL semantics."""
        if not isinstance(key, str):
            raise TypeError("key must be a string")

        now = self._validate_time(now)

        explicit_ttl = (
            self._validate_ttl(ttl)
            if ttl is not None
            else None
        )

        # Updating an existing entry must not purge other entries.
        if key in self._entries:
            existing = self._entries[key]

            expires_at = (
                now + explicit_ttl
                if explicit_ttl is not None
                else existing.expires_at
            )

            self._entries[key] = _CacheEntry(
                value=value,
                expires_at=expires_at,
            )

            self._entries.move_to_end(key, last=False)
            return

        # New entries use explicit TTL or the default TTL.
        effective_ttl = (
            explicit_ttl
            if explicit_ttl is not None
            else self.default_ttl
        )

        expires_at = (
            now + effective_ttl
            if effective_ttl is not None
            else None
        )

        # Insert new entry at MRU position.
        self._entries[key] = _CacheEntry(
            value=value,
            expires_at=expires_at,
        )

        self._entries.move_to_end(key, last=False)

        # Purge only when capacity is exceeded.
        if len(self._entries) > self.max_size:
            self.purge_expired(now)

            # Evict LRU only if still over capacity.
            if len(self._entries) > self.max_size:
                self._entries.popitem(last=True)
                self.stats.evictions += 1

    def get(
        self,
        key: str,
        now: float,
        default: Any = None,
    ) -> Any:
        """Retrieve a value, updating LRU order and lookup statistics."""
        if not isinstance(key, str):
            raise TypeError("key must be a string")

        now = self._validate_time(now)

        entry = self._entries.get(key)

        if entry is None:
            self.stats.misses += 1
            return default

        if self._is_expired(entry, now):
            del self._entries[key]
            self.stats.expirations += 1
            self.stats.misses += 1
            return default

        self._entries.move_to_end(key, last=False)
        self.stats.hits += 1

        return entry.value

    def peek(
        self,
        key: str,
        now: float,
        default: Any = None,
    ) -> Any:
        """Read a value without modifying storage, order, or statistics."""
        if not isinstance(key, str):
            raise TypeError("key must be a string")

        now = self._validate_time(now)

        entry = self._entries.get(key)

        if entry is None or self._is_expired(entry, now):
            return default

        return entry.value

    def delete(self, key: str) -> bool:
        """Delete a key without modifying telemetry."""
        if not isinstance(key, str):
            raise TypeError("key must be a string")

        if key not in self._entries:
            return False

        del self._entries[key]
        return True

    def keys(self, now: float) -> list[str]:
        """Return unexpired keys in LRU-to-MRU order without mutation."""
        now = self._validate_time(now)

        return [
            key
            for key, entry in reversed(self._entries.items())
            if not self._is_expired(entry, now)
        ]

    def __len__(self) -> int:
        """Return the physical number of stored entries."""
        return len(self._entries)


if __name__ == "__main__":
    cache = TTLCache(max_size=2, default_ttl=10.0)

    cache.set("user:1", {"name": "Alice"}, now=1.0)
    cache.set("user:2", {"name": "Bob"}, now=2.0)

    print("Get user:1 @ 3.0:", cache.get("user:1", now=3.0))

    cache.set("user:3", {"name": "Charlie"}, now=4.0)

    print("Active keys @ 4.0:", cache.keys(now=4.0))
    print("Stats:", cache.stats)