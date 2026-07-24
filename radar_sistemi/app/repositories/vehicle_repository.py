"""
app/repositories/vehicle_repository.py — Vehicle / VehicleOwner.

`VehicleOwner`'s SENSITIVE fields
(`owner_id_number` — the FIN code (personal identification number), `contact_phone`,
`contact_email`) are stored in the DATABASE in ENCRYPTED (Fernet)
form — this repository TRANSPARENTLY encrypts/decrypts them on
read/write (the caller — the service layer — NEVER works directly
with plaintext against the DB). See `security/encryption.py`.
"""
from typing import List, Optional

from ..models.entities import VehicleEntity, VehicleOwnerEntity
from ..security.encryption import decrypt_field, encrypt_field
from ..utils.datetime_utils import now_azt
from .base import BaseRepository


class VehicleRepository(BaseRepository):
    def create(self, vin: str, current_plate: Optional[str] = None, make: Optional[str] = None,
               model: Optional[str] = None, manufacture_year: Optional[int] = None,
               color: Optional[str] = None, category: Optional[str] = None) -> int:
        cur = self.db.execute(
            """INSERT INTO Vehicle (vin, current_plate, make, model, manufacture_year,
                                     color, category, registered_at, active)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)""",
            (vin, current_plate, make, model, manufacture_year, color, category,
             now_azt().isoformat()),
        )
        return cur.lastrowid

    def get_by_vin(self, vin: str) -> Optional[VehicleEntity]:
        row = self.db.execute("SELECT * FROM Vehicle WHERE vin = ?", (vin,)).fetchone()
        return VehicleEntity.from_row(row)

    def get_by_plate(self, plate: str) -> Optional[VehicleEntity]:
        row = self.db.execute(
            "SELECT * FROM Vehicle WHERE current_plate = ? ORDER BY id DESC LIMIT 1", (plate,)
        ).fetchone()
        return VehicleEntity.from_row(row)

    def update_plate(self, vin: str, new_plate: str) -> None:
        self.db.execute("UPDATE Vehicle SET current_plate = ? WHERE vin = ?", (new_plate, vin))

    def register_owner(self, vehicle_id: int, owner_name: str, owner_id_number: Optional[str] = None,
                        contact_phone: Optional[str] = None, contact_email: Optional[str] = None) -> int:
        now_iso = now_azt().isoformat()
        enc_id_number = encrypt_field(owner_id_number)
        enc_phone = encrypt_field(contact_phone)
        enc_email = encrypt_field(contact_email)
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE VehicleOwner SET registered_to = ?, active = 0 WHERE vehicle_id = ? AND active = 1",
                (now_iso, vehicle_id),
            )
            cur = conn.execute(
                """INSERT INTO VehicleOwner
                   (vehicle_id, owner_name, owner_id_number, contact_phone, contact_email,
                    registered_from, registered_to, active)
                   VALUES (?, ?, ?, ?, ?, ?, NULL, 1)""",
                (vehicle_id, owner_name, enc_id_number, enc_phone, enc_email, now_iso),
            )
        return cur.lastrowid

    def _decrypt_owner_fields(self, owner: VehicleOwnerEntity) -> VehicleOwnerEntity:
        owner.owner_id_number = decrypt_field(owner.owner_id_number)
        owner.contact_phone = decrypt_field(owner.contact_phone)
        owner.contact_email = decrypt_field(owner.contact_email)
        return owner

    def _decrypt_owner(self, owner: Optional[VehicleOwnerEntity]) -> Optional[VehicleOwnerEntity]:
        if owner is None:
            return None
        return self._decrypt_owner_fields(owner)

    def get_current_owner(self, vehicle_id: int) -> Optional[VehicleOwnerEntity]:
        row = self.db.execute(
            "SELECT * FROM VehicleOwner WHERE vehicle_id = ? AND active = 1", (vehicle_id,)
        ).fetchone()
        return self._decrypt_owner(VehicleOwnerEntity.from_row(row))

    def get_ownership_history(self, vehicle_id: int) -> List[VehicleOwnerEntity]:
        # `rows` comes from `fetchall()` — no element is `None` (note that
        # `_decrypt_owner_fields`, unlike `_decrypt_owner`, does NOT
        # ACCEPT Optional, which precisely reflects this invariant).
        rows = self.db.execute(
            "SELECT * FROM VehicleOwner WHERE vehicle_id = ? ORDER BY registered_from ASC", (vehicle_id,)
        ).fetchall()
        return [self._decrypt_owner_fields(VehicleOwnerEntity.from_row(r)) for r in rows]
