"""app/services/vehicle_service.py — v5: Vehicle/VehicleOwner (protected by RBAC)."""
from typing import Optional

from ..schemas.dto import VehicleRegistrationDTO
from ..security.rbac import require_permission
from .audit_service import AuditService
from .authorization_service import AuthorizationService


class VehicleService:
    def __init__(self, vehicle_repository, authorization_service: AuthorizationService,
                 audit_service: AuditService):
        self.vehicle_repository = vehicle_repository
        self.authorization_service = authorization_service
        self.audit_service = audit_service

    @require_permission("CAN_MANAGE_VEHICLES")
    def register(self, actor_username: str, dto: VehicleRegistrationDTO) -> int:
        vehicle_id = self.vehicle_repository.create(
            vin=dto.vin, current_plate=dto.current_plate, make=dto.make, model=dto.model,
            manufacture_year=dto.manufacture_year, color=dto.color, category=dto.category,
        )
        self.audit_service.log(actor_username, "register_vehicle", f"vin={dto.vin} plate={dto.current_plate}")
        return vehicle_id

    @require_permission("CAN_MANAGE_VEHICLES")
    def register_owner(self, actor_username: str, vehicle_id: int, owner_name: str,
                        owner_id_number: Optional[str] = None, contact_phone: Optional[str] = None,
                        contact_email: Optional[str] = None) -> int:
        owner_id = self.vehicle_repository.register_owner(
            vehicle_id, owner_name, owner_id_number, contact_phone, contact_email
        )
        self.audit_service.log(actor_username, "register_owner", f"vehicle_id={vehicle_id} owner={owner_name}")
        return owner_id

    # Phase 1 audit finding: these 4 methods return owner name/contact
    # phone/email (PII), BUT previously had NO RBAC check at all — unlike
    # `register`/`register_owner`, any caller (without an actor parameter)
    # could access PII. Now they require the SAME permission as
    # register/register_owner (`CAN_MANAGE_VEHICLES`) + access is audited.
    @require_permission("CAN_MANAGE_VEHICLES")
    def get_by_vin(self, actor_username: str, vin: str):
        self.audit_service.log(actor_username, "view_vehicle", f"vin={vin}")
        return self.vehicle_repository.get_by_vin(vin)

    @require_permission("CAN_MANAGE_VEHICLES")
    def get_by_plate(self, actor_username: str, plate: str):
        self.audit_service.log(actor_username, "view_vehicle", f"plate={plate}")
        return self.vehicle_repository.get_by_plate(plate)

    @require_permission("CAN_MANAGE_VEHICLES")
    def get_current_owner(self, actor_username: str, vehicle_id: int):
        self.audit_service.log(actor_username, "view_vehicle_owner_pii", f"vehicle_id={vehicle_id}")
        return self.vehicle_repository.get_current_owner(vehicle_id)

    @require_permission("CAN_MANAGE_VEHICLES")
    def get_ownership_history(self, actor_username: str, vehicle_id: int):
        self.audit_service.log(actor_username, "view_vehicle_owner_pii", f"vehicle_id={vehicle_id}")
        return self.vehicle_repository.get_ownership_history(vehicle_id)
