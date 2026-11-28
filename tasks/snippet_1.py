import copy
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Event:
    """Domain event published through the EventBus."""

    event_id: str
    topic: str
    timestamp: float
    payload: dict[str, Any] = field(default_factory=dict)
    tags: list[str] = field(default_factory=list)


@dataclass
class Subscription:
    pattern: str
    callback: Callable[[Event], None]
    priority: int = 0


@dataclass
class DeadLetter:
    event: Event
    handler_name: str
    error_message: str


class EventBus:
    """In-memory topic-based event bus with TTL deduplication, wildcard routing,
    priority dispatch, fault isolation, and replay.
    """

    def __init__(self, dedup_ttl: float = 5.0) -> None:
        if dedup_ttl <= 0:
            raise ValueError("dedup_ttl must be positive")
        self.dedup_ttl = float(dedup_ttl)
        self._subscribers: dict[str, list[Subscription]] = {}
        self._accepted_at: dict[str, float] = {}
        self._history: list[Event] = []
        self.dead_letters: list[DeadLetter] = []

    def subscribe(
        self,
        topic_pattern: str,
        callback: Callable[[Event], None],
        priority: int = 0,
    ) -> None:
        """Register a callback for an exact topic or '<prefix>.*' wildcard pattern."""
        subs = self._subscribers.setdefault(topic_pattern, [])
        subs.append(Subscription(pattern=topic_pattern, callback=callback, priority=priority))
        subs.sort(key=lambda sub: sub.priority, reverse=True)

    def unsubscribe(
        self,
        topic_pattern: str,
        callback: Callable[[Event], None],
    ) -> bool:
        """Remove a single matching registration for `callback` under `topic_pattern`."""
        subs = self._subscribers.get(topic_pattern, [])
        for idx, sub in enumerate(subs):
            if sub.callback == callback:
                subs.pop(idx)
                return True
        return False

    @staticmethod
    def _matches(pattern: str, topic: str) -> bool:
        if pattern.endswith(".*"):
            prefix = pattern[:-2]
            return topic.startswith(prefix)
        return pattern == topic

    def publish(self, event: Event) -> bool:
        """Publish `event` to matching subscribers if not suppressed by TTL deduplication."""
        last_accepted = self._accepted_at.get(event.event_id)
        if last_accepted is not None and (event.timestamp - last_accepted) < self.dedup_ttl:
            return False

        self._accepted_at[event.event_id] = event.timestamp
        self._history.append(event)

        matching_subs: list[Subscription] = []
        for pattern, subs in self._subscribers.items():
            if self._matches(pattern, event.topic):
                matching_subs.extend(subs)

        matching_subs.sort(key=lambda sub: sub.priority, reverse=True)

        for sub in matching_subs:
            try:
                sub.callback(event)
            except Exception as exc:
                handler_name = getattr(sub.callback, "__name__", repr(sub.callback))
                self.dead_letters.append(
                    DeadLetter(
                        event=copy.deepcopy(event),
                        handler_name=handler_name,
                        error_message=str(exc),
                    )
                )

        return True

    def replay(
        self,
        topic: str,
        since_timestamp: float = 0.0,
        limit: int | None = None,
    ) -> list[Event]:
        """Return historical accepted events for exact `topic` from `since_timestamp`."""
        if limit is not None and limit < 0:
            raise ValueError("limit cannot be negative")

        matched = [
            copy.deepcopy(evt)
            for evt in self._history
            if evt.topic == topic and evt.timestamp >= since_timestamp
        ]
        if limit:
            return matched[-limit:]
        return matched


if __name__ == "__main__":
    bus = EventBus(dedup_ttl=5.0)
    log: list[str] = []

    bus.subscribe("orders.*", lambda e: log.append(f"wildcard:{e.topic}:{e.event_id}"))
    bus.subscribe("orders.created", lambda e: log.append(f"exact:{e.event_id}"), priority=10)

    print("Publish 1:", bus.publish(Event("e1", "orders.created", 10.0, {"amount": 50})))
    print("Publish dup:", bus.publish(Event("e1", "orders.created", 12.0, {"amount": 50})))
    print("Log:", log)
    print("Replay:", [e.event_id for e in bus.replay("orders.created", since_timestamp=10.0)])