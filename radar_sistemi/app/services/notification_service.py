"""
app/services/notification_service.py — v5 (Phase 2 §13): Notification
Service, a NEW module.

NOTE (IMPORTANT, scope): third-party provider integration (Twilio/SES/
FCM/HTTP webhook client) is outside this prototype's NETWORK PERMISSIONS
and requires PRODUCTION secrets (API keys) — so each `_Sender` ONLY logs
its INTENT ("would send") and does NOT perform actual delivery. The
structure (interface + retry + journal) is ready to be REPLACED with a
real provider AT ANY TIME (see the `_Sender` subclasses).
"""
from typing import Optional

from ..core.logger import get_logger
from ..exceptions import NotificationException
from ..repositories.notification_repository import NotificationRepository

logger = get_logger("services.notification")


class _Sender:
    channel = "ABSTRACT"

    def send(self, recipient: str, subject: Optional[str], message: str) -> None:
        raise NotImplementedError


class _SMSSender(_Sender):
    channel = "SMS"

    def send(self, recipient: str, subject, message: str) -> None:
        logger.info(f"[STUB SMS] -> {recipient}: {message}")


class _EmailSender(_Sender):
    channel = "EMAIL"

    def send(self, recipient: str, subject: Optional[str], message: str) -> None:
        logger.info(f"[STUB EMAIL] -> {recipient} subject={subject!r}: {message}")


class _PushSender(_Sender):
    channel = "PUSH"

    def send(self, recipient: str, subject, message: str) -> None:
        logger.info(f"[STUB PUSH] -> {recipient}: {message}")


class _WebhookSender(_Sender):
    channel = "WEBHOOK"

    def send(self, recipient: str, subject, message: str) -> None:
        logger.info(f"[STUB WEBHOOK] -> {recipient}: {message}")


_SENDERS = {s.channel: s() for s in (_SMSSender, _EmailSender, _PushSender, _WebhookSender)}


class NotificationService:
    def __init__(self, notification_repository: NotificationRepository):
        self.notification_repository = notification_repository

    def send_with_retry(self, channel: str, recipient: str, message: str,
                         subject: Optional[str] = None, max_attempts: int = 3) -> bool:
        if channel not in _SENDERS:
            raise NotificationException(f"Unknown channel: {channel}")
        notification_id = self.notification_repository.create(channel, recipient, message, subject)

        sender = _SENDERS[channel]
        last_error = None
        for attempt in range(1, max_attempts + 1):
            try:
                sender.send(recipient, subject, message)
                self.notification_repository.mark_attempt(notification_id, True)
                return True
            except Exception as exc:  # stub senders normally don't error, real providers might
                last_error = str(exc)
                logger.warning(f"Notification attempt {attempt}/{max_attempts} failed: {exc}")

        self.notification_repository.mark_attempt(notification_id, False, last_error)
        return False

    # --- EventBus subscribers (see composition_root.py: subscribe) ---
    def notify_violation_created(self, event) -> None:
        payload = event.payload
        if payload.get("is_exempt"):
            return
        self.send_with_retry("EMAIL", "violations@az-radar.gov.az",
                              f"New violation: plate={payload['plate']} fine={payload['fine_amount']}",
                              subject="New violation recorded")

    def notify_radar_offline(self, event) -> None:
        payload = event.payload
        self.send_with_retry("SMS", "+994000000000",
                              f"Radar OFFLINE: {payload['radar_code']}")
