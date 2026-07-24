"""
app/services/data_governance_service.py — automatic Data Dictionary
generation, Data Catalog, Data Quality checks, KMS key-rotation logging.

The **Data Dictionary Generator** is real, automated functionality — it
directly reads the DB schema (`sqlite_master`/`PRAGMA table_info`) and
produces a Markdown document that, unlike a manually maintained
document, always reflects the current schema.
"""
from typing import Dict, List, Optional

from ..security.kms_adapter import RotatingSigningKeyRegistry
from ..security.rbac import require_permission
from .audit_service import AuditService
from .authorization_service import AuthorizationService


class DataGovernanceService:
    def __init__(self, data_governance_repository, db, authorization_service: AuthorizationService,
                 audit_service: AuditService,
                 signing_key_registries: Optional[Dict[str, RotatingSigningKeyRegistry]] = None):
        self.data_governance_repository = data_governance_repository
        self.db = db
        self.authorization_service = authorization_service
        self.audit_service = audit_service
        # A "purpose" (e.g. "evidence_signing") -> `RotatingSigningKeyRegistry`
        # map, used by `rotate_signing_key()` to perform real key rotation —
        # see `security/kms_adapter.py`.
        self.signing_key_registries = signing_key_registries or {}

    # --- Data Dictionary (automatic, from the schema) ---
    def generate_data_dictionary_markdown(self) -> str:
        with self.db.get_connection() as conn:
            tables = conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' "
                "ORDER BY name"
            ).fetchall()
            lines = ["# Intelligent National Traffic Enforcement Platform — Data Dictionary (auto-generated)\n"]
            for (table_name,) in tables:
                lines.append(f"## {table_name}\n")
                lines.append("| Column | Type | NOT NULL | Default | PK |")
                lines.append("|---|---|---|---|---|")
                columns = conn.execute(f"PRAGMA table_info('{table_name}')").fetchall()
                for col in columns:
                    # col: (cid, name, type, notnull, dflt_value, pk)
                    lines.append(f"| {col[1]} | {col[2]} | {'✅' if col[3] else ''} | "
                                  f"{col[4] if col[4] is not None else ''} | {'✅' if col[5] else ''} |")
                fks = conn.execute(f"PRAGMA foreign_key_list('{table_name}')").fetchall()
                if fks:
                    lines.append("\n**Foreign Keys:**")
                    for fk in fks:
                        lines.append(f"- `{fk[3]}` → `{fk[2]}.{fk[4]}`")
                lines.append("")
        return "\n".join(lines)

    # --- Data Catalog ---
    @require_permission("CAN_MANAGE_DATA_GOVERNANCE")
    def register_catalog_entry(self, actor_username: str, table_name: str, business_name: str,
                                description: str, data_owner: str, classification: str,
                                column_name: Optional[str] = None) -> None:
        self.data_governance_repository.upsert_catalog_entry(
            table_name, column_name, business_name, description, data_owner, classification,
        )
        self.audit_service.log(actor_username, "data_catalog_updated", f"{table_name}.{column_name}")

    def list_catalog(self):
        return self.data_governance_repository.list_catalog()

    # --- Data Quality ---
    def run_quality_checks(self) -> List[dict]:
        """Runs several CONCRETE, schema-bound quality checks and writes
        any detected issues to `DataQualityIssue`. Returns: the list of
        detected issues."""
        issues_found = []
        with self.db.get_connection() as conn:
            # 1) fine_amount > 0 while law_code is empty (logical contradiction)
            for row in conn.execute(
                "SELECT id FROM Violation WHERE fine_amount > 0 AND (law_code IS NULL OR law_code = '')"
            ).fetchall():
                self.data_governance_repository.report_issue(
                    "Violation", "LOGICAL_CONTRADICTION",
                    "fine_amount > 0 AMMA law_code boşdur", str(row["id"]),
                )
                issues_found.append({"table": "Violation", "record_id": row["id"], "type": "LOGICAL_CONTRADICTION"})

            # 2) Invalid GPS on a radar (lat/lon out of range)
            for row in conn.execute(
                "SELECT radar_code, lat, lon FROM Radar WHERE lat IS NOT NULL "
                "AND (lat < -90 OR lat > 90 OR lon < -180 OR lon > 180)"
            ).fetchall():
                self.data_governance_repository.report_issue(
                    "Radar", "INVALID_COORDINATE", f"lat={row['lat']} lon={row['lon']}", row["radar_code"],
                )
                issues_found.append({"table": "Radar", "record_id": row["radar_code"], "type": "INVALID_COORDINATE"})

            # 3) Low-confidence OCR results (human review recommended)
            for row in conn.execute(
                "SELECT id, confidence FROM OCRResult WHERE confidence IS NOT NULL AND confidence < 50"
            ).fetchall():
                self.data_governance_repository.report_issue(
                    "OCRResult", "LOW_OCR_CONFIDENCE", f"confidence={row['confidence']}", str(row["id"]),
                )
                issues_found.append({"table": "OCRResult", "record_id": row["id"], "type": "LOW_OCR_CONFIDENCE"})

            # 4) occurred_at dated in the future (logically not possible)
            from ..utils.datetime_utils import now_azt
            now_iso = now_azt().isoformat()
            for row in conn.execute(
                "SELECT id FROM Violation WHERE occurred_at > ?", (now_iso,)
            ).fetchall():
                self.data_governance_repository.report_issue(
                    "Violation", "INVALID_DATE", "occurred_at gələcəkdədir", str(row["id"]),
                )
                issues_found.append({"table": "Violation", "record_id": row["id"], "type": "INVALID_DATE"})

        return issues_found

    def list_open_issues(self, table_name: Optional[str] = None):
        return self.data_governance_repository.list_open_issues(table_name)

    @require_permission("CAN_MANAGE_DATA_GOVERNANCE")
    def resolve_issue(self, actor_username: str, issue_id: int) -> None:
        self.data_governance_repository.resolve_issue(issue_id)
        self.audit_service.log(actor_username, "data_quality_issue_resolved", f"issue_id={issue_id}")

    # --- KMS: key-rotation logging ---
    @require_permission("CAN_MANAGE_DATA_GOVERNANCE")
    def record_key_rotation(self, actor_username: str, key_purpose: str,
                            old_fingerprint: Optional[str], new_fingerprint: str) -> int:
        rotation_id = self.data_governance_repository.log_key_rotation(
            key_purpose, actor_username, old_fingerprint, new_fingerprint,
        )
        self.audit_service.log(actor_username, "kms_key_rotated", f"purpose={key_purpose}")
        return rotation_id

    @require_permission("CAN_MANAGE_DATA_GOVERNANCE")
    def rotate_signing_key(self, actor_username: str, key_purpose: str) -> str:
        """Production-hardening pass (Phase 8): PREVIOUSLY `record_key_rotation`
        ONLY recorded the METADATA of "a rotation happened" — there was NO
        ACTUAL key change (see `docs/evidence-integrity-roadmap.md` §4:
        "KeyRotationLog currently models the fact that 'this rotation
        happened'; NOT 'which key signed which piece of evidence'"). This
        method performs BOTH the real rotation (`RotatingSigningKeyRegistry.
        rotate()`) AND its audit TOGETHER — old evidence can STILL be
        verified with the old key (see `security/kms_adapter.py`)."""
        registry = self.signing_key_registries.get(key_purpose)
        if registry is None:
            raise ValueError(f"Naməlum key_purpose: {key_purpose!r} (qeydiyyatdan keçməyib)")
        old_fingerprint = registry.fingerprint()
        new_key_id = registry.rotate()
        new_fingerprint = registry.fingerprint()
        rotation_id = self.record_key_rotation(actor_username, key_purpose, old_fingerprint, new_fingerprint)
        self.audit_service.log(
            actor_username, "signing_key_rotated_real",
            f"purpose={key_purpose} new_key_id={new_key_id} rotation_log_id={rotation_id}",
        )
        return new_key_id

    def get_rotation_history(self, key_purpose: str):
        return self.data_governance_repository.list_rotation_history(key_purpose)
