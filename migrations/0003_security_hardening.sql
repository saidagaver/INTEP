-- migrations/0003_security_hardening.sql
-- v5.1 (Phase 3 — Building the Security Architecture)

PRAGMA foreign_keys = ON;

-- §3: Session Management hardening — last activity (for idle timeout)
-- and device fingerprint.
ALTER TABLE Session ADD COLUMN last_activity_at TEXT;
ALTER TABLE Session ADD COLUMN device_fingerprint TEXT;

-- §5: Audit Trail CANNOT BE MODIFIED. Each row references the hash of the
-- PREVIOUS row (see AuditRepository.insert -> hash chain, the SAME logic
-- as EvidenceChain) — this later allows verifying across the entire chain
-- whether ANY row has been tampered with (see AuditService.
-- verify_integrity()).
ALTER TABLE AuditLog ADD COLUMN record_hash TEXT;
ALTER TABLE AuditLog ADD COLUMN previous_hash TEXT;

-- §5 (continued): AuditLog rows also CANNOT be physically UPDATEd/DELETEd —
-- the database ITSELF rejects this via SQLite triggers (not even a bug or
-- violation in the application code can achieve it).
CREATE TRIGGER IF NOT EXISTS trg_auditlog_no_update
BEFORE UPDATE ON AuditLog
BEGIN
    SELECT RAISE(ABORT, 'AuditLog cannot be modified (immutable)');
END;

CREATE TRIGGER IF NOT EXISTS trg_auditlog_no_delete
BEFORE DELETE ON AuditLog
BEGIN
    SELECT RAISE(ABORT, 'AuditLog cannot be deleted (immutable) — archival requires a separate process');
END;

-- §1 (MFA): storage of short-lived, one-time codes for SMS/Email OTP
-- (unlike TOTP, these MUST be VERIFIED server-side, since they are not
-- self-validating). ONLY the HASH is stored.
CREATE TABLE IF NOT EXISTS OtpChallenge (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    username        TEXT NOT NULL,
    channel         TEXT NOT NULL,          -- 'SMS' | 'EMAIL'
    code_hash       TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    expires_at      TEXT NOT NULL,
    consumed        INTEGER NOT NULL DEFAULT 0,
    attempts        INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (username) REFERENCES Admin(username) ON DELETE CASCADE ON UPDATE CASCADE,
    CHECK (channel IN ('SMS', 'EMAIL')),
    CHECK (consumed IN (0, 1)),
    CHECK (attempts >= 0)
);
CREATE INDEX IF NOT EXISTS idx_otpchallenge_username_channel ON OtpChallenge(username, channel);

-- §13: Chain of Custody — the full history of who, when, and through which
-- operation (CREATED/VIEWED/EXPORTED/TRANSFERRED) interacted with a piece
-- of evidence (Violation/VehiclePass).
CREATE TABLE IF NOT EXISTS ChainOfCustodyLog (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_type     TEXT NOT NULL,
    entity_id       INTEGER NOT NULL,
    actor           TEXT NOT NULL,
    action          TEXT NOT NULL,          -- 'CREATED' | 'VIEWED' | 'EXPORTED' | 'TRANSFERRED'
    notes           TEXT,
    occurred_at     TEXT NOT NULL,
    CHECK (action IN ('CREATED', 'VIEWED', 'EXPORTED', 'TRANSFERRED'))
);
CREATE INDEX IF NOT EXISTS idx_custody_entity ON ChainOfCustodyLog(entity_type, entity_id, occurred_at);

-- §16: Backup Security — a log of every backup operation (file, hash,
-- signature, verification result) — see scripts/backup.py / scripts/restore.py.
CREATE TABLE IF NOT EXISTS BackupLog (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    backup_path     TEXT NOT NULL,
    sha256          TEXT NOT NULL,
    signature       TEXT NOT NULL,
    size_bytes      INTEGER,
    created_at      TEXT NOT NULL,
    restored_at     TEXT,
    restore_verified INTEGER
);
