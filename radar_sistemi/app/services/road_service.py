"""app/services/road_service.py — Road/RoadSegment/
RoadClosure management, protected by the `CAN_EDIT_ROAD` permission
(previously this was done via direct, RBAC-less access to
`road_repository`)."""
from typing import List, Optional, Tuple

from ..security.rbac import require_permission
from .audit_service import AuditService
from .authorization_service import AuthorizationService


class RoadService:
    def __init__(self, road_repository, authorization_service: AuthorizationService,
                 audit_service: AuditService):
        self.road_repository = road_repository
        self.authorization_service = authorization_service
        self.audit_service = audit_service

    @require_permission("CAN_EDIT_ROAD")
    def add_road(self, actor_username: str, name: str, road_code: Optional[str] = None) -> int:
        road_id = self.road_repository.add_road(name, road_code)
        self.audit_service.log(actor_username, "add_road", f"{name} (id={road_id})")
        return road_id

    @require_permission("CAN_EDIT_ROAD")
    def add_segment(self, actor_username: str, radar_from: str, radar_to: str,
                     parts: List[Tuple[float, float]]) -> None:
        self.road_repository.add_segment(radar_from, radar_to, parts)
        self.audit_service.log(actor_username, "add_segment", f"{radar_from}<->{radar_to}: {parts}")

    @require_permission("CAN_EDIT_ROAD")
    def add_closure(self, actor_username: str, road_id: int, reason: str,
                     radar_from: Optional[str] = None, radar_to: Optional[str] = None) -> int:
        closure_id = self.road_repository.add_closure(road_id, reason, actor_username, radar_from, radar_to)
        self.audit_service.log(actor_username, "add_road_closure",
                                f"road_id={road_id} {radar_from}->{radar_to}: {reason}")
        return closure_id

    @require_permission("CAN_EDIT_ROAD")
    def reopen_closure(self, actor_username: str, closure_id: int) -> None:
        self.road_repository.reopen_closure(closure_id)
        self.audit_service.log(actor_username, "reopen_road_closure", f"closure_id={closure_id}")
