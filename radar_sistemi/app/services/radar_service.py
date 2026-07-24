"""app/services/radar_service.py — Radar/RadarHealth
management. `register()` requires `CAN_CREATE_RADAR`, and
`decommission()` requires `CAN_DELETE_RADAR` (previously both were under
the SINGLE `CAN_MANAGE_RADAR` permission — aligned with the document's
separate `CAN_CREATE_RADAR`/`CAN_DELETE_RADAR` sample permissions)."""
from typing import Optional

from ..core.events import EventBus
from ..events.event_names import RADAR_OFFLINE
from ..exceptions import RadarOfflineException, UnknownRadarException
from ..models.entities import RadarEntity
from ..schemas.dto import RadarRegistrationDTO
from ..security.rbac import require_permission
from .audit_service import AuditService
from .authorization_service import AuthorizationService


class RadarService:
    def __init__(self, radar_repository, authorization_service: AuthorizationService,
                 audit_service: AuditService, event_bus: Optional[EventBus] = None):
        self.radar_repository = radar_repository
        self.authorization_service = authorization_service
        self.audit_service = audit_service
        self.event_bus = event_bus

    @require_permission("CAN_CREATE_RADAR")
    def register(self, actor_username: str, dto: RadarRegistrationDTO) -> None:
        self.radar_repository.upsert(RadarEntity(
            radar_code=dto.radar_code, road_id=dto.road_id, sequence_no=dto.sequence_no,
            speed_limit=dto.speed_limit, lat=dto.lat, lon=dto.lon, status=dto.status,
            camera_model=dto.camera_model, firmware=dto.firmware, serial_number=dto.serial_number,
            gps_accuracy=dto.gps_accuracy, direction=dto.direction, calibration_date=dto.calibration_date,
            last_service=dto.last_service, active=int(dto.active), installed_at=dto.installed_at,
        ))
        self.audit_service.log(actor_username, "register_radar", f"{dto.radar_code} limit={dto.speed_limit}")

    @require_permission("CAN_DELETE_RADAR")
    def decommission(self, actor_username: str, radar_code: str, reason: str) -> None:
        """NOT an SQL `DELETE` — FK RESTRICT prohibits this as long as the
        radar has evidence/history (see schema.sql). "Deletion" here means
        DECOMMISSIONING via `status='OFFLINE'` + `active=0`."""
        self.get_or_raise(radar_code)
        self.radar_repository.update_status(radar_code, "OFFLINE")
        self.audit_service.log(actor_username, "decommission_radar", f"{radar_code}: {reason}")
        if self.event_bus:
            self.event_bus.publish(RADAR_OFFLINE, {"radar_code": radar_code})

    @require_permission("CAN_EDIT_SPEED_LIMIT")
    def set_speed_limit(self, actor_username: str, radar_code: str, new_limit: float) -> None:
        radar = self.get_or_raise(radar_code)
        before = radar.speed_limit
        radar.speed_limit = new_limit
        self.radar_repository.upsert(radar)
        self.audit_service.log(actor_username, "set_speed_limit", f"{radar_code}: {before} -> {new_limit}",
                                before_value=str(before), after_value=str(new_limit))

    @require_permission("CAN_MANAGE_RADAR")
    def set_status(self, actor_username: str, radar_code: str, status: str) -> None:
        self.get_or_raise(radar_code)
        self.radar_repository.update_status(radar_code, status)
        self.audit_service.log(actor_username, "set_radar_status", f"{radar_code}: {status}")
        if status == "OFFLINE" and self.event_bus:
            self.event_bus.publish(RADAR_OFFLINE, {"radar_code": radar_code})

    def get_or_raise(self, radar_code: str) -> RadarEntity:
        radar = self.radar_repository.get_by_code(radar_code)
        if radar is None:
            raise UnknownRadarException(radar_code)
        return radar

    def assert_operational(self, radar_code: str) -> RadarEntity:
        radar = self.get_or_raise(radar_code)
        if not radar.is_operational:
            raise RadarOfflineException(radar_code, radar.status)
        return radar

    def log_heartbeat(self, radar_code: str, **health_fields) -> None:
        self.radar_repository.log_heartbeat(radar_code, **health_fields)

    def list_unhealthy(self):
        return self.radar_repository.list_unhealthy()
