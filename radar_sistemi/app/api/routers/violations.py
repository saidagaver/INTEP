"""app/api/routers/violations.py — violation list/detail (paginated).

NOTE: in this project there is NO dedicated `CAN_VIEW_*` permission for
simply READING violations (see `services/authorization_service.py`) —
the existing `report_service.export_violations_csv()` requires
`CAN_EXPORT_REPORT` ONLY for EXPORT, NOT for simple viewing. This
endpoint follows the SAME layering: any AUTHENTICATED actor
(`get_current_actor`) can view, no additional permission is REQUIRED.

KNOWN LIMITATION (self-documented, not hidden — see
`docs/product/19-known-limitations.md` and
`docs/product/06-identity-and-access-management.md`): these two
endpoints do NOT call the ABAC engine (`security/abac.py`), so there is
no region-scoping check here — an authenticated actor from Region A can
currently view a violation belonging to Region B. `security/abac.py`
is implemented and independently unit-tested; wiring it in here would
additionally require a `region` attribute on `ViolationEntity`/the
`Violation` table, which the reference schema does not yet carry."""
from typing import Optional

from fastapi import APIRouter, Depends

from ...composition_root import Container
from ...exceptions import EntityNotFoundException
from ..deps import PageParams, get_container, get_current_actor, pagination
from ..schemas import ViolationListResponse, ViolationResponse

router = APIRouter(prefix="/violations", tags=["violations"])


def _to_response(v) -> ViolationResponse:
    return ViolationResponse(
        id=v.id, plate=v.plate, violation_type=v.violation_type,
        radar_from=v.radar_from, radar_to=v.radar_to, measured_speed=v.measured_speed,
        limit_used=v.limit_used, law_code=v.law_code, fine_amount=v.fine_amount,
        penalty_points=v.penalty_points, is_exempt=bool(v.is_exempt),
        occurred_at=v.occurred_at, status=v.status,
    )


@router.get("", response_model=ViolationListResponse)
def list_violations(
    plate: Optional[str] = None,
    page: PageParams = Depends(pagination),
    container: Container = Depends(get_container),
    actor: str = Depends(get_current_actor),
) -> ViolationListResponse:
    if plate:
        page_items = container.violation_repository.list_page_by_plate(plate, page.limit, page.offset)
        total = container.violation_repository.count_by_plate(plate)
    else:
        page_items = container.violation_repository.list_page(page.limit, page.offset)
        total = container.violation_repository.count_all()
    return ViolationListResponse(
        items=[_to_response(v) for v in page_items],
        limit=page.limit, offset=page.offset, total=total,
    )


@router.get("/{violation_id}", response_model=ViolationResponse)
def get_violation(
    violation_id: int,
    container: Container = Depends(get_container),
    actor: str = Depends(get_current_actor),
) -> ViolationResponse:
    v = container.violation_repository.get_by_id(violation_id)
    if v is None:
        raise EntityNotFoundException("Violation", violation_id)
    return _to_response(v)
