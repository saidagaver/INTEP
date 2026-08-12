"""
app/integrations/integration_hub.py — CENTRAL registry of adapters +
a simple retry/dead-letter-queue simulation (§20 — "Enterprise
Integration Platform").
"""
from dataclasses import dataclass
from typing import Any, Callable, List

from ..core.logger import get_logger

logger = get_logger("integrations.hub")


@dataclass
class DeadLetterItem:
    payload: Any
    error: str
    attempts: int


class IntegrationHub:
    """`dispatch()` tries the function that processes an event up to
    `max_attempts` times; if all attempts fail it goes into the "dead
    letter" list (in a real system this would be a Kafka DLQ topic)."""

    def __init__(self, max_attempts: int = 3):
        self.max_attempts = max_attempts
        self._dead_letters: List[DeadLetterItem] = []

    def dispatch(self, payload: Any, handler: Callable[[Any], None]) -> bool:
        # `DeadLetterItem.error` is `str` (never `Optional`) — starting
        # from `""` rather than `None` keeps that true even in the
        # degenerate `max_attempts <= 0` case (the `for` loop body would
        # never run, so `last_error` would otherwise stay `None`).
        last_error: str = ""
        for attempt in range(1, self.max_attempts + 1):
            try:
                handler(payload)
                return True
            except Exception as exc:
                last_error = str(exc)
                logger.warning(f"Integration dispatch attempt {attempt}/{self.max_attempts} failed: {exc}")
        self._dead_letters.append(DeadLetterItem(payload=payload, error=last_error, attempts=self.max_attempts))
        logger.error(f"Integration dispatch moved to DEAD-LETTER: {last_error}")
        return False

    def list_dead_letters(self) -> List[DeadLetterItem]:
        return list(self._dead_letters)

    def requeue_dead_letter(self, index: int, handler: Callable[[Any], None]) -> bool:
        item = self._dead_letters.pop(index)
        return self.dispatch(item.payload, handler)
