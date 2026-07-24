"""
app/services/fine_service.py — v5 (Phase 2 §7): the FULL conversion of
fine_engine.py into a Rule Engine.

**Dynamic Rule**: the fine AMOUNT/points are NEVER hard-coded — they are
ALWAYS read via `LawService.get_effective()` (see `law_repository.py`),
from the version effective on the date the violation OCCURRED (inherited
from v4) — the requirement "if the law changes, the code must not change"
is now FULLY satisfied.

**Repeat Offender**: `_repeat_offender_surcharge()` — an additional
percentage based on the count of ACTIVE (not cancelled) violations for
the same plate over the last 12 months.

**Discount**: `_first_offense_discount()` — a small discount if the plate
has NO prior violations (illustrative policy — OFFICIAL CONFIRMATION IS
REQUIRED, same note as in `law_data.py`).

**Exemption**: Whitelist (from v4), + NEW: `EXEMPT_REASONS` (EMERGENCY/
POLICE/MILITARY) — the caller (radar/AI layer) can pass this reason.

**Multiple Violations**: if several flags are detected in one crossing,
this service is called SEPARATELY for EACH one (orchestration is in
`TrafficProcessingService`) — the Rule Engine evaluates each call
INDEPENDENTLY here.

**Appeals**: the cancellation/amendment flow is NO LONGER in this module
— as the v5 analog of `violation_lifecycle`, it now lives in the
`ViolationLifecycleMixin` at the end of this file (kept in the same
service so that ALL decision logic about a Violation is consolidated in
one place).
"""
from datetime import datetime, timedelta
from typing import Optional, Tuple

from ..core.events import EventBus
from ..events.event_names import VIOLATION_CREATED
from ..models.entities import ViolationEntity
from ..security.rbac import require_permission
from ..utils.datetime_utils import now_azt
from .audit_service import AuditService
from .authorization_service import AuthorizationService
from .evidence_service import EvidenceService
from .law_service import LawService

EXEMPT_REASONS = {"EMERGENCY", "POLICE", "MILITARY"}

# Illustrative Rule Engine policy (OFFICIAL CONFIRMATION IS REQUIRED — see law_data.py):
_REPEAT_OFFENDER_WINDOW_DAYS = 365
_REPEAT_OFFENDER_SURCHARGE_PER_VIOLATION = 0.10   # +10% for each prior active violation
_REPEAT_OFFENDER_SURCHARGE_CAP = 0.50              # maximum +50%
_FIRST_OFFENSE_DISCOUNT = 0.10                      # -10% if this is the first violation


class FineService:
    def __init__(self, violation_repository, whitelist_repository, law_service: LawService,
                 evidence_service: EvidenceService, authorization_service: AuthorizationService,
                 audit_service: AuditService, event_bus: Optional[EventBus] = None):
        self.violation_repository = violation_repository
        self.whitelist_repository = whitelist_repository
        self.law_service = law_service
        self.evidence_service = evidence_service
        self.authorization_service = authorization_service
        self.audit_service = audit_service
        self.event_bus = event_bus

    def _repeat_offender_surcharge(self, plate: str, occurred_at: datetime) -> Tuple[float, int]:
        # Type-safety hardening pass: this method has ALWAYS actually
        # returned a 2-tuple (see the line below) — the `-> float`
        # annotation was simply WRONG (the caller, `calculate_fine`,
        # already unpacks two values via `surcharge_pct, prior_count =
        # self._repeat_offender_surcharge(...)`).
        since = (occurred_at - timedelta(days=_REPEAT_OFFENDER_WINDOW_DAYS)).isoformat()
        prior_count = self.violation_repository.count_active_by_plate_since(plate, since)
        return min(prior_count * _REPEAT_OFFENDER_SURCHARGE_PER_VIOLATION, _REPEAT_OFFENDER_SURCHARGE_CAP), prior_count

    def calculate_fine(self, plate: str, law_code: Optional[str], occurred_at: datetime,
                        exempt_reason: Optional[str] = None):
        """Returns: (final_fine, final_points, is_exempt, breakdown_notes)."""
        is_exempt = self.whitelist_repository.is_whitelisted(plate) or (
            exempt_reason is not None and exempt_reason.upper() in EXEMPT_REASONS
        )
        if is_exempt or not law_code:
            return 0.0, 0, is_exempt, ["exempt" if is_exempt else "law_code yoxdur"]

        article = self.law_service.get_effective(law_code, occurred_at)
        base_fine, base_points = article.fine_amount, article.penalty_points or 0

        notes = [f"base_fine={base_fine}"]
        surcharge_pct, prior_count = self._repeat_offender_surcharge(plate, occurred_at)
        discount_pct = _FIRST_OFFENSE_DISCOUNT if prior_count == 0 else 0.0

        net_pct = 1.0 + surcharge_pct - discount_pct
        final_fine = round(base_fine * net_pct, 2)

        if surcharge_pct:
            notes.append(f"repeat_offender_surcharge=+{surcharge_pct * 100:.0f}% ({prior_count} əvvəlki pozuntu)")
        if discount_pct:
            notes.append(f"first_offense_discount=-{discount_pct * 100:.0f}%")

        return final_fine, base_points, False, notes

    def create_violation(self, plate: str, violation_type: str, radar_from: Optional[str],
                          radar_to: Optional[str], distance_km: Optional[float],
                          duration_sec: Optional[float], measured_speed: Optional[float],
                          limit_used: Optional[float], law_code: Optional[str],
                          photo_path: Optional[str], occurred_at: datetime,
                          route_path: Optional[str] = None,
                          exempt_reason: Optional[str] = None) -> int:
        fine, points, is_exempt, notes = self.calculate_fine(plate, law_code, occurred_at, exempt_reason)
        occurred_iso = occurred_at.isoformat()
        content_hash = self.evidence_service.compute_hash(plate, violation_type, law_code, fine, occurred_iso)

        violation_id = self.violation_repository.create(ViolationEntity(
            id=None, plate=plate, violation_type=violation_type, radar_from=radar_from,
            radar_to=radar_to, route_path=route_path, distance_km=distance_km,
            duration_sec=duration_sec, measured_speed=measured_speed, limit_used=limit_used,
            law_code=law_code, fine_amount=fine, penalty_points=points, is_exempt=int(is_exempt),
            photo_path=photo_path, occurred_at=occurred_iso, created_at=now_azt().isoformat(),
            status="ACTIVE", hash=content_hash,
        ))
        self.evidence_service.record_evidence("Violation", violation_id, content_hash)

        self.audit_service.log("system", "violation_created",
                                f"plate={plate} type={violation_type} law={law_code} fine={fine} "
                                f"points={points} exempt={is_exempt} notes={'; '.join(notes)}",
                                after_value=f"hash={content_hash}")
        if self.event_bus:
            self.event_bus.publish(VIOLATION_CREATED, {
                "violation_id": violation_id, "plate": plate, "fine_amount": fine, "is_exempt": is_exempt,
            })
        return violation_id

    # --- Violation lifecycle (continuation of §6/§7 within v5) ---
    @require_permission("CAN_REVIEW_VIOLATION")
    def file_appeal(self, actor_username: str, violation_id: int, appeal_reason: str) -> None:
        before = self.violation_repository.get_by_id(violation_id).status
        self.violation_repository.update_lifecycle(
            violation_id, status="APPEALED", appeal_reason=appeal_reason,
            appeal_filed_at=now_azt().isoformat(),
        )
        self.audit_service.log(actor_username, "file_appeal", f"violation_id={violation_id}: {appeal_reason}",
                                before_value=before, after_value="APPEALED")

    @require_permission("CAN_APPROVE_APPEAL")
    def review_violation(self, actor_username: str, violation_id: int, decision: str,
                          review_notes: str = "") -> None:
        if decision not in ("UPHELD", "OVERTURNED", "PARTIAL"):
            raise ValueError("decision 'UPHELD', 'OVERTURNED' və ya 'PARTIAL' olmalıdır")
        before = self.violation_repository.get_by_id(violation_id).status
        new_status = "CANCELLED" if decision == "OVERTURNED" else "ACTIVE"
        self.violation_repository.update_lifecycle(
            violation_id, status=new_status, decision=decision, review_notes=review_notes,
            reviewed_by=actor_username, reviewed_at=now_azt().isoformat(),
        )
        self.audit_service.log(actor_username, "review_violation",
                                f"violation_id={violation_id} decision={decision}: {review_notes}",
                                before_value=before, after_value=new_status)

    @require_permission("CAN_DELETE_VIOLATION")
    def cancel_violation(self, actor_username: str, violation_id: int, cancel_reason: str) -> None:
        before = self.violation_repository.get_by_id(violation_id).status
        self.violation_repository.update_lifecycle(violation_id, status="CANCELLED", cancel_reason=cancel_reason)
        self.audit_service.log(actor_username, "cancel_violation", f"violation_id={violation_id}: {cancel_reason}",
                                before_value=before, after_value="CANCELLED")

    @require_permission("CAN_MARK_VIOLATION_PAID")
    def mark_paid(self, actor_username: str, violation_id: int) -> None:
        before = self.violation_repository.get_by_id(violation_id).status
        self.violation_repository.update_lifecycle(violation_id, status="PAID")
        self.audit_service.log(actor_username, "mark_paid", f"violation_id={violation_id}",
                                before_value=before, after_value="PAID")
