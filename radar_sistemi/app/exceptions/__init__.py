"""
app/exceptions — v5 (Phase 2 §14): centralized exception hierarchy.

    AppException
    ├── DatabaseException
    │   ├── ConnectionPoolExhaustedException
    │   ├── TransactionException
    │   └── RepositoryException
    │       ├── EntityNotFoundException
    │       └── DuplicateEntityException
    ├── AuthenticationException
    │   ├── InvalidCredentialsException
    │   ├── AccountLockedException
    │   ├── AccountInactiveException
    │   ├── PasswordExpiredException
    │   ├── InvalidSessionException
    │   ├── MFARequiredException
    │   └── InvalidMFACodeException
    ├── PasswordPolicyException
    │   └── PasswordReuseException
    ├── AuthorizationException
    │   └── PermissionDeniedException
    ├── ValidationException
    ├── OCRException
    │   └── LowConfidenceOCRException
    ├── RadarException
    │   ├── UnknownRadarException
    │   └── RadarOfflineException
    ├── CameraException
    │   ├── UnknownCameraException
    │   └── CameraOfflineException
    ├── FineException
    │   └── NoApplicableLawException
    ├── RouteException
    │   └── NoRouteFoundException
    ├── EvidenceException
    │   └── IntegrityCheckFailedException
    ├── NotificationException
    ├── EventException
    └── WorkerException
"""
from .auth import (
    AccountInactiveException,
    AccountLockedException,
    AuthenticationException,
    AuthorizationException,
    InvalidCredentialsException,
    InvalidMFACodeException,
    InvalidSessionException,
    MFARequiredException,
    PasswordExpiredException,
    PasswordPolicyException,
    PasswordReuseException,
    PermissionDeniedException,
    RateLimitExceededException,
)
from .base import AppException
from .database import (
    ConnectionPoolExhaustedException,
    DatabaseException,
    DuplicateEntityException,
    EntityNotFoundException,
    RepositoryException,
    TransactionException,
)
from .domain import (
    CameraException,
    CameraOfflineException,
    EvidenceException,
    EventException,
    FineException,
    IntegrityCheckFailedException,
    LowConfidenceOCRException,
    NoApplicableLawException,
    NoRouteFoundException,
    NotificationException,
    OCRException,
    RadarException,
    RadarOfflineException,
    RouteException,
    UnknownCameraException,
    UnknownRadarException,
    ValidationException,
    WorkerException,
)

__all__ = [
    "AppException",
    "DatabaseException", "ConnectionPoolExhaustedException", "TransactionException",
    "RepositoryException", "EntityNotFoundException", "DuplicateEntityException",
    "AuthenticationException", "InvalidCredentialsException", "AccountLockedException",
    "AccountInactiveException", "PasswordExpiredException", "InvalidSessionException",
    "MFARequiredException", "InvalidMFACodeException", "RateLimitExceededException",
    "PasswordPolicyException", "PasswordReuseException",
    "AuthorizationException", "PermissionDeniedException",
    "ValidationException",
    "OCRException", "LowConfidenceOCRException",
    "RadarException", "UnknownRadarException", "RadarOfflineException",
    "CameraException", "UnknownCameraException", "CameraOfflineException",
    "FineException", "NoApplicableLawException",
    "RouteException", "NoRouteFoundException",
    "EvidenceException", "IntegrityCheckFailedException",
    "NotificationException", "EventException", "WorkerException",
]
