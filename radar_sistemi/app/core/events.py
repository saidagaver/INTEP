"""
app/core/events.py — v5 (Phase 2 §18): Event System.

KEPT DELIBERATELY MINIMAL: this is NOT an external message queue (Kafka/
RabbitMQ) — the CURRENT single-process architecture does not need such
infrastructure (see the "Tier C" note in this project's README). This is
a synchronous, in-process publish/subscribe: `publish()` calls all
subscribers IMMEDIATELY, on the SAME THREAD. The goal is to reduce DIRECT
coupling between modules (e.g. `FineService` publishes the
`ViolationCreated` event INSTEAD OF calling `NotificationService`
DIRECTLY; who listens is IRRELEVANT to FineService).

At the production migration: `EventBus.publish()`'s implementation may
change (e.g. push to a Kafka producer), BUT the `publish(event_name,
payload)` SIGNATURE stays the SAME — calling code remains UNTOUCHED.

Standard events (see `event_names.py`): VehiclePassed, ViolationCreated,
LawChanged, RadarOffline, AdminLoggedIn.
"""
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Dict, List

from ..utils.datetime_utils import now_azt
from .logger import get_logger

logger = get_logger("core.events")


@dataclass(frozen=True)
class Event:
    name: str
    payload: Dict[str, Any]
    occurred_at: datetime = field(default_factory=now_azt)


Handler = Callable[[Event], None]


class EventBus:
    """A SINGLE instance in the application (created at the composition
    root). A subscriber that raises does NOT prevent OTHER subscribers
    from running — the error is logged and swallowed (one listener's
    error must NOT CRASH the whole publish chain)."""

    def __init__(self):
        self._subscribers: Dict[str, List[Handler]] = defaultdict(list)

    def subscribe(self, event_name: str, handler: Handler) -> None:
        self._subscribers[event_name].append(handler)

    def unsubscribe(self, event_name: str, handler: Handler) -> None:
        if handler in self._subscribers.get(event_name, []):
            self._subscribers[event_name].remove(handler)

    def publish(self, event_name: str, payload: Dict[str, Any]) -> Event:
        event = Event(name=event_name, payload=payload)
        for handler in list(self._subscribers.get(event_name, [])):
            try:
                handler(event)
            except Exception:
                logger.exception(f"Event handler raised an error: event={event_name} handler={handler!r}")
        return event
