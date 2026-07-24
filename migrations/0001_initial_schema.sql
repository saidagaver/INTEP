-- migrations/0001_initial_schema.sql
-- This is the first migration, tracked by the migration mechanism
-- (app/core/migrator.py). All subsequent schema changes (e.g. 0002_...)
-- are added to this directory as a newly numbered file — schema.sql
-- itself is never edited directly; it is a generated snapshot (see
-- scripts/regenerate_schema_sql.py).

-- =============================================================================
--  Intelligent National Traffic Enforcement Platform :: Base schema
--  Prototyped on SQLite; see docs/postgres-migration.md for the
--  PostgreSQL backend.
-- =============================================================================

PRAGMA foreign_keys = ON;

-- =============================================================================
-- 1.6 NORMALIZATION NOTES (3NF/BCNF)
-- =============================================================================
-- - VehicleOwner is split off from Vehicle (driver/owner differ; "ownership
--   history" kept via registered_from/registered_to) — no repeating group.
-- - PhotoMetadata and OCRResult are separate tables from VehiclePass: each
--   crossing has ONE VehiclePass row, but photo forensics (EXIF, SHA256) and
--   OCR analysis (alternative readings) are kept in INDEPENDENT tables.
-- - A RolePermission (many-to-many) table has been added between Role/
--   Permission — although not explicitly named in the document, it is a
--   logical necessity for normal (3NF) association between Role and Permission.
-- - LawArticle remains versioned (code may repeat), so the `code` column is
--   NEVER an FK target (only `id` is unique) — see the Violation.law_code
--   comment.
-- =============================================================================

CREATE TABLE IF NOT EXISTS Road (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    road_code       TEXT UNIQUE,
    name            TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS Radar (
    radar_code      TEXT PRIMARY KEY,
    road_id         INTEGER NOT NULL,
    sequence_no     INTEGER NOT NULL,
    speed_limit     REAL NOT NULL,
    lat             REAL,
    lon             REAL,
    status          TEXT NOT NULL DEFAULT 'ACTIVE',
    camera_model    TEXT,
    firmware        TEXT,
    serial_number   TEXT UNIQUE,
    gps_accuracy    REAL,
    direction       INTEGER,
    calibration_date TEXT,
    last_service    TEXT,
    active          INTEGER NOT NULL DEFAULT 1,
    installed_at    TEXT,
    FOREIGN KEY (road_id) REFERENCES Road(id) ON DELETE RESTRICT ON UPDATE CASCADE,
    CHECK (speed_limit > 0),
    CHECK (gps_accuracy IS NULL OR gps_accuracy >= 0),
    CHECK (direction IS NULL OR direction IN (0, 90, 180, 270)),
    CHECK (status IN ('ACTIVE', 'OFFLINE', 'TEST', 'MAINTENANCE')),
    CHECK (active IN (0, 1))
);

CREATE TABLE IF NOT EXISTS RoadSegment (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    radar_from      TEXT NOT NULL,
    radar_to        TEXT NOT NULL,
    sub_distance_km REAL NOT NULL,
    sub_limit       REAL NOT NULL,
    FOREIGN KEY (radar_from) REFERENCES Radar(radar_code) ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY (radar_to)   REFERENCES Radar(radar_code) ON DELETE RESTRICT ON UPDATE CASCADE,
    CHECK (sub_distance_km > 0),
    CHECK (sub_limit > 0)
);

CREATE TABLE IF NOT EXISTS Whitelist (
    plate           TEXT PRIMARY KEY,
    reason          TEXT,
    added_at        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS Admin (
    username            TEXT PRIMARY KEY,
    password_hash       TEXT NOT NULL,
    salt                TEXT NOT NULL,
    created_at          TEXT NOT NULL,
    primary_role_name   TEXT,
    active              INTEGER NOT NULL DEFAULT 1,
    last_login          TEXT,
    password_changed_at TEXT NOT NULL,
    failed_attempts     INTEGER NOT NULL DEFAULT 0,
    lock_until          TEXT,
    mfa_secret          TEXT,
    mfa_enabled         INTEGER NOT NULL DEFAULT 0,
    password_expires_at TEXT,
    session_count       INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (primary_role_name) REFERENCES Role(role_name) ON DELETE SET NULL ON UPDATE CASCADE,
    CHECK (active IN (0, 1)),
    CHECK (mfa_enabled IN (0, 1)),
    CHECK (failed_attempts >= 0),
    CHECK (session_count >= 0)
);

CREATE TABLE IF NOT EXISTS LawArticle (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    code                TEXT NOT NULL,
    article_no          TEXT NOT NULL,
    description         TEXT NOT NULL,
    fine_amount         REAL NOT NULL,
    penalty_points      INTEGER DEFAULT 0,
    effective_from      TEXT NOT NULL,
    effective_to        TEXT,
    approved_by         TEXT,
    approved_date       TEXT,
    gazette_number      TEXT,
    source_document     TEXT,
    sha256_checksum     TEXT,
    change_reason       TEXT,
    previous_version_id INTEGER,
    next_version_id     INTEGER,
    UNIQUE (code, effective_from),
    FOREIGN KEY (previous_version_id) REFERENCES LawArticle(id) ON DELETE SET NULL,
    FOREIGN KEY (next_version_id)     REFERENCES LawArticle(id) ON DELETE SET NULL,
    CHECK (fine_amount >= 0),
    CHECK (penalty_points >= 0)
);

CREATE TABLE IF NOT EXISTS PendingCrossingCache (
    plate           TEXT PRIMARY KEY,
    radar_code      TEXT NOT NULL,
    ts              TEXT NOT NULL,
    photo_path      TEXT,
    instant_speed   REAL,
    FOREIGN KEY (radar_code) REFERENCES Radar(radar_code) ON DELETE CASCADE ON UPDATE CASCADE,
    CHECK (instant_speed IS NULL OR instant_speed >= 0)
);

CREATE TABLE IF NOT EXISTS VehiclePass (
    id                          INTEGER PRIMARY KEY AUTOINCREMENT,
    plate                       TEXT NOT NULL,
    radar_code                  TEXT NOT NULL,
    ts                          TEXT NOT NULL,
    instant_speed               REAL NOT NULL,
    lane_violation              INTEGER DEFAULT 0,
    seatbelt_violation          INTEGER DEFAULT 0,
    phone_violation             INTEGER DEFAULT 0,
    wrong_way_violation         INTEGER DEFAULT 0,
    red_light_violation         INTEGER DEFAULT 0,
    bus_lane_violation          INTEGER DEFAULT 0,
    no_helmet_violation         INTEGER DEFAULT 0,
    plate_concealed_violation   INTEGER DEFAULT 0,
    photo_path                  TEXT,
    ocr_confidence              REAL,
    camera_temperature          REAL,
    image_sha256                TEXT,
    video_path                  TEXT,
    processing_time_ms          REAL,
    exposure                    REAL,
    brightness                  REAL,
    ocr_version                 TEXT,
    ai_version                  TEXT,
    FOREIGN KEY (radar_code) REFERENCES Radar(radar_code) ON DELETE RESTRICT ON UPDATE CASCADE,
    CHECK (instant_speed >= 0),
    CHECK (ocr_confidence IS NULL OR (ocr_confidence >= 0 AND ocr_confidence <= 100)),
    CHECK (processing_time_ms IS NULL OR processing_time_ms >= 0),
    CHECK (lane_violation IN (0, 1)),
    CHECK (seatbelt_violation IN (0, 1)),
    CHECK (phone_violation IN (0, 1)),
    CHECK (wrong_way_violation IN (0, 1)),
    CHECK (red_light_violation IN (0, 1)),
    CHECK (bus_lane_violation IN (0, 1)),
    CHECK (no_helmet_violation IN (0, 1)),
    CHECK (plate_concealed_violation IN (0, 1))
);

CREATE TABLE IF NOT EXISTS AverageSpeedCalculation (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    plate           TEXT NOT NULL,
    radar_from      TEXT NOT NULL,
    radar_to        TEXT NOT NULL,
    route_path      TEXT,
    distance_km     REAL NOT NULL,
    duration_sec    REAL NOT NULL,
    avg_speed       REAL NOT NULL,
    limit_used      REAL NOT NULL,
    exceeded        INTEGER DEFAULT 0,
    created_at      TEXT NOT NULL,
    FOREIGN KEY (radar_from) REFERENCES Radar(radar_code) ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY (radar_to)   REFERENCES Radar(radar_code) ON DELETE RESTRICT ON UPDATE CASCADE,
    CHECK (distance_km >= 0),
    CHECK (duration_sec >= 0),
    CHECK (avg_speed >= 0),
    CHECK (limit_used > 0),
    CHECK (exceeded IN (0, 1))
);

CREATE TABLE IF NOT EXISTS Violation (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    plate           TEXT NOT NULL,
    violation_type  TEXT NOT NULL,
    radar_from      TEXT,
    radar_to        TEXT,
    route_path      TEXT,
    distance_km     REAL,
    duration_sec    REAL,
    measured_speed  REAL,
    limit_used      REAL,
    law_code        TEXT,
    fine_amount     REAL,
    penalty_points  INTEGER,
    is_exempt       INTEGER DEFAULT 0,
    photo_path      TEXT,
    occurred_at     TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'ACTIVE',
    review_notes    TEXT,
    appeal_reason   TEXT,
    appeal_filed_at TEXT,
    signature       TEXT,
    hash            TEXT,
    decision        TEXT,
    reviewed_by     TEXT,
    reviewed_at     TEXT,
    cancel_reason   TEXT,
    FOREIGN KEY (radar_from) REFERENCES Radar(radar_code) ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY (radar_to)   REFERENCES Radar(radar_code) ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY (reviewed_by) REFERENCES Admin(username) ON DELETE SET NULL ON UPDATE CASCADE,
    CHECK (fine_amount IS NULL OR fine_amount >= 0),
    CHECK (penalty_points IS NULL OR penalty_points >= 0),
    CHECK (is_exempt IN (0, 1)),
    CHECK (status IN ('ACTIVE', 'UNDER_REVIEW', 'APPEALED', 'CANCELLED', 'PAID', 'VOID')),
    CHECK (decision IS NULL OR decision IN ('UPHELD', 'OVERTURNED', 'PARTIAL'))
);

CREATE TABLE IF NOT EXISTS AuditLog (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    ts              TEXT NOT NULL,
    actor           TEXT NOT NULL,
    action          TEXT NOT NULL,
    details         TEXT,
    ip              TEXT,
    browser         TEXT,
    device          TEXT,
    session_id      TEXT,
    request_id      TEXT,
    before_value    TEXT,
    after_value     TEXT,
    success         INTEGER DEFAULT 1,
    duration_ms     REAL,
    error_code      TEXT,
    stack_trace     TEXT,
    CHECK (success IS NULL OR success IN (0, 1)),
    CHECK (duration_ms IS NULL OR duration_ms >= 0)
);

CREATE TABLE IF NOT EXISTS Vehicle (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    vin                 TEXT NOT NULL UNIQUE,
    current_plate       TEXT,
    make                TEXT,
    model               TEXT,
    manufacture_year    INTEGER,
    color               TEXT,
    category            TEXT,
    registered_at       TEXT NOT NULL,
    active              INTEGER NOT NULL DEFAULT 1,
    CHECK (manufacture_year IS NULL OR manufacture_year >= 1900),
    CHECK (active IN (0, 1))
);

CREATE TABLE IF NOT EXISTS VehicleOwner (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    vehicle_id      INTEGER NOT NULL,
    owner_name      TEXT NOT NULL,
    owner_id_number TEXT,
    contact_phone   TEXT,
    contact_email   TEXT,
    registered_from TEXT NOT NULL,
    registered_to   TEXT,
    active          INTEGER NOT NULL DEFAULT 1,
    FOREIGN KEY (vehicle_id) REFERENCES Vehicle(id) ON DELETE CASCADE ON UPDATE CASCADE,
    CHECK (active IN (0, 1))
);

CREATE TABLE IF NOT EXISTS RadarHealth (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    radar_code      TEXT NOT NULL,
    temperature_c   REAL,
    cpu_percent     REAL,
    ram_percent     REAL,
    disk_percent    REAL,
    camera_status   TEXT,
    network_status  TEXT,
    last_heartbeat  TEXT NOT NULL,
    FOREIGN KEY (radar_code) REFERENCES Radar(radar_code) ON DELETE RESTRICT ON UPDATE CASCADE,
    CHECK (cpu_percent  IS NULL OR (cpu_percent  BETWEEN 0 AND 100)),
    CHECK (ram_percent  IS NULL OR (ram_percent  BETWEEN 0 AND 100)),
    CHECK (disk_percent IS NULL OR (disk_percent BETWEEN 0 AND 100)),
    CHECK (camera_status  IS NULL OR camera_status  IN ('OK', 'DEGRADED', 'FAILED', 'UNKNOWN')),
    CHECK (network_status IS NULL OR network_status IN ('ONLINE', 'OFFLINE', 'DEGRADED'))
);

CREATE TABLE IF NOT EXISTS OCRResult (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    vehicle_pass_id       INTEGER NOT NULL,
    recognized_plate      TEXT,
    confidence            REAL,
    alternative_readings  TEXT,
    processed_at          TEXT NOT NULL,
    FOREIGN KEY (vehicle_pass_id) REFERENCES VehiclePass(id) ON DELETE CASCADE ON UPDATE CASCADE,
    CHECK (confidence IS NULL OR (confidence BETWEEN 0 AND 100))
);

CREATE TABLE IF NOT EXISTS PhotoMetadata (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    vehicle_pass_id   INTEGER NOT NULL,
    sha256            TEXT UNIQUE,
    file_size_bytes   INTEGER,
    resolution        TEXT,
    exif_json         TEXT,
    camera_model      TEXT,
    captured_at       TEXT,
    FOREIGN KEY (vehicle_pass_id) REFERENCES VehiclePass(id) ON DELETE CASCADE ON UPDATE CASCADE,
    CHECK (file_size_bytes IS NULL OR file_size_bytes > 0)
);

CREATE TABLE IF NOT EXISTS Role (
    role_name       TEXT PRIMARY KEY,
    description     TEXT
);

CREATE TABLE IF NOT EXISTS Permission (
    permission_name TEXT PRIMARY KEY,
    description     TEXT
);

CREATE TABLE IF NOT EXISTS RolePermission (
    role_name       TEXT NOT NULL,
    permission_name TEXT NOT NULL,
    PRIMARY KEY (role_name, permission_name),
    FOREIGN KEY (role_name)       REFERENCES Role(role_name)             ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY (permission_name) REFERENCES Permission(permission_name) ON DELETE CASCADE ON UPDATE CASCADE
);

CREATE TABLE IF NOT EXISTS UserRole (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    username        TEXT NOT NULL,
    role_name       TEXT NOT NULL,
    assigned_at     TEXT NOT NULL,
    UNIQUE (username, role_name),
    FOREIGN KEY (username)  REFERENCES Admin(username) ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY (role_name) REFERENCES Role(role_name)  ON DELETE CASCADE ON UPDATE CASCADE
);

CREATE TABLE IF NOT EXISTS LoginHistory (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    username        TEXT NOT NULL,
    ip              TEXT,
    browser         TEXT,
    device          TEXT,
    success         INTEGER NOT NULL,
    attempted_at    TEXT NOT NULL,
    CHECK (success IN (0, 1))
);

CREATE TABLE IF NOT EXISTS SystemSettings (
    setting_key     TEXT PRIMARY KEY,
    setting_value   TEXT NOT NULL,
    description     TEXT,
    updated_at      TEXT NOT NULL,
    updated_by      TEXT
);

CREATE TABLE IF NOT EXISTS RouteHistory (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    requested_by    TEXT,
    radar_from      TEXT NOT NULL,
    radar_to        TEXT NOT NULL,
    distance_km     REAL,
    tmin_hours      REAL,
    route_path      TEXT,
    requested_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS RouteCache (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    radar_from      TEXT NOT NULL,
    radar_to        TEXT NOT NULL,
    distance_km     REAL NOT NULL,
    tmin_hours      REAL NOT NULL,
    route_path      TEXT NOT NULL,
    computed_at     TEXT NOT NULL,
    hit_count       INTEGER NOT NULL DEFAULT 0,
    UNIQUE (radar_from, radar_to),
    FOREIGN KEY (radar_from) REFERENCES Radar(radar_code) ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY (radar_to)   REFERENCES Radar(radar_code) ON DELETE CASCADE ON UPDATE CASCADE,
    CHECK (hit_count >= 0)
);

CREATE TABLE IF NOT EXISTS RoadClosure (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    road_id         INTEGER NOT NULL,
    radar_from      TEXT,
    radar_to        TEXT,
    reason          TEXT NOT NULL,
    closed_from     TEXT NOT NULL,
    closed_to       TEXT,
    created_by      TEXT,
    created_at      TEXT NOT NULL,
    FOREIGN KEY (road_id)    REFERENCES Road(id)          ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY (radar_from) REFERENCES Radar(radar_code) ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY (radar_to)   REFERENCES Radar(radar_code) ON DELETE CASCADE ON UPDATE CASCADE
);

CREATE TABLE IF NOT EXISTS TrafficCondition (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    radar_from      TEXT NOT NULL,
    radar_to        TEXT NOT NULL,
    avg_speed_kmh   REAL,
    density_level   TEXT,
    recorded_at     TEXT NOT NULL,
    FOREIGN KEY (radar_from) REFERENCES Radar(radar_code) ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY (radar_to)   REFERENCES Radar(radar_code) ON DELETE CASCADE ON UPDATE CASCADE,
    CHECK (density_level IS NULL OR density_level IN ('LOW', 'MEDIUM', 'HIGH', 'SEVERE'))
);

CREATE TABLE IF NOT EXISTS AlternativeRoute (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    radar_from      TEXT NOT NULL,
    radar_to        TEXT NOT NULL,
    route_path      TEXT NOT NULL,
    distance_km     REAL,
    tmin_hours      REAL,
    priority        INTEGER NOT NULL DEFAULT 0,
    active          INTEGER NOT NULL DEFAULT 1,
    FOREIGN KEY (radar_from) REFERENCES Radar(radar_code) ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY (radar_to)   REFERENCES Radar(radar_code) ON DELETE CASCADE ON UPDATE CASCADE,
    CHECK (active IN (0, 1))
);

CREATE INDEX IF NOT EXISTS idx_violation_plate       ON Violation(plate);
CREATE INDEX IF NOT EXISTS idx_violation_occurred     ON Violation(occurred_at);
CREATE INDEX IF NOT EXISTS idx_vehiclepass_plate_ts   ON VehiclePass(plate, ts);
CREATE INDEX IF NOT EXISTS idx_lawarticle_code        ON LawArticle(code, effective_from);
CREATE INDEX IF NOT EXISTS idx_roadsegment_from_to    ON RoadSegment(radar_from, radar_to);

CREATE INDEX IF NOT EXISTS idx_violation_plate_occurred   ON Violation(plate, occurred_at);
CREATE INDEX IF NOT EXISTS idx_vehiclepass_radar_ts       ON VehiclePass(radar_code, ts);
CREATE INDEX IF NOT EXISTS idx_radar_road_sequence        ON Radar(road_id, sequence_no);
CREATE INDEX IF NOT EXISTS idx_avgspeedcalc_plate_created ON AverageSpeedCalculation(plate, created_at);

CREATE INDEX IF NOT EXISTS idx_violation_plate_occurred_covering
    ON Violation(plate, occurred_at, law_code, fine_amount, is_exempt);

CREATE INDEX IF NOT EXISTS idx_radar_status              ON Radar(status);
CREATE INDEX IF NOT EXISTS idx_admin_active               ON Admin(active);
CREATE INDEX IF NOT EXISTS idx_admin_primary_role         ON Admin(primary_role_name);
CREATE INDEX IF NOT EXISTS idx_userrole_username           ON UserRole(username);
CREATE INDEX IF NOT EXISTS idx_userrole_role               ON UserRole(role_name);
CREATE INDEX IF NOT EXISTS idx_loginhistory_username_time  ON LoginHistory(username, attempted_at);
CREATE INDEX IF NOT EXISTS idx_radarhealth_radar_time       ON RadarHealth(radar_code, last_heartbeat);
CREATE INDEX IF NOT EXISTS idx_ocrresult_pass               ON OCRResult(vehicle_pass_id);
CREATE INDEX IF NOT EXISTS idx_photometadata_pass            ON PhotoMetadata(vehicle_pass_id);
CREATE INDEX IF NOT EXISTS idx_vehicle_current_plate         ON Vehicle(current_plate);
CREATE INDEX IF NOT EXISTS idx_vehicleowner_vehicle           ON VehicleOwner(vehicle_id);
CREATE INDEX IF NOT EXISTS idx_auditlog_actor_ts              ON AuditLog(actor, ts);
CREATE INDEX IF NOT EXISTS idx_auditlog_action_ts             ON AuditLog(action, ts);
CREATE INDEX IF NOT EXISTS idx_lawarticle_previous_version    ON LawArticle(previous_version_id);
CREATE INDEX IF NOT EXISTS idx_violation_status               ON Violation(status);
CREATE INDEX IF NOT EXISTS idx_violation_reviewed_by          ON Violation(reviewed_by);
CREATE INDEX IF NOT EXISTS idx_roadclosure_road               ON RoadClosure(road_id);
CREATE INDEX IF NOT EXISTS idx_roadclosure_segment            ON RoadClosure(radar_from, radar_to);
CREATE INDEX IF NOT EXISTS idx_trafficcondition_pair_time     ON TrafficCondition(radar_from, radar_to, recorded_at);
CREATE INDEX IF NOT EXISTS idx_alternativeroute_pair          ON AlternativeRoute(radar_from, radar_to);
CREATE INDEX IF NOT EXISTS idx_routehistory_requested_at      ON RouteHistory(requested_at);
