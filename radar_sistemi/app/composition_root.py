"""
app/composition_root.py — the DI container, wired with the full set of
security services alongside the core domain services.

This is the ONE place in the application where the "who creates whom"
decision is made — all other modules (repositories/services) RECEIVE
their dependencies as CONSTRUCTOR parameters and do NOT create them
themselves (Dependency Injection).

USAGE:
    container = build_container()
    container.traffic_processing_service.process_pass(dto)
"""
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .config.settings import Settings, get_settings
from .core.database import Database
from .core.db_protocol import DatabaseLike
from .core.events import EventBus
from .core.migrator import apply_pending_migrations
from .core.object_storage import LocalFilesystemObjectStorage, ObjectStorage
from .security.kms_adapter import RotatingSigningKeyRegistry
from .events import event_names
from .repositories import (
    AdminRepository,
    AIModelRepository,
    AuditRepository,
    CameraRepository,
    CVRepository,
    DataGovernanceRepository,
    DeviceIdentityRepository,
    EvidenceRepository,
    IAGRepository,
    LawRepository,
    NotificationRepository,
    OperationsRepository,
    RadarRepository,
    RoadRepository,
    RoleRepository,
    RouteRepository,
    SystemSettingsRepository,
    VehiclePassRepository,
    VehicleRepository,
    ViolationRepository,
    WhitelistRepository,
)
from .security.rate_limiter import RateLimiter
from .services import (
    AIDriftService,
    AIModelService,
    AuditService,
    AuthenticationService,
    AuthorizationService,
    AverageSpeedService,
    CameraService,
    ComputerVisionService,
    DataGovernanceService,
    DeviceIdentityService,
    EvidenceService,
    FineService,
    HumanReviewService,
    IAGService,
    LawService,
    NotificationService,
    OCRService,
    OperationsCommandService,
    RadarService,
    RetentionService,
    RouteService,
    TrafficProcessingService,
    VehicleService,
    WhitelistService,
)
from .services.report_service import ReportService
from .services.road_service import RoadService
from .services.security_monitoring_service import SecurityMonitoringService
from .workers import build_archive_worker, build_cleanup_worker, build_image_processing_worker, build_notification_worker


@dataclass
class Container:
    settings: Settings
    db: DatabaseLike
    event_bus: EventBus

    # repositories
    road_repository: RoadRepository
    radar_repository: RadarRepository
    vehicle_repository: VehicleRepository
    violation_repository: ViolationRepository
    law_repository: LawRepository
    audit_repository: AuditRepository
    admin_repository: AdminRepository
    route_repository: RouteRepository
    whitelist_repository: WhitelistRepository
    role_repository: RoleRepository
    vehicle_pass_repository: VehiclePassRepository
    evidence_repository: EvidenceRepository
    system_settings_repository: SystemSettingsRepository
    notification_repository: NotificationRepository
    camera_repository: CameraRepository
    cv_repository: CVRepository
    ai_model_repository: AIModelRepository
    device_identity_repository: DeviceIdentityRepository
    iag_repository: IAGRepository
    data_governance_repository: DataGovernanceRepository
    operations_repository: OperationsRepository

    # services
    audit_service: AuditService
    authorization_service: AuthorizationService
    authentication_service: AuthenticationService
    radar_service: RadarService
    road_service: RoadService
    law_service: LawService
    vehicle_service: VehicleService
    whitelist_service: WhitelistService
    ocr_service: OCRService
    evidence_service: EvidenceService
    route_service: RouteService
    average_speed_service: AverageSpeedService
    fine_service: FineService
    notification_service: NotificationService
    traffic_processing_service: TrafficProcessingService
    retention_service: RetentionService
    report_service: ReportService
    security_monitoring_service: SecurityMonitoringService
    camera_service: CameraService
    computer_vision_service: ComputerVisionService
    human_review_service: HumanReviewService
    ai_model_service: AIModelService
    ai_drift_service: AIDriftService
    device_identity_service: DeviceIdentityService
    iag_service: IAGService
    data_governance_service: DataGovernanceService
    operations_command_service: OperationsCommandService

    # shared login rate-limiter (brute-force protection)
    login_rate_limiter: RateLimiter

    # object storage backend for evidence/photo archive
    # records (default: local disk, see `core/object_storage.py`).
    object_storage: ObjectStorage

    # the real RSA signing adapter used by
    # EvidenceService (see `security/kms_adapter.py`) — directly
    # accessible for `public_key_pem()` (for third-party verification/
    # export).
    signing_adapter: RotatingSigningKeyRegistry

    # workers (created, BUT NOT auto-started — the caller invokes
    # `.start()` when needed, see scripts/run_worker.py). Since `db` is
    # supplied, these are NOW PERSISTENT (stored in SQLite) — jobs left
    # incomplete/dead-lettered after a process restart are NOT LOST.
    notification_worker: object
    image_processing_worker: object
    cleanup_worker: object
    archive_worker: object


def build_container(settings: Optional[Settings] = None, run_migrations: bool = True,
                     migrations_dir: Optional[Path] = None) -> Container:
    settings = settings or get_settings()
    base_dir = Path(__file__).resolve().parents[2]  # radar-sistemi-v3.1/

    # `db_backend` ("sqlite" is the default,
    # fully tested; "postgres" — code has been written, INTEGRATION
    # TESTING against a real Postgres has NOT been performed, see
    # docs/postgres-migration.md) is selected here. BOTH branches return
    # the SAME public interface of `Database`/`PostgresDatabase`
    # (get_connection/transaction/execute/close) — ALL subsequent code
    # (repositories) does NOT depend on the backend.
    db: DatabaseLike
    if settings.db_backend == "postgres":
        from .core.database_postgres import PostgresDatabase
        from .core.migrator_postgres import bootstrap_if_empty

        # `_build_settings()` (config/settings.py) already fails fast at
        # settings-construction time when db_backend="postgres" without a
        # DSN — this assert documents that invariant for mypy, it is not a
        # new runtime check.
        assert settings.postgres_dsn is not None
        db = PostgresDatabase(dsn=settings.postgres_dsn, pool_size=settings.db_pool_size)
        if run_migrations:
            bootstrap_if_empty(db, base_dir / "schema_postgres.sql")
    else:
        sqlite_db = Database(settings)
        if run_migrations:
            apply_pending_migrations(sqlite_db, migrations_dir or (base_dir / "migrations"))
        db = sqlite_db

    event_bus = EventBus()

    road_repository = RoadRepository(db)
    radar_repository = RadarRepository(db)
    vehicle_repository = VehicleRepository(db)
    violation_repository = ViolationRepository(db)
    law_repository = LawRepository(db)
    audit_repository = AuditRepository(db)
    admin_repository = AdminRepository(db)
    route_repository = RouteRepository(db)
    whitelist_repository = WhitelistRepository(db)
    role_repository = RoleRepository(db)
    vehicle_pass_repository = VehiclePassRepository(db)
    evidence_repository = EvidenceRepository(db)
    system_settings_repository = SystemSettingsRepository(db)
    notification_repository = NotificationRepository(db)
    camera_repository = CameraRepository(db)
    cv_repository = CVRepository(db)
    ai_model_repository = AIModelRepository(db)
    device_identity_repository = DeviceIdentityRepository(db)
    iag_repository = IAGRepository(db)
    data_governance_repository = DataGovernanceRepository(db)
    operations_repository = OperationsRepository(db)

    audit_service = AuditService(audit_repository)
    # AuthorizationService receives audit_service so
    # permission violations are automatically recorded as SECURITY audit
    # events.
    authorization_service = AuthorizationService(role_repository, audit_service)

    notification_service = NotificationService(notification_repository)

    login_rate_limiter = RateLimiter(
        max_events=settings.login_rate_limit_per_ip,
        window_seconds=settings.login_rate_limit_window_minutes * 60,
    )
    authentication_service = AuthenticationService(
        admin_repository, audit_service, event_bus, authorization_service,
        notification_service, login_rate_limiter,
    )

    radar_service = RadarService(radar_repository, authorization_service, audit_service, event_bus)
    road_service = RoadService(road_repository, authorization_service, audit_service)
    law_service = LawService(law_repository, authorization_service, audit_service, event_bus)
    vehicle_service = VehicleService(vehicle_repository, authorization_service, audit_service)
    whitelist_service = WhitelistService(whitelist_repository, authorization_service, audit_service)
    ocr_service = OCRService(ocr_version="ocr-v3.0")
    # EvidenceService receives authorization_service
    # (`verify_chain_as`/`get_custody_log_as`/`export_evidence_summary_as`
    # are protected by CAN_VIEW_EVIDENCE).
    # `signing_adapter` — a real RSA-PSS signature (see
    # `security/kms_adapter.py`), REPLACING the HMAC placeholder.
    signing_key_pem = (
        settings.evidence_signing_private_key_pem.encode("ascii")
        if settings.evidence_signing_private_key_pem else None
    )
    # `RSASigningAdapter` used to be
    # SINGLE-key — see `security/kms_adapter.py: RotatingSigningKeyRegistry`
    # (with real key-rotation support). `EvidenceService` notices no
    # difference at the interface level, since the registry provides the
    # SAME `SigningAdapter` contract (sign/verify/public_key_pem).
    signing_adapter = RotatingSigningKeyRegistry(signing_key_pem)
    evidence_service = EvidenceService(evidence_repository, signing_adapter, authorization_service)
    route_service = RouteService(road_repository, route_repository)
    average_speed_service = AverageSpeedService(vehicle_pass_repository, route_service,
                                                  settings.stale_cache_minutes)
    fine_service = FineService(violation_repository, whitelist_repository, law_service,
                                 evidence_service, authorization_service, audit_service, event_bus)
    traffic_processing_service = TrafficProcessingService(
        db, vehicle_pass_repository, radar_service, average_speed_service, fine_service,
        evidence_service, event_bus,
    )
    retention_service = RetentionService(violation_repository, vehicle_pass_repository,
                                           audit_repository, admin_repository, audit_service,
                                           authorization_service)
    report_service = ReportService(violation_repository, authorization_service, audit_service)
    security_monitoring_service = SecurityMonitoringService(
        radar_repository, admin_repository, audit_repository, settings.db_path,
        authorization_service,
    )

    camera_service = CameraService(camera_repository, authorization_service, audit_service)
    computer_vision_service = ComputerVisionService(cv_repository, camera_service, audit_service, event_bus)
    human_review_service = HumanReviewService(cv_repository, fine_service, authorization_service, audit_service)
    ai_model_service = AIModelService(ai_model_repository, authorization_service, audit_service)
    ai_drift_service = AIDriftService(cv_repository, ai_model_repository, authorization_service, audit_service)
    device_identity_service = DeviceIdentityService(device_identity_repository, authorization_service,
                                                      audit_service)
    iag_service = IAGService(iag_repository, authorization_service, audit_service)
    data_governance_service = DataGovernanceService(
        data_governance_repository, db, authorization_service, audit_service,
        signing_key_registries={"evidence_signing": signing_adapter},
    )
    operations_command_service = OperationsCommandService(operations_repository, authorization_service,
                                                            audit_service)

    object_storage = LocalFilesystemObjectStorage(settings.archive_storage_dir)

    notification_worker = build_notification_worker(notification_service, db=db)
    image_processing_worker = build_image_processing_worker(ocr_service, evidence_service, db=db)
    cleanup_worker = build_cleanup_worker(retention_service, db=db)
    archive_worker = build_archive_worker(object_storage, db=db)

    # --- Event subscriptions (§18: modules decoupled via EventBus) ---
    event_bus.subscribe(event_names.VIOLATION_CREATED, notification_service.notify_violation_created)
    event_bus.subscribe(event_names.RADAR_OFFLINE, notification_service.notify_radar_offline)

    return Container(
        settings=settings, db=db, event_bus=event_bus,
        road_repository=road_repository, radar_repository=radar_repository,
        vehicle_repository=vehicle_repository, violation_repository=violation_repository,
        law_repository=law_repository, audit_repository=audit_repository,
        admin_repository=admin_repository, route_repository=route_repository,
        whitelist_repository=whitelist_repository, role_repository=role_repository,
        vehicle_pass_repository=vehicle_pass_repository, evidence_repository=evidence_repository,
        system_settings_repository=system_settings_repository,
        notification_repository=notification_repository,
        camera_repository=camera_repository, cv_repository=cv_repository,
        ai_model_repository=ai_model_repository, device_identity_repository=device_identity_repository,
        iag_repository=iag_repository, data_governance_repository=data_governance_repository,
        operations_repository=operations_repository,
        audit_service=audit_service, authorization_service=authorization_service,
        authentication_service=authentication_service, radar_service=radar_service,
        road_service=road_service,
        law_service=law_service, vehicle_service=vehicle_service,
        whitelist_service=whitelist_service, ocr_service=ocr_service,
        evidence_service=evidence_service, route_service=route_service,
        average_speed_service=average_speed_service, fine_service=fine_service,
        notification_service=notification_service,
        traffic_processing_service=traffic_processing_service,
        retention_service=retention_service,
        report_service=report_service,
        security_monitoring_service=security_monitoring_service,
        camera_service=camera_service, computer_vision_service=computer_vision_service,
        human_review_service=human_review_service, ai_model_service=ai_model_service,
        ai_drift_service=ai_drift_service,
        device_identity_service=device_identity_service, iag_service=iag_service,
        data_governance_service=data_governance_service,
        operations_command_service=operations_command_service,
        login_rate_limiter=login_rate_limiter,
        object_storage=object_storage,
        signing_adapter=signing_adapter,
        notification_worker=notification_worker,
        image_processing_worker=image_processing_worker,
        cleanup_worker=cleanup_worker,
        archive_worker=archive_worker,
    )
