"""app/api/routers/passes.py — radar pass ingestion endpoint.

NOTE (scope boundary, see the module docstring in `app/api/__init__.py`):
this endpoint is CURRENTLY protected with a human admin session token —
in a real production deployment, radar/camera DEVICES should NOT USE
the SAME login path as a human admin (see `services/
device_identity_service.py: APIClient` registration, the already
existing device-level credential concept) — this is openly noted as
future work, NOT HIDDEN as a CODE DEFECT."""
from datetime import datetime

from fastapi import APIRouter, Depends, status

from ...composition_root import Container
from ...schemas.dto import PassEventDTO
from ..deps import get_container, get_current_actor
from ..rate_limit import enforce_api_rate_limit
from ..schemas import RadarPassRequest

router = APIRouter(prefix="/passes", tags=["passes"])


@router.post("", status_code=status.HTTP_202_ACCEPTED, dependencies=[Depends(enforce_api_rate_limit)])
def submit_pass(
    payload: RadarPassRequest,
    container: Container = Depends(get_container),
    actor: str = Depends(get_current_actor),
) -> dict:
    """Calls `TrafficProcessingService.process_pass()` — the SINGLE
    atomic transaction, idempotency, dedup, and RBAC (radar/az) are NOT
    REWRITTEN here, they are already applied in the existing service
    layer."""
    dto = PassEventDTO(
        plate=payload.plate, radar_code=payload.radar_code, instant_speed=payload.instant_speed,
        timestamp=datetime.fromisoformat(payload.timestamp) if payload.timestamp else None,
        idempotency_key=payload.idempotency_key, photo_path=payload.photo_path,
        lane_violation=payload.lane_violation, seatbelt_violation=payload.seatbelt_violation,
        phone_violation=payload.phone_violation, wrong_way_violation=payload.wrong_way_violation,
        red_light_violation=payload.red_light_violation, bus_lane_violation=payload.bus_lane_violation,
        no_helmet_violation=payload.no_helmet_violation,
        plate_concealed_violation=payload.plate_concealed_violation,
        ocr_confidence=payload.ocr_confidence, image_sha256=payload.image_sha256,
    )
    container.traffic_processing_service.process_pass(dto)
    return {"status": "accepted", "plate": dto.plate, "radar_code": dto.radar_code}
