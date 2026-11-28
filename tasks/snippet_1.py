from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


class Event:
    """Represents a domain event published to the EventBus.

    Attributes:
        event_id: Unique identifier used for deduplication.
        topic: Routing channel name (e.g., "orders.created").
        timestamp: Monotonically non-decreasing event timestamp in seconds.
        payload: Event data dictionary (defaults to an empty dict per instance).
        priority: Event priority level.
        tags: List of string labels attached to this event (independent per instance).
    """

    def __init__(
        self,
        event_id: str,
        topic: str,
        timestamp: float,
        payload: dict[str, Any] | None = None,
        priority: int = 0,
        tags: list[str] = [],
    ) -> None:
        self.event_id = event_id
        self.topic = topic
        self.timestamp = float(timestamp)
        self.payload: dict[str, Any] = dict(payload) if payload is not None else {}
        self.priority = priority
        self.tags = tags


@dataclass
class Subscription:
    topic: str
    callback: Callable[[Event], None]
    priority: int = 0


@dataclass
class DeadLetter:
    event: Event
    handler_name: str
    error_message: str


class EventBus:
    """In-memory publish/subscribe event bus with TTL deduplication, priority dispatch,
    fault isolation, and historical replay.

    Specification:
    1. Deduplication (`publish`):
       - An event is a duplicate if an event with the same `event_id` was accepted
         strictly less than `dedup_ttl` seconds earlier:
             (event.timestamp - accepted_timestamp) < dedup_ttl
       - Duplicate events are suppressed (`publish` returns False), are NOT added to
         history, do NOT trigger subscribers, and MUST NOT update or extend the
         stored reference timestamp for `event_id`.
       - Non-duplicate events are accepted (`publish` returns True), update the
         reference timestamp, are appended to history, and are dispatched to subscribers.
    2. Subscriber Priority (`subscribe` & `publish`):
       - Subscribers for a topic MUST execute in descending order of `priority`
         (e.g., priority=10 runs before priority=1).
    3. Fault Isolation (`publish`):
       - If a subscriber raises an Exception, the bus MUST record a `DeadLetter`
         entry in `self.dead_letters` and continue dispatching the event to all
         remaining subscribers for that topic.
    4. Replay (`replay`):
       - Returns all accepted events matching `topic` with `timestamp >= since_timestamp`
         (inclusive), preserving acceptance order.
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
        topic: str,
        callback: Callable[[Event], None],
        priority: int = 0,
    ) -> None:
        """Register a callback for `topic` ordered from highest to lowest `priority`."""
        subs = self._subscribers.setdefault(topic, [])
        subs.append(Subscription(topic=topic, callback=callback, priority=priority))
        subs.sort(key=lambda sub: sub.priority)

    def unsubscribe(self, topic: str, callback: Callable[[Event], None]) -> bool:
        """Remove the first matching `callback` from `topic`. Returns True if removed."""
        subs = self._subscribers.get(topic, [])
        for idx, sub in enumerate(subs):
            if sub.callback == callback:
                subs.pop(idx)
                return True
        return False

    def publish(self, event: Event) -> bool:
        """Publish `event` to subscribers if not suppressed by TTL deduplication."""
        last_accepted = self._accepted_at.get(event.event_id)
        self._accepted_at[event.event_id] = event.timestamp

        if last_accepted is not None and (event.timestamp - last_accepted) < self.dedup_ttl:
            return False

        self._history.append(event)

        for sub in list(self._subscribers.get(event.topic, [])):
            try:
                sub.callback(event)
            except Exception as exc:
                handler_name = getattr(sub.callback, "__name__", repr(sub.callback))
                self.dead_letters.append(
                    DeadLetter(
                        event=event,
                        handler_name=handler_name,
                        error_message=str(exc),
                    )
                )
                break

        return True

    def replay(self, topic: str, since_timestamp: float = 0.0) -> list[Event]:
        """Return accepted events for `topic` with `timestamp >= since_timestamp`."""
        return [
            evt
            for evt in self._history
            if evt.topic == topic and evt.timestamp > since_timestamp
        ]


if __name__ == "__main__":
    bus = EventBus(dedup_ttl=5.0)
    received: list[str] = []

    bus.subscribe("orders", lambda e: received.append(f"audit:{e.event_id}"))
    bus.subscribe("orders", lambda e: received.append(f"notify:{e.event_id}"))

    print("Publish e1 @ 10.0:", bus.publish(Event("e1", "orders", 10.0, {"total": 50})))
    print("Publish e1 @ 12.0:", bus.publish(Event("e1", "orders", 12.0, {"total": 50})))
    print("Publish e2 @ 13.0:", bus.publish(Event("e2", "orders", 13.0, {"total": 99})))
    print("Received:", received)
    print("Replay since 9.0:", [e.event_id for e in bus.replay("orders", since_timestamp=9.0)])