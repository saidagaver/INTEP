-- migrations/0002_phase2_tables.sql
-- v5 (Phase 2): ADDITIONAL tables needed for the backend refactor.
-- (Role/Permission/UserRole/SystemSettings etc. are ALREADY in 0001 — that
-- was Phase 1's work. ONLY new tables SPECIFIC to Phase 2 are added here.)

PRAGMA foreign_keys = ON;

-- §5: Password History — to prevent reuse of the last N passwords.
-- CASCADE if the Admin is deleted (the history is not needed for anything else).
CREATE TABLE IF NOT EXISTS PasswordHistory (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    username        TEXT NOT NULL,
    password_hash   TEXT NOT NULL,
    salt            TEXT NOT NULL,
    changed_at      TEXT NOT NULL,
    FOREIGN KEY (username) REFERENCES Admin(username) ON DELETE CASCADE ON UPDATE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_passwordhistory_username_time ON PasswordHistory(username, changed_at);

-- §5: Session / Refresh Token — even without an HTTP layer, the
-- authentication service already issues an opaque session + refresh token
-- pair (see app/security/tokens.py). Only the HASH of the token is stored
-- (never itself) — even if the database leaks, tokens cannot be used directly.
CREATE TABLE IF NOT EXISTS Session (
    session_id          TEXT PRIMARY KEY,
    username            TEXT NOT NULL,
    token_hash          TEXT NOT NULL,
    refresh_token_hash  TEXT,
    ip                  TEXT,
    browser             TEXT,
    device              TEXT,
    created_at          TEXT NOT NULL,
    expires_at          TEXT NOT NULL,
    refresh_expires_at  TEXT,
    revoked             INTEGER NOT NULL DEFAULT 0,
    revoked_at          TEXT,
    FOREIGN KEY (username) REFERENCES Admin(username) ON DELETE CASCADE ON UPDATE CASCADE,
    CHECK (revoked IN (0, 1))
);
CREATE INDEX IF NOT EXISTS idx_session_username ON Session(username);
CREATE INDEX IF NOT EXISTS idx_session_expires ON Session(expires_at);

-- §13: Notification Service — log of send attempts/results
-- (to track which retry attempt number it is).
CREATE TABLE IF NOT EXISTS NotificationLog (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    channel         TEXT NOT NULL,
    recipient       TEXT NOT NULL,
    subject         TEXT,
    message         TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'PENDING',
    attempts        INTEGER NOT NULL DEFAULT 0,
    last_error      TEXT,
    created_at      TEXT NOT NULL,
    sent_at         TEXT,
    CHECK (channel IN ('SMS', 'EMAIL', 'PUSH', 'WEBHOOK')),
    CHECK (status IN ('PENDING', 'SENT', 'FAILED')),
    CHECK (attempts >= 0)
);
CREATE INDEX IF NOT EXISTS idx_notificationlog_status ON NotificationLog(status);

-- §11: Evidence Chain — for each piece of evidence (Violation/VehiclePass),
-- a HASH CHAIN referencing the hash of the previous chain row (a
-- blockchain-style "append-only" log) — this later allows verifying across
-- the entire chain whether ANY row has been tampered with (see
-- app/services/evidence_service.py: verify_chain()).
CREATE TABLE IF NOT EXISTS EvidenceChain (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_type     TEXT NOT NULL,        -- 'Violation' | 'VehiclePass'
    entity_id       INTEGER NOT NULL,
    content_hash    TEXT NOT NULL,
    previous_hash   TEXT,                 -- NULL only for the FIRST row of the chain
    signature       TEXT,                 -- reserved (see schema.sql: Violation.signature comment)
    created_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_evidencechain_entity ON EvidenceChain(entity_type, entity_id);
CREATE INDEX IF NOT EXISTS idx_evidencechain_created ON EvidenceChain(created_at);
