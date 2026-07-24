"""
app/services/law_service.py — v5 (Phase 2 §8): Version Engine.

"Rollback" (§8): `rollback_to_version()` — if a version was written
INCORRECTLY, this is the operation that closes it and RE-OPENS the
PREVIOUS version (it CREATES a new row, it does NOT DELETE the old one —
the legal history is NEVER lost, it is ONLY an "additive" action).

"Gazette Verification" (§8): `verify_gazette_reference()` — this does NOT
perform actual verification against an EXTERNAL source (e-qanun.az)
(internet integration is out of scope for this phase) — it is ONLY a
LOCAL function that checks the format (`YYYY/NNN`) is correct; FULL
verification requires external API integration (see the README section
"Path to production").
"""
import re
from typing import List, Optional

from ..core.events import EventBus
from ..events.event_names import LAW_CHANGED
from ..exceptions import NoApplicableLawException, ValidationException
from ..models.entities import LawArticleEntity
from ..schemas.dto import LawAmendmentDTO
from ..security.rbac import require_permission
from ..utils.hash_utils import sha256_hex
from .audit_service import AuditService
from .authorization_service import AuthorizationService

_GAZETTE_RE = re.compile(r'^\d{4}/\d+$')


def verify_gazette_reference(gazette_number: str) -> bool:
    return bool(_GAZETTE_RE.match(gazette_number or ""))


class LawService:
    def __init__(self, law_repository, authorization_service: AuthorizationService,
                 audit_service: AuditService, event_bus: Optional[EventBus] = None):
        self.law_repository = law_repository
        self.authorization_service = authorization_service
        self.audit_service = audit_service
        self.event_bus = event_bus

    def seed_if_absent(self, code: str, article_no: str, description: str, fine_amount: float,
                        penalty_points: int, effective_from: str) -> None:
        if self.law_repository.get_seed_existing(code):
            return
        checksum = self._checksum(code, article_no, description, fine_amount, penalty_points, effective_from)
        self.law_repository.insert_seed(code, article_no, description, fine_amount, penalty_points,
                                          effective_from, checksum)

    @require_permission("CAN_EDIT_LAW")
    def amend(self, actor_username: str, dto: LawAmendmentDTO) -> int:
        if dto.gazette_number and not verify_gazette_reference(dto.gazette_number):
            raise ValidationException("gazette_number", "format 'YYYY/NNN' olmalıdır", dto.gazette_number)

        checksum = self._checksum(dto.code, dto.article_no, dto.description, dto.fine_amount,
                                   dto.penalty_points, dto.effective_from)
        entity = LawArticleEntity(
            id=None, code=dto.code, article_no=dto.article_no, description=dto.description,
            fine_amount=dto.fine_amount, penalty_points=dto.penalty_points,
            effective_from=dto.effective_from, approved_by=dto.approved_by,
            approved_date=dto.approved_date, gazette_number=dto.gazette_number,
            source_document=dto.source_document, sha256_checksum=checksum,
            change_reason=dto.change_reason,
        )
        new_id = self.law_repository.amend_transactional(entity)
        self.audit_service.log(actor_username, "amend_law_article",
                                f"{dto.code}: {dto.article_no} fine={dto.fine_amount} "
                                f"effective_from={dto.effective_from} gazette={dto.gazette_number}")
        if self.event_bus:
            self.event_bus.publish(LAW_CHANGED, {"code": dto.code, "new_id": new_id})
        return new_id

    @require_permission("CAN_EDIT_LAW")
    def rollback_to_version(self, actor_username: str, code: str, version_id: int,
                             change_reason: str) -> int:
        """A rollback that RE-ACTIVATES `version_id` (effective_to cannot
        be set to NULL — INSTEAD a NEW row with the same content is
        created)."""
        chain = self.law_repository.get_version_chain(code)
        target = next((v for v in chain if v.id == version_id), None)
        if target is None:
            raise NoApplicableLawException(code, f"version_id={version_id}")

        from ..utils.datetime_utils import now_azt
        dto = LawAmendmentDTO(
            code=code, article_no=target.article_no, description=target.description,
            fine_amount=target.fine_amount, penalty_points=target.penalty_points or 0,
            effective_from=now_azt().isoformat(), approved_by=target.approved_by,
            gazette_number=target.gazette_number, source_document=target.source_document,
            change_reason=f"ROLLBACK -> version_id={version_id}: {change_reason}",
        )
        return self.amend(actor_username, dto)

    def get_effective(self, code: str, at_ts=None):
        article = self.law_repository.get_effective(code, at_ts)
        if article is None:
            from ..utils.datetime_utils import now_azt
            raise NoApplicableLawException(code, (at_ts or now_azt()).isoformat())
        return article

    def get_version_chain(self, code: str) -> List[LawArticleEntity]:
        return self.law_repository.get_version_chain(code)

    @staticmethod
    def _checksum(code, article_no, description, fine_amount, penalty_points, effective_from) -> str:
        return sha256_hex(code, article_no, description, fine_amount, penalty_points, effective_from)
