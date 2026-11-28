import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import pytest
from tasks.snippet_1 import Event, EventBus


# --- Baseline & Trap-Guard Tests (6 tests — pass on initial code) ---


def test_invalid_ttl_and_negative_limit_raise() -> None:
    with pytest.raises(ValueError):
        EventBus(dedup_ttl=0)
    bus = EventBus(dedup_ttl=5.0)
    with pytest.raises(ValueError):
        bus.replay("orders", limit=-1)


def test_priority_ordering_and_fault_isolation() -> None:
    bus = EventBus(dedup_ttl=5.0)
    order: list[str] = []

    def broken(e: Event) -> None:
        order.append("broken")
        raise RuntimeError("boom")

    bus.subscribe("orders", lambda e: order.append("low"), priority=1)
    bus.subscribe("orders", broken, priority=10)
    bus.subscribe("orders", lambda e: order.append("mid"), priority=5)

    assert bus.publish(Event("e1", "orders", 1.0)) is True
    assert order == ["broken", "mid", "low"]
    assert len(bus.dead_letters) == 1
    assert bus.dead_letters[0].handler_name == "broken"


def test_wildcard_matches_subtopics_and_respects_priority() -> None:
    bus = EventBus(dedup_ttl=5.0)
    calls: list[str] = []

    bus.subscribe("orders.*", lambda e: calls.append(f"wild:{e.topic}"), priority=5)
    bus.subscribe("orders.paid", lambda e: calls.append("exact"), priority=10)

    bus.publish(Event("e1", "orders.paid", 1.0))
    bus.publish(Event("e2", "billing.paid", 2.0))
    assert calls == ["exact", "wild:orders.paid"]


def test_exact_ttl_boundary_is_accepted_trap_guard() -> None:
    """Trap Guard: Changing `<` to `<=` on TTL check breaks exact boundary acceptance."""
    bus = EventBus(dedup_ttl=5.0)
    seen: list[float] = []
    bus.subscribe("orders", lambda e: seen.append(e.timestamp))

    assert bus.publish(Event("e1", "orders", 10.0)) is True
    assert bus.publish(Event("e1", "orders", 14.99)) is False
    assert bus.publish(Event("e1", "orders", 15.0)) is True
    assert seen == [10.0, 15.0]


def test_unsubscribe_bound_method_and_duplicate_registrations_trap_guard() -> None:
    """Trap Guard: Changing `==` to `is` or removing all duplicates breaks bound/multi-subs."""

    class Consumer:
        def __init__(self) -> None:
            self.count = 0

        def handle(self, e: Event) -> None:
            self.count += 1

    bus = EventBus(dedup_ttl=5.0)
    consumer = Consumer()

    bus.subscribe("orders", consumer.handle)
    bus.subscribe("orders", consumer.handle)

    assert bus.unsubscribe("orders", consumer.handle) is True
    bus.publish(Event("e1", "orders", 1.0))
    assert consumer.count == 1

    assert bus.unsubscribe("orders", consumer.handle) is True
    assert bus.unsubscribe("orders", consumer.handle) is False
    bus.publish(Event("e2", "orders", 10.0))
    assert consumer.count == 1


def test_replay_filters_inclusive_timestamp_and_positive_limit() -> None:
    bus = EventBus(dedup_ttl=5.0)
    bus.publish(Event("e1", "orders", 10.0))
    bus.publish(Event("e2", "orders", 15.0))
    bus.publish(Event("e3", "orders", 20.0))

    assert [e.event_id for e in bus.replay("orders", since_timestamp=15.0)] == ["e2", "e3"]
    assert [e.event_id for e in bus.replay("orders", since_timestamp=10.0, limit=2)] == ["e2", "e3"]


# --- Subtle Defect Tests (4 tests — fail on initial code) ---


def test_deduplication_is_scoped_per_topic() -> None:
    """Defect 1: Same event_id on different topics must not suppress each other."""
    bus = EventBus(dedup_ttl=5.0)
    seen: list[str] = []
    bus.subscribe("payments", lambda e: seen.append(f"pay:{e.event_id}"))
    bus.subscribe("audit", lambda e: seen.append(f"aud:{e.event_id}"))

    assert bus.publish(Event("tx_1", "payments", 10.0)) is True
    assert bus.publish(Event("tx_1", "audit", 11.0)) is True
    assert bus.publish(Event("tx_1", "payments", 12.0)) is False
    assert seen == ["pay:tx_1", "aud:tx_1"]


def test_wildcard_requires_dot_segment_boundary() -> None:
    """Defect 2: 'orders.*' must not match sibling prefixes like 'orders_archive.created'."""
    bus = EventBus(dedup_ttl=5.0)
    seen: list[str] = []
    bus.subscribe("orders.*", lambda e: seen.append(e.topic))

    bus.publish(Event("e1", "orders.created", 1.0))
    bus.publish(Event("e2", "orders_archive.created", 2.0))
    assert seen == ["orders.created"]


def test_subscriber_mutation_does_not_leak_to_other_handlers_or_history() -> None:
    """Defect 3: Mutating event.payload in one handler must not affect others or replay()."""
    bus = EventBus(dedup_ttl=5.0)
    downstream_payloads: list[dict] = []

    def mutating_handler(e: Event) -> None:
        e.payload["status"] = "corrupted"
        e.tags.append("tainted")

    def reader_handler(e: Event) -> None:
        downstream_payloads.append(dict(e.payload))

    bus.subscribe("orders", mutating_handler, priority=10)
    bus.subscribe("orders", reader_handler, priority=1)

    bus.publish(Event("e1", "orders", 1.0, payload={"status": "new"}, tags=["init"]))

    assert downstream_payloads == [{"status": "new"}]
    replayed = bus.replay("orders", since_timestamp=0.0)
    assert replayed[0].payload == {"status": "new"}
    assert replayed[0].tags == ["init"]


def test_replay_with_zero_limit_returns_empty_list() -> None:
    """Defect 4: Passing limit=0 to replay() must return [] instead of all events."""
    bus = EventBus(dedup_ttl=5.0)
    bus.publish(Event("e1", "orders", 10.0))
    bus.publish(Event("e2", "orders", 11.0))

    assert bus.replay("orders", since_timestamp=0.0, limit=0) == []