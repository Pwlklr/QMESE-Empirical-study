import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import pytest
from tasks.snippet_2 import CacheStats, TTLCache


def test_invalid_init_parameters_raise() -> None:
    with pytest.raises(ValueError):
        TTLCache(max_size=0)
    with pytest.raises(ValueError):
        TTLCache(max_size=-3)
    with pytest.raises(ValueError):
        TTLCache(max_size=5, default_ttl=0.0)
    with pytest.raises(ValueError):
        TTLCache(max_size=5, default_ttl=-1.5)


def test_set_and_get_basic_operations() -> None:
    cache = TTLCache(max_size=3, default_ttl=10.0)
    cache.set("a", 100, now=1.0)
    cache.set("b", 200, now=2.0)

    assert cache.get("a", now=3.0) == 100
    assert cache.get("b", now=3.0) == 200
    assert cache.stats.hits == 2
    assert cache.stats.misses == 0


def test_get_missing_key_returns_default_and_tracks_miss() -> None:
    cache = TTLCache(max_size=2)
    assert cache.get("missing", now=1.0, default="fallback") == "fallback"
    assert cache.stats.misses == 1
    assert cache.stats.hits == 0


def test_ttl_expiration_boundary_and_lazy_cleanup() -> None:
    cache = TTLCache(max_size=2, default_ttl=5.0)
    cache.set("token", "xyz", now=10.0)  # Expires at 15.0

    assert cache.get("token", now=14.99) == "xyz"
    assert cache.get("token", now=15.0) is None
    assert len(cache) == 0
    assert cache.stats.hits == 1
    assert cache.stats.misses == 1
    assert cache.stats.expirations == 1


def test_per_key_ttl_overrides_default_ttl() -> None:
    cache = TTLCache(max_size=3, default_ttl=10.0)
    cache.set("short", "s", now=0.0, ttl=2.0)
    cache.set("default", "d", now=0.0)

    with pytest.raises(ValueError):
        cache.set("bad", "x", now=0.0, ttl=0.0)

    assert cache.get("short", now=2.0) is None
    assert cache.get("default", now=5.0) == "d"


def test_lru_eviction_order_and_get_refresh() -> None:
    cache = TTLCache(max_size=2)
    cache.set("k1", 1, now=1.0)
    cache.set("k2", 2, now=2.0)

    # Access k1 so k2 becomes the least-recently-used key
    assert cache.get("k1", now=3.0) == 1

    cache.set("k3", 3, now=4.0)
    assert cache.keys(now=4.0) == ["k1", "k3"]
    assert cache.get("k2", now=4.0) is None
    assert cache.stats.evictions == 1


def test_peek_does_not_affect_lru_order_or_stats() -> None:
    cache = TTLCache(max_size=2, default_ttl=10.0)
    cache.set("k1", 1, now=1.0)
    cache.set("k2", 2, now=2.0)

    # Peeking k1 must NOT refresh its LRU position or increment hits/misses
    assert cache.peek("k1", now=3.0) == 1
    assert cache.peek("missing", now=3.0, default=-1) == -1
    assert cache.peek("k1", now=11.0, default="expired") == "expired"
    assert cache.stats == CacheStats(hits=0, misses=0, evictions=0, expirations=0)

    # Adding k3 at t=4.0 must still evict k1 (still LRU)
    cache.set("k3", 3, now=4.0)
    assert cache.keys(now=4.0) == ["k2", "k3"]


def test_updating_existing_key_refreshes_value_and_order_without_eviction() -> None:
    cache = TTLCache(max_size=2, default_ttl=5.0)
    cache.set("k1", "v1", now=1.0)
    cache.set("k2", "v2", now=2.0)

    # Updating k1 makes it MRU and refreshes its TTL to 3.0 + 5.0 = 8.0
    cache.set("k1", "v1_new", now=3.0)
    assert cache.stats.evictions == 0
    assert cache.keys(now=3.0) == ["k2", "k1"]
    assert cache.get("k1", now=7.0) == "v1_new"


def test_expired_entry_reclaimed_before_lru_eviction() -> None:
    cache = TTLCache(max_size=2, default_ttl=5.0)
    cache.set("k1", 1, now=1.0)   # Expires at 6.0
    cache.set("k2", 2, now=4.0)   # Expires at 9.0

    # At t=6.0, k1 is already expired, so inserting k3 reclaims k1 without LRU eviction
    cache.set("k3", 3, now=6.0)
    assert cache.keys(now=6.0) == ["k2", "k3"]
    assert cache.stats.expirations == 1
    assert cache.stats.evictions == 0


def test_purge_expired_and_keys_ordering() -> None:
    cache = TTLCache(max_size=5, default_ttl=5.0)
    cache.set("a", 1, now=1.0)
    cache.set("b", 2, now=3.0)
    cache.set("c", 3, now=6.0)

    assert cache.keys(now=6.0) == ["b", "c"]
    removed = cache.purge_expired(now=6.0)
    assert removed == 1
    assert len(cache) == 2
    assert cache.stats.expirations == 1


def test_delete_and_hit_rate_calculation() -> None:
    cache = TTLCache(max_size=2)
    assert cache.stats.hit_rate == 0.0

    cache.set("a", 1, now=1.0)
    assert cache.delete("a") is True
    assert cache.delete("a") is False

    cache.set("b", 2, now=2.0)
    cache.get("b", now=3.0)      # hit
    cache.get("b", now=4.0)      # hit
    cache.get("missing", now=5.0)  # miss
    assert cache.stats.hit_rate == pytest.approx(2 / 3)