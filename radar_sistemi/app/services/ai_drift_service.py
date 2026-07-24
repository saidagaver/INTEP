"""
app/services/ai_drift_service.py — AI Model Drift Detection.

This implementation is built on top of the DB-persisted
`AIFeedbackRecord` schema, rather than an in-memory data structure, so
drift detection reflects the same feedback records the rest of the
platform (AI model governance, human review) operates on.

DIFFERENCE from a naive baseline-comparison approach: it does not
require a free-standing "baseline_
confidence"/"baseline_accuracy" VALUE from the caller (external
parameters stored nowhere). This version instead splits the SAME model's
last N events into TWO WINDOWS (the latest half = "recent", the earlier
half = "baseline") and computes drift BETWEEN these two windows — this is
a simpler design that can be obtained DIRECTLY from the already-existing
`CVDetectionEvent` table, requiring no external storage.

This service:
- does NOT make legal decisions;
- does NOT create fines;
- does NOT automatically CHANGE/DEACTIVATE the AI model;
- only detects whether the model's behavior has CHANGED OVER TIME and
  REPORTS this to roles such as AI Administrator/Security Administrator.

Architecture:

    CVDetectionEvent (REVIEWED by a human: APPROVED/REJECTED)
          ↓
    AIDriftService.analyze()
          ↓
    DriftReport (STABLE / WARNING / DRIFT)
          ↓
    AI Administrator decision (retrain the model / withdraw it / continue)
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import List

from ..core.db_protocol import RowLike
from ..security.rbac import require_permission
from .audit_service import AuditService
from .authorization_service import AuthorizationService


class DriftStatus(str, Enum):
    """The AI model's drift status."""

    STABLE = "stable"
    WARNING = "warning"
    DRIFT = "drift"


@dataclass(frozen=True)
class DriftReport:
    """The result of an AI model drift analysis (immutable).

    When model drift is detected, the system ONLY raises a warning —
    automatically deactivating the model is NOT this layer's
    responsibility (the same principle is preserved as in the original
    `app/ai/drift/drift_detector.py`)."""

    model_id: int
    status: DriftStatus
    sample_count: int
    recent_average_confidence: float
    baseline_average_confidence: float
    recent_false_positive_rate: float
    baseline_false_positive_rate: float
    confidence_drift: float
    accuracy_drift: float
    message: str


class AIDriftService:
    # The SAME default thresholds as in the original drift_detector.py (§ audit document).
    _WARNING_CONFIDENCE_DRIFT = 0.05
    _DRIFT_CONFIDENCE_DRIFT = 0.10
    _WARNING_ACCURACY_DRIFT = 0.05
    _DRIFT_ACCURACY_DRIFT = 0.10
    _MINIMUM_SAMPLES = 10

    def __init__(self, cv_repository, ai_model_repository,
                 authorization_service: AuthorizationService, audit_service: AuditService):
        self.cv_repository = cv_repository
        self.ai_model_repository = ai_model_repository
        self.authorization_service = authorization_service
        self.audit_service = audit_service

    @require_permission("CAN_MANAGE_AI_MODELS")
    def analyze(self, actor_username: str, model_id: int, window_size: int = 20) -> DriftReport:
        """Takes the given model's last `2 * window_size` reviewed
        (APPROVED/REJECTED) events, splits them into TWO WINDOWS (the
        latest `window_size` = recent, the preceding `window_size` =
        baseline), and analyzes the difference between them. If there is
        not enough data (fewer than `_MINIMUM_SAMPLES` across both
        windows combined), STABLE + an explanatory message is returned
        (no exception is raised — this is an expected, normal case, e.g.
        when a model was just registered)."""
        rows = self.cv_repository.list_reviewed_events_for_model(model_id, limit=2 * window_size)
        report = self._analyze_rows(model_id, rows, window_size)
        self.audit_service.log(
            actor_username, "ai_drift_analyzed",
            f"model_id={model_id} status={report.status.value} "
            f"confidence_drift={report.confidence_drift:.3f} accuracy_drift={report.accuracy_drift:.3f}",
        )
        return report

    def _analyze_rows(self, model_id: int, rows: List[RowLike], window_size: int) -> DriftReport:
        total = len(rows)
        if total < self._MINIMUM_SAMPLES:
            return DriftReport(
                model_id=model_id, status=DriftStatus.STABLE, sample_count=total,
                recent_average_confidence=0.0, baseline_average_confidence=0.0,
                recent_false_positive_rate=0.0, baseline_false_positive_rate=0.0,
                confidence_drift=0.0, accuracy_drift=0.0,
                message=(f"Analiz üçün kifayət qədər baxılmış hadisə yoxdur "
                         f"({total} < {self._MINIMUM_SAMPLES})."),
            )

        # rows are already sorted by detected_at DESC — the first `window_size` = most recent.
        recent = rows[:window_size]
        baseline = rows[window_size:2 * window_size] or recent  # no history: compare against itself (drift=0)

        recent_conf, recent_fp = self._window_stats(recent)
        baseline_conf, baseline_fp = self._window_stats(baseline)

        confidence_drift = abs(recent_conf - baseline_conf)
        # "accuracy" = 1 - false_positive_rate (false-negatives are not tracked
        # separately in this scheme, because NO CVDetectionEvent is CREATED for
        # events the AI "did not detect" — this is a documented, accepted
        # limitation, not an oversight).
        accuracy_drift = abs((1 - recent_fp) - (1 - baseline_fp))

        status, message = self._classify(confidence_drift, accuracy_drift, total)

        return DriftReport(
            model_id=model_id, status=status, sample_count=total,
            recent_average_confidence=recent_conf, baseline_average_confidence=baseline_conf,
            recent_false_positive_rate=recent_fp, baseline_false_positive_rate=baseline_fp,
            confidence_drift=confidence_drift, accuracy_drift=accuracy_drift, message=message,
        )

    @staticmethod
    def _window_stats(rows: List[RowLike]) -> tuple:
        """`confidence` is stored in the DB on a 0-100 scale (see the
        migration 0004 CHECK constraint) — here it is normalized to a 0-1
        scale so it can be compared on the SAME scale as `accuracy_drift`
        (which is naturally 0-1)."""
        n = len(rows)
        if n == 0:
            return 0.0, 0.0
        avg_confidence = (sum(r["confidence"] for r in rows) / n) / 100.0
        false_positive_rate = sum(1 for r in rows if r["status"] == "REJECTED") / n
        return avg_confidence, false_positive_rate

    def _classify(self, confidence_drift: float, accuracy_drift: float, sample_count: int) -> tuple:
        if confidence_drift >= self._DRIFT_CONFIDENCE_DRIFT or accuracy_drift >= self._DRIFT_ACCURACY_DRIFT:
            return DriftStatus.DRIFT, (
                f"Ciddi drift aşkarlandı ({sample_count} hadisə əsasında) — "
                f"modelin YENİDƏN qiymətləndirilməsi tövsiyə olunur."
            )
        if confidence_drift >= self._WARNING_CONFIDENCE_DRIFT or accuracy_drift >= self._WARNING_ACCURACY_DRIFT:
            return DriftStatus.WARNING, (
                f"Xəbərdarlıq səviyyəsində dəyişiklik aşkarlandı ({sample_count} hadisə əsasında) — "
                f"izləməyə davam edin."
            )
        return DriftStatus.STABLE, f"Model sabitdir ({sample_count} hadisə əsasında)."
