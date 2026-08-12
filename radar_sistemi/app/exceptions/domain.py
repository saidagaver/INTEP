from typing import Any, Optional

from .base import AppException


class ValidationException(AppException):
    default_error_code = "VALIDATION_ERROR"
    default_http_status = 400

    def __init__(self, field: str, message: str, value: Optional[Any] = None):
        super().__init__(f"{field}: {message}", details={"field": field, "value": value})
        self.field = field


class OCRException(AppException):
    default_error_code = "OCR_ERROR"
    default_http_status = 422


class LowConfidenceOCRException(OCRException):
    default_error_code = "OCR_LOW_CONFIDENCE"

    def __init__(self, confidence: float, threshold: float):
        super().__init__(
            f"OCR confidence ({confidence}%) is below the threshold ({threshold}%) — human review required",
            details={"confidence": confidence, "threshold": threshold},
        )


class RadarException(AppException):
    default_error_code = "RADAR_ERROR"
    default_http_status = 422


class UnknownRadarException(RadarException):
    default_error_code = "UNKNOWN_RADAR"
    default_http_status = 404

    def __init__(self, radar_code: str):
        super().__init__(f"Unknown radar: {radar_code}", details={"radar_code": radar_code})


class RadarOfflineException(RadarException):
    default_error_code = "RADAR_OFFLINE"

    def __init__(self, radar_code: str, status: str):
        super().__init__(f"Radar '{radar_code}' is not active (status={status})",
                          details={"radar_code": radar_code, "status": status})


class CameraException(AppException):
    default_error_code = "CAMERA_ERROR"
    default_http_status = 422


class UnknownCameraException(CameraException):
    default_error_code = "UNKNOWN_CAMERA"
    default_http_status = 404

    def __init__(self, camera_code: str):
        super().__init__(f"Unknown camera: {camera_code}", details={"camera_code": camera_code})


class CameraOfflineException(CameraException):
    default_error_code = "CAMERA_OFFLINE"

    def __init__(self, camera_code: str, status: str):
        super().__init__(f"Camera '{camera_code}' is not active (status={status})",
                          details={"camera_code": camera_code, "status": status})


class FineException(AppException):
    default_error_code = "FINE_ERROR"
    default_http_status = 422


class NoApplicableLawException(FineException):
    default_error_code = "NO_APPLICABLE_LAW"

    def __init__(self, law_code: str, at_ts: str):
        super().__init__(f"No law version in force for '{law_code}' at {at_ts}",
                          details={"law_code": law_code, "at_ts": at_ts})


class RouteException(AppException):
    default_error_code = "ROUTE_ERROR"
    default_http_status = 422


class NoRouteFoundException(RouteException):
    default_error_code = "NO_ROUTE_FOUND"
    default_http_status = 404

    def __init__(self, radar_from: str, radar_to: str):
        super().__init__(f"No route found between '{radar_from}' and '{radar_to}'",
                          details={"radar_from": radar_from, "radar_to": radar_to})


class EvidenceException(AppException):
    default_error_code = "EVIDENCE_ERROR"
    default_http_status = 422


class IntegrityCheckFailedException(EvidenceException):
    default_error_code = "INTEGRITY_CHECK_FAILED"

    def __init__(self, entity: str, identifier: object):
        super().__init__(f"{entity} (id={identifier}) failed the integrity check — "
                          f"content may have been altered",
                          details={"entity": entity, "identifier": str(identifier)})


class NotificationException(AppException):
    default_error_code = "NOTIFICATION_ERROR"
    default_http_status = 502


class EventException(AppException):
    default_error_code = "EVENT_ERROR"
    default_http_status = 500


class WorkerException(AppException):
    default_error_code = "WORKER_ERROR"
    default_http_status = 500
