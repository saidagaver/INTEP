"""app/services/camera_service.py — v5.2: Camera management (VOLUME I §1.4),
the SAME pattern as RadarService, protected by `CAN_MANAGE_CAMERA`."""
from typing import Optional

from ..exceptions import CameraOfflineException, UnknownCameraException
from ..models.national_entities import CameraEntity
from ..security.rbac import require_permission
from .audit_service import AuditService
from .authorization_service import AuthorizationService


class CameraService:
    def __init__(self, camera_repository, authorization_service: AuthorizationService,
                 audit_service: AuditService):
        self.camera_repository = camera_repository
        self.authorization_service = authorization_service
        self.audit_service = audit_service

    @require_permission("CAN_MANAGE_CAMERA")
    def register(self, actor_username: str, camera_code: str, road_id: Optional[int] = None,
                 radar_code: Optional[str] = None, purpose: str = "ANPR",
                 manufacturer: Optional[str] = None, model: Optional[str] = None,
                 lat: Optional[float] = None, lon: Optional[float] = None) -> None:
        self.camera_repository.upsert(CameraEntity(
            camera_code=camera_code, road_id=road_id, radar_code=radar_code, purpose=purpose,
            manufacturer=manufacturer, model=model, lat=lat, lon=lon,
        ))
        self.audit_service.log(actor_username, "register_camera", f"{camera_code} purpose={purpose}")

    @require_permission("CAN_MANAGE_CAMERA")
    def set_status(self, actor_username: str, camera_code: str, status: str) -> None:
        self.get_or_raise(camera_code)
        self.camera_repository.update_status(camera_code, status)
        self.audit_service.log(actor_username, "set_camera_status", f"{camera_code}: {status}")

    def get_or_raise(self, camera_code: str) -> CameraEntity:
        camera = self.camera_repository.get_by_code(camera_code)
        if camera is None:
            raise UnknownCameraException(camera_code)
        return camera

    def assert_operational(self, camera_code: str) -> CameraEntity:
        camera = self.get_or_raise(camera_code)
        if not camera.is_operational:
            raise CameraOfflineException(camera_code, camera.status)
        return camera

    def log_heartbeat(self, camera_code: str, **health_fields) -> None:
        self.camera_repository.log_heartbeat(camera_code, **health_fields)

    def list_unhealthy(self):
        return self.camera_repository.list_unhealthy()
