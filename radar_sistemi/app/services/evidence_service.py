"""
app/services/evidence_service.py — v5 (Phase 2 §11): Evidence Service, a NEW module.

**Hash**: the SHA256 fingerprint of each evidence row (Violation/
VehiclePass) (a REUSABLE form of the inline hash calculation that was
in v4's `fine_engine.py`, moved here).

**Signature (Phase 1 audit, see docs/evidence-integrity-roadmap.md §4)**:
`sign()`/`verify_signature()` is NOW an ACTUAL asymmetric (RSA-PSS+SHA256)
digital signature — via `security/kms_adapter.py: SigningAdapter`. Unlike
HMAC, this means VERIFICATION CAPABILITY DOES NOT EQUAL FORGERY CAPABILITY
(verification is possible only with the PUBLIC key). NOTE: the private
key is STILL held within the application PROCESS (this is NOT real HSM/
KMS custody) — see the module comment in `kms_adapter.py`, and
`docs/evidence-integrity-roadmap.md` for the EXACT boundary.

**Evidence Chain**: `append_to_chain()` chains each piece of evidence by
referencing the PREVIOUS evidence's hash ("blockchain"-style, append-only)
— `verify_chain()` can check whether the entire chain has been tampered
with (if any row is modified, ALL subsequent `previous_hash` references
become inconsistent).
"""
import hmac
from typing import List, Optional, Tuple

from ..exceptions import IntegrityCheckFailedException
from ..security.kms_adapter import SigningAdapter
from ..security.rbac import require_permission
from ..utils.datetime_utils import now_azt
from ..utils.hash_utils import sha256_hex


class EvidenceService:
    def __init__(self, evidence_repository, signing_adapter: SigningAdapter,
                 authorization_service: Optional[object] = None):
        self.evidence_repository = evidence_repository
        self.signing_adapter = signing_adapter
        self.authorization_service = authorization_service

    def compute_hash(self, *parts: object) -> str:
        return sha256_hex(*parts)

    def sign(self, content_hash: str) -> str:
        return self.signing_adapter.sign(content_hash)

    def verify_signature(self, content_hash: str, signature: str) -> bool:
        return self.signing_adapter.verify(content_hash, signature)

    def check_integrity(self, entity_name: str, identifier: object, recomputed_hash: str,
                         stored_hash: str) -> None:
        if not hmac.compare_digest(recomputed_hash, stored_hash):
            raise IntegrityCheckFailedException(entity_name, identifier)

    def record_evidence(self, entity_type: str, entity_id: int, content_hash: str,
                         sign_it: bool = True, actor: str = "system") -> int:
        """Adds NEW evidence to the chain: references the hash of the
        PREVIOUS chain row (`previous_hash`). Also writes a 'CREATED'
        event to the Chain-of-Custody (§13)."""
        previous_hash = self.evidence_repository.get_last_chain_hash(entity_type)
        signature = self.sign(content_hash) if sign_it else None
        chain_id = self.evidence_repository.append_chain(entity_type, entity_id, content_hash,
                                                           previous_hash, signature)
        self.evidence_repository.add_custody_event(entity_type, entity_id, actor, "CREATED")
        return chain_id

    def verify_chain(self, entity_type: str) -> Tuple[bool, Optional[int]]:
        """Walks the entire chain, checking that each row's `previous_hash`
        matches the PRECEDING row's `content_hash`. Returns:
        (is_intact, id of the FIRST broken row, or None)."""
        chain = self.evidence_repository.list_chain(entity_type)
        expected_previous = None
        for row in chain:
            if row["previous_hash"] != expected_previous:
                return False, row["id"]
            expected_previous = row["content_hash"]
        return True, None

    def save_photo_metadata(self, conn, vehicle_pass_id: int, sha256: Optional[str],
                             file_size_bytes: Optional[int], resolution: Optional[str],
                             exif_json: Optional[str], camera_model: Optional[str]) -> None:
        self.evidence_repository.insert_photo_metadata(
            conn, vehicle_pass_id, sha256, file_size_bytes, resolution, exif_json, camera_model,
            now_azt().isoformat(),
        )

    def save_ocr_result(self, conn, vehicle_pass_id: int, recognized_plate: Optional[str],
                         confidence: Optional[float], alternative_readings: Optional[List[str]]) -> None:
        self.evidence_repository.insert_ocr_result(
            conn, vehicle_pass_id, recognized_plate, confidence, alternative_readings,
            now_azt().isoformat(),
        )

    # --- Chain of Custody, RBAC-protected entry points (§13, §2) ---
    @require_permission("CAN_VIEW_EVIDENCE")
    def verify_chain_as(self, actor_username: str, entity_type: str) -> Tuple[bool, Optional[int]]:
        result = self.verify_chain(entity_type)
        self.evidence_repository.add_custody_event(entity_type, 0, actor_username, "VIEWED",
                                                     notes=f"verify_chain(intact={result[0]})")
        return result

    @require_permission("CAN_VIEW_EVIDENCE")
    def get_custody_log_as(self, actor_username: str, entity_type: str, entity_id: int):
        self.evidence_repository.add_custody_event(entity_type, entity_id, actor_username, "VIEWED")
        return self.evidence_repository.get_custody_log(entity_type, entity_id)

    @require_permission("CAN_EXPORT_REPORT")
    def export_evidence_summary_as(self, actor_username: str, entity_type: str, entity_id: int):
        self.evidence_repository.add_custody_event(entity_type, entity_id, actor_username, "EXPORTED")
        return self.evidence_repository.get_custody_log(entity_type, entity_id)
