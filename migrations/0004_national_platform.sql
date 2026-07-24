-- migrations/0004_national_platform.sql
-- v5.2 (Annexes document — implementation of the software-related parts of
-- VOLUME I/II/III/IV). Physical infrastructure (data centers, real network
-- equipment) is NOT HERE — only their SOFTWARE side (inventory/monitoring/
-- audit) has been modeled.

PRAGMA foreign_keys = ON;

-- =============================================================================
-- A. CAMERA MANAGEMENT (VOLUME I §1.4) — PARALLEL to Radar, same pattern
-- =============================================================================
CREATE TABLE IF NOT EXISTS Camera (
    camera_code     TEXT PRIMARY KEY,
    road_id         INTEGER,
    radar_code      TEXT,                  -- associated radar (if at the same point), may be NULL
    purpose         TEXT NOT NULL DEFAULT 'ANPR',  -- 'ANPR' | 'SURVEILLANCE' | 'INCIDENT_DETECTION'
    manufacturer    TEXT,
    model           TEXT,
    firmware        TEXT,
    ip_address      TEXT,
    lat             REAL,
    lon             REAL,
    status          TEXT NOT NULL DEFAULT 'ACTIVE',
    active          INTEGER NOT NULL DEFAULT 1,
    installed_at    TEXT,
    FOREIGN KEY (road_id) REFERENCES Road(id) ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY (radar_code) REFERENCES Radar(radar_code) ON DELETE SET NULL ON UPDATE CASCADE,
    CHECK (purpose IN ('ANPR', 'SURVEILLANCE', 'INCIDENT_DETECTION')),
    CHECK (status IN ('ACTIVE', 'OFFLINE', 'TEST', 'MAINTENANCE')),
    CHECK (active IN (0, 1))
);
CREATE INDEX IF NOT EXISTS idx_camera_road ON Camera(road_id);
CREATE INDEX IF NOT EXISTS idx_camera_status ON Camera(status);

CREATE TABLE IF NOT EXISTS CameraHealth (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    camera_code     TEXT NOT NULL,
    temperature_c   REAL,
    stream_status   TEXT,          -- 'OK' | 'DEGRADED' | 'DOWN'
    network_status  TEXT,
    last_heartbeat  TEXT NOT NULL,
    FOREIGN KEY (camera_code) REFERENCES Camera(camera_code) ON DELETE RESTRICT ON UPDATE CASCADE,
    CHECK (stream_status IS NULL OR stream_status IN ('OK', 'DEGRADED', 'DOWN')),
    CHECK (network_status IS NULL OR network_status IN ('ONLINE', 'OFFLINE', 'DEGRADED'))
);
CREATE INDEX IF NOT EXISTS idx_cam_health_code_time ON CameraHealth(camera_code, last_heartbeat);

-- =============================================================================
-- B. COMPUTER VISION / HUMAN-IN-THE-LOOP (VOLUME I §1.5-1.9, §7.10-7.11)
-- =============================================================================
-- CVDetectionEvent: an event detected by a camera that does NOT YET have a
-- legal decision (§1.6 — "Human Review Principle": AI ONLY detects, the
-- decision is made by a HUMAN). UNLIKE speed violations (Violation), the
-- status ALWAYS starts at 'PENDING_REVIEW' and CANNOT automatically
-- transition to a legal outcome (see AI Decision Policy — services/computer_vision_service.py).
CREATE TABLE IF NOT EXISTS CVDetectionEvent (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    camera_code         TEXT NOT NULL,
    event_type          TEXT NOT NULL,
    plate_candidate      TEXT,
    confidence          REAL NOT NULL,
    ai_model_id          INTEGER,
    detected_at          TEXT NOT NULL,
    evidence_hash        TEXT NOT NULL,
    status               TEXT NOT NULL DEFAULT 'PENDING_REVIEW',
    reviewed_by          TEXT,
    reviewed_at          TEXT,
    review_decision       TEXT,
    supervisor_approved_by TEXT,
    supervisor_approved_at TEXT,
    violation_id          INTEGER,      -- the Violation linked if approved
    FOREIGN KEY (camera_code) REFERENCES Camera(camera_code) ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY (ai_model_id) REFERENCES AIModel(id) ON DELETE SET NULL,
    FOREIGN KEY (reviewed_by) REFERENCES Admin(username) ON DELETE SET NULL ON UPDATE CASCADE,
    FOREIGN KEY (supervisor_approved_by) REFERENCES Admin(username) ON DELETE SET NULL ON UPDATE CASCADE,
    FOREIGN KEY (violation_id) REFERENCES Violation(id) ON DELETE SET NULL,
    CHECK (event_type IN ('SEATBELT', 'PHONE_USE', 'DRIVER_DISTRACTION', 'WRONG_WAY',
                          'STOPPED_VEHICLE', 'ACCIDENT_LIKELY', 'ROAD_BLOCKED', 'FIRE_SMOKE',
                          'SUSPICIOUS_BEHAVIOR', 'FAKE_PLATE_SUSPECTED')),
    CHECK (confidence BETWEEN 0 AND 100),
    CHECK (status IN ('PENDING_REVIEW', 'APPROVED', 'REJECTED', 'ESCALATED')),
    CHECK (review_decision IS NULL OR review_decision IN ('APPROVED', 'REJECTED'))
);
CREATE INDEX IF NOT EXISTS idx_cvevent_status ON CVDetectionEvent(status);
CREATE INDEX IF NOT EXISTS idx_cvevent_camera_time ON CVDetectionEvent(camera_code, detected_at);

-- AIFeedbackRecord (§7.11): CV results REJECTED/corrected by an operator —
-- for RE-training the model. Only CONFIRMED data (that has passed human
-- review) lands here.
CREATE TABLE IF NOT EXISTS AIFeedbackRecord (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    cv_detection_event_id INTEGER NOT NULL,
    original_prediction   TEXT NOT NULL,
    corrected_label       TEXT,
    reviewer              TEXT NOT NULL,
    created_at            TEXT NOT NULL,
    FOREIGN KEY (cv_detection_event_id) REFERENCES CVDetectionEvent(id) ON DELETE CASCADE,
    FOREIGN KEY (reviewer) REFERENCES Admin(username) ON DELETE SET NULL ON UPDATE CASCADE
);

-- AIModel Registry + Lifecycle (§8.10). Maker-checker (Separation of
-- Duties, VOLUME III): `registered_by` != `approved_by` is MANDATORY (see
-- services/ai_model_service.py: approve() check).
CREATE TABLE IF NOT EXISTS AIModel (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL,
    version         TEXT NOT NULL,
    category        TEXT NOT NULL,        -- 'ANPR' | 'SEATBELT' | 'PHONE_USE' | ...
    status          TEXT NOT NULL DEFAULT 'REGISTERED',
    registered_by   TEXT NOT NULL,
    registered_at   TEXT NOT NULL,
    approved_by     TEXT,
    approved_at     TEXT,
    deployed_at     TEXT,
    retired_at      TEXT,
    notes           TEXT,
    FOREIGN KEY (registered_by) REFERENCES Admin(username) ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY (approved_by) REFERENCES Admin(username) ON DELETE SET NULL ON UPDATE CASCADE,
    UNIQUE (name, version),
    CHECK (status IN ('REGISTERED', 'TESTING', 'EVALUATED', 'APPROVED', 'PILOT',
                      'STAGING', 'PRODUCTION', 'MONITORING', 'RETIRED'))
);
CREATE INDEX IF NOT EXISTS idx_aimodel_status ON AIModel(status);

-- =============================================================================
-- C. DEVICE IDENTITY (VOLUME I §6.7, VOLUME II §10) — certificate-based
-- =============================================================================
CREATE TABLE IF NOT EXISTS DeviceCertificate (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    device_type         TEXT NOT NULL,       -- 'RADAR' | 'CAMERA'
    device_code         TEXT NOT NULL,
    certificate_serial  TEXT NOT NULL UNIQUE,
    public_key_fingerprint TEXT NOT NULL,
    issued_at           TEXT NOT NULL,
    expires_at          TEXT NOT NULL,
    revoked             INTEGER NOT NULL DEFAULT 0,
    revoked_at          TEXT,
    revoke_reason       TEXT,
    CHECK (device_type IN ('RADAR', 'CAMERA')),
    CHECK (revoked IN (0, 1))
);
CREATE INDEX IF NOT EXISTS idx_devicecert_device ON DeviceCertificate(device_type, device_code);

-- API Client Management (VOLUME II §11) — registration of external systems
CREATE TABLE IF NOT EXISTS APIClient (
    client_id       TEXT PRIMARY KEY,
    client_name     TEXT NOT NULL,
    secret_hash     TEXT NOT NULL,
    scopes          TEXT NOT NULL,        -- comma-separated permission list
    rate_limit_per_minute INTEGER NOT NULL DEFAULT 60,
    active          INTEGER NOT NULL DEFAULT 1,
    created_at      TEXT NOT NULL,
    created_by      TEXT,
    last_used_at    TEXT,
    CHECK (active IN (0, 1))
);

-- =============================================================================
-- D. IDENTITY & ACCESS GOVERNANCE — IAG (VOLUME IV §21)
-- =============================================================================
-- JIT (Just-In-Time) Access: temporary, task-bound permission that expires automatically.
CREATE TABLE IF NOT EXISTS JITAccessGrant (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    username        TEXT NOT NULL,
    permission_name TEXT NOT NULL,
    justification   TEXT NOT NULL,
    granted_by      TEXT NOT NULL,
    granted_at      TEXT NOT NULL,
    expires_at      TEXT NOT NULL,
    revoked         INTEGER NOT NULL DEFAULT 0,
    revoked_at      TEXT,
    FOREIGN KEY (username) REFERENCES Admin(username) ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY (granted_by) REFERENCES Admin(username) ON DELETE RESTRICT ON UPDATE CASCADE,
    CHECK (revoked IN (0, 1))
);
CREATE INDEX IF NOT EXISTS idx_jitaccess_username ON JITAccessGrant(username, expires_at);

-- Break-Glass Emergency Access (§11) — extensively audited,
-- time-limited emergency access.
CREATE TABLE IF NOT EXISTS BreakGlassAccessLog (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    username        TEXT NOT NULL,
    reason          TEXT NOT NULL,
    activated_at    TEXT NOT NULL,
    expires_at      TEXT NOT NULL,
    deactivated_at  TEXT,
    reviewed_by     TEXT,
    reviewed_at     TEXT,
    review_notes    TEXT,
    FOREIGN KEY (username) REFERENCES Admin(username) ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY (reviewed_by) REFERENCES Admin(username) ON DELETE SET NULL ON UPDATE CASCADE
);

-- Access Certification Campaign (§10) — a periodic process of "who has
-- access to what, the manager certifies/revokes it".
CREATE TABLE IF NOT EXISTS AccessCertificationCampaign (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    title           TEXT NOT NULL,
    started_by      TEXT NOT NULL,
    started_at      TEXT NOT NULL,
    closed_at       TEXT,
    status          TEXT NOT NULL DEFAULT 'OPEN',
    FOREIGN KEY (started_by) REFERENCES Admin(username) ON DELETE RESTRICT ON UPDATE CASCADE,
    CHECK (status IN ('OPEN', 'CLOSED'))
);

CREATE TABLE IF NOT EXISTS AccessCertificationItem (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id     INTEGER NOT NULL,
    username        TEXT NOT NULL,
    role_name       TEXT NOT NULL,
    decision        TEXT NOT NULL DEFAULT 'PENDING',
    decided_by      TEXT,
    decided_at      TEXT,
    FOREIGN KEY (campaign_id) REFERENCES AccessCertificationCampaign(id) ON DELETE CASCADE,
    FOREIGN KEY (username) REFERENCES Admin(username) ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY (decided_by) REFERENCES Admin(username) ON DELETE SET NULL ON UPDATE CASCADE,
    CHECK (decision IN ('PENDING', 'CERTIFIED', 'REVOKED'))
);
CREATE INDEX IF NOT EXISTS idx_accesscert_campaign ON AccessCertificationItem(campaign_id);

-- PAM (Privileged Access Management) Session — recording of
-- privileged sessions (NOT real "session recording" video/keystroke
-- — ONLY metadata/command logs are stored here).
CREATE TABLE IF NOT EXISTS PAMSession (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    username        TEXT NOT NULL,
    started_at      TEXT NOT NULL,
    ended_at        TEXT,
    reason          TEXT NOT NULL,
    commands_log    TEXT,          -- JSON array (log of executed commands)
    FOREIGN KEY (username) REFERENCES Admin(username) ON DELETE CASCADE ON UPDATE CASCADE
);

-- =============================================================================
-- E. DATA GOVERNANCE (VOLUME I §7.14-7.16, VOLUME IV §22)
-- =============================================================================
CREATE TABLE IF NOT EXISTS DataCatalogEntry (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    table_name      TEXT NOT NULL,
    column_name     TEXT,
    business_name   TEXT,
    description     TEXT,
    data_owner      TEXT NOT NULL,
    classification  TEXT NOT NULL,
    updated_at      TEXT NOT NULL,
    UNIQUE (table_name, column_name),
    CHECK (classification IN ('PUBLIC', 'INTERNAL', 'CONFIDENTIAL', 'RESTRICTED', 'CRITICAL_NATIONAL'))
);

CREATE TABLE IF NOT EXISTS DataQualityIssue (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    table_name      TEXT NOT NULL,
    record_id       TEXT,
    issue_type      TEXT NOT NULL,     -- 'INCOMPLETE'|'DUPLICATE'|'INVALID_COORDINATE'|'INVALID_DATE'|'LOW_OCR_CONFIDENCE'|'LOGICAL_CONTRADICTION'
    details         TEXT,
    detected_at     TEXT NOT NULL,
    resolved         INTEGER NOT NULL DEFAULT 0,
    resolved_at      TEXT,
    CHECK (resolved IN (0, 1))
);
CREATE INDEX IF NOT EXISTS idx_dataquality_table ON DataQualityIssue(table_name, resolved);

CREATE TABLE IF NOT EXISTS KeyRotationLog (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    key_purpose     TEXT NOT NULL,      -- 'ENCRYPTION' | 'TOKEN_SIGNING'
    rotated_by      TEXT NOT NULL,
    rotated_at      TEXT NOT NULL,
    old_key_fingerprint TEXT,
    new_key_fingerprint TEXT NOT NULL
);

-- =============================================================================
-- F. NATIONAL OPERATIONS COMMAND & CONTROL — NOCCP (VOLUME IV §51)
-- =============================================================================
CREATE TABLE IF NOT EXISTS Incident (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    title           TEXT NOT NULL,
    category        TEXT NOT NULL,       -- 'DEVICE'|'NETWORK'|'SECURITY'|'DATA'|'AI'|'OTHER'
    priority        TEXT NOT NULL,       -- P1-P5
    status          TEXT NOT NULL DEFAULT 'DETECTED',
    source_component TEXT,
    assigned_to     TEXT,
    detected_at     TEXT NOT NULL,
    classified_at   TEXT,
    assigned_at     TEXT,
    response_started_at TEXT,
    resolved_at     TEXT,
    reviewed_at     TEXT,
    root_cause      TEXT,
    FOREIGN KEY (assigned_to) REFERENCES Admin(username) ON DELETE SET NULL ON UPDATE CASCADE,
    CHECK (priority IN ('P1', 'P2', 'P3', 'P4', 'P5')),
    CHECK (status IN ('DETECTED', 'CLASSIFIED', 'ASSIGNED', 'RESPONDING', 'RESOLVED', 'REVIEWED'))
);
CREATE INDEX IF NOT EXISTS idx_incident_status ON Incident(status);
CREATE INDEX IF NOT EXISTS idx_incident_priority ON Incident(priority);

CREATE TABLE IF NOT EXISTS AlertCorrelationGroup (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    root_cause_hint TEXT,
    created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS IncidentCorrelation (
    incident_id     INTEGER NOT NULL,
    group_id        INTEGER NOT NULL,
    PRIMARY KEY (incident_id, group_id),
    FOREIGN KEY (incident_id) REFERENCES Incident(id) ON DELETE CASCADE,
    FOREIGN KEY (group_id) REFERENCES AlertCorrelationGroup(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS OperatorShift (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    username        TEXT NOT NULL,
    region          TEXT,
    shift_start     TEXT NOT NULL,
    shift_end       TEXT,
    responsibility_area TEXT,
    FOREIGN KEY (username) REFERENCES Admin(username) ON DELETE CASCADE ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_shift_username ON OperatorShift(username, shift_start);

-- Command Workflow (maker-checker, Separation of Duties) — e.g.
-- a "restart RADAR-125" command.
CREATE TABLE IF NOT EXISTS OperationalCommand (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    command_type    TEXT NOT NULL,
    target          TEXT NOT NULL,
    requested_by    TEXT NOT NULL,
    requested_at    TEXT NOT NULL,
    approved_by     TEXT,
    approved_at     TEXT,
    executed_at     TEXT,
    status          TEXT NOT NULL DEFAULT 'REQUESTED',
    result          TEXT,
    FOREIGN KEY (requested_by) REFERENCES Admin(username) ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY (approved_by) REFERENCES Admin(username) ON DELETE SET NULL ON UPDATE CASCADE,
    CHECK (status IN ('REQUESTED', 'APPROVED', 'REJECTED', 'EXECUTED', 'FAILED'))
);
CREATE INDEX IF NOT EXISTS idx_opcommand_status ON OperationalCommand(status);
