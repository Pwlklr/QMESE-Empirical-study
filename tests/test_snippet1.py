import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import pytest
from tasks.snippet_1 import Event, EventBus


# --- Baseline Functional Tests (6 tests — pass on initial code) ---


def test_init_invalid_ttl_raises() -> None:
    with pytest.raises(ValueError):
        EventBus(dedup_ttl=0)
    with pytest.raises(ValueError):
        EventBus(dedup_ttl=-1.0)


def test_publish_and_single_subscriber_delivery() -> None:
    bus = EventBus(dedup_ttl=5.0)
    seen: list[str] = []
    bus.subscribe("payments", lambda e: seen.append(e.event_id))

    accepted = bus.publish(Event("pay_1", "payments", 10.0, {"amount": 100}))
    assert accepted is True
    assert seen == ["pay_1"]


def test_unsubscribe_removes_handler() -> None:
    bus = EventBus(dedup_ttl=5.0)
    seen: list[str] = []

    def handler(e: Event) -> None:
        seen.append(e.event_id)

    bus.subscribe("payments", handler)
    assert bus.unsubscribe("payments", handler) is True
    assert bus.unsubscribe("payments", handler) is False

    bus.publish(Event("pay_1", "payments", 10.0))
    assert seen == []


def test_duplicate_within_ttl_is_suppressed() -> None:
    bus = EventBus(dedup_ttl=5.0)
    seen: list[str] = []
    bus.subscribe("orders", lambda e: seen.append(e.event_id))

    assert bus.publish(Event("ord_1", "orders", 10.0)) is True
    assert bus.publish(Event("ord_1", "orders", 14.9)) is False
    assert seen == ["ord_1"]


def test_exact_ttl_boundary_is_accepted() -> None:
    bus = EventBus(dedup_ttl=5.0)
    seen: list[str] = []
    bus.subscribe("orders", lambda e: seen.append(e.event_id))

    assert bus.publish(Event("ord_1", "orders", 10.0)) is True
    assert bus.publish(Event("ord_1", "orders", 15.0)) is True
    assert seen == ["ord_1", "ord_1"]


def test_replay_filters_by_topic_and_preserves_order() -> None:
    bus = EventBus(dedup_ttl=5.0)
    bus.publish(Event("e1", "orders", 10.0))
    bus.publish(Event("e2", "billing", 11.0))
    bus.publish(Event("e3", "orders", 12.0))

    replayed = bus.replay("orders", since_timestamp=5.0)
    assert [e.event_id for e in replayed] == ["e1", "e3"]


# --- Defect-Targeting Tests (5 tests — 1 per intentional defect) ---


def test_event_default_tags_are_not_shared_across_instances() -> None:
    """Defect 1: Mutating default `tags` on one Event must not leak into other Events."""
    e1 = Event("e1", "orders", 1.0)
    e2 = Event("e2", "orders", 2.0)

    e1.tags.append("urgent")
    assert e1.tags == ["urgent"]
    assert e2.tags == []


def test_subscribers_execute_in_descending_priority_order() -> None:
    """Defect 2: Higher-priority subscribers must run before lower-priority subscribers."""
    bus = EventBus(dedup_ttl=5.0)
    execution_order: list[str] = []

    bus.subscribe("orders", lambda e: execution_order.append("low"), priority=1)
    bus.subscribe("orders", lambda e: execution_order.append("high"), priority=10)
    bus.subscribe("orders", lambda e: execution_order.append("medium"), priority=5)

    bus.publish(Event("e1", "orders", 1.0))
    assert execution_order == ["high", "medium", "low"]


def test_suppressed_duplicate_does_not_extend_ttl() -> None:
    """Defect 3: Suppressed duplicates must not reset or extend the TTL window."""
    bus = EventBus(dedup_ttl=5.0)
    seen: list[float] = []
    bus.subscribe("orders", lambda e: seen.append(e.timestamp))

    assert bus.publish(Event("e1", "orders", 10.0)) is True   # Accepted; window [10.0, 15.0)
    assert bus.publish(Event("e1", "orders", 13.0)) is False  # Suppressed; reference stays 10.0
    assert bus.publish(Event("e1", "orders", 16.0)) is True   # 16.0 - 10.0 >= 5.0 -> Accepted
    assert seen == [10.0, 16.0]


def test_handler_exception_is_isolated_and_logged_to_dead_letters() -> None:
    """Defect 4: A failing subscriber must be recorded in dead_letters without blocking others."""
    bus = EventBus(dedup_ttl=5.0)
    delivered: list[str] = []

    def failing_handler(e: Event) -> None:
        raise RuntimeError("downstream timeout")

    def healthy_handler(e: Event) -> None:
        delivered.append(e.event_id)

    bus.subscribe("orders", failing_handler, priority=5)
    bus.subscribe("orders", healthy_handler, priority=5)

    accepted = bus.publish(Event("e1", "orders", 1.0))
    assert accepted is True
    assert delivered == ["e1"]
    assert len(bus.dead_letters) == 1
    assert bus.dead_letters[0].handler_name == "failing_handler"
    assert "downstream timeout" in bus.dead_letters[0].error_message


def test_replay_includes_exact_since_timestamp_boundary() -> None:
    """Defect 5: `replay` must include events where `timestamp == since_timestamp`."""
    bus = EventBus(dedup_ttl=5.0)
    bus.publish(Event("e1", "orders", 10.0))
    bus.publish(Event("e2", "orders", 15.0))
    bus.publish(Event("e3", "orders", 20.0))

    replayed = bus.replay("orders", since_timestamp=15.0)
    assert [e.event_id for e in replayed] == ["e2", "e3"]