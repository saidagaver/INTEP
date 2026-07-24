-- 0006_idempotency_and_indexing.sql — Closing out Phase 1 audit (§3 "Core
-- Radar Logic" / §4 "Database") findings: preventing duplicate events
-- (idempotency) + missing indexes based on actual repository query patterns.
--
-- CONTEXT: the audit found that `VehiclePass` has NO unique/dedup key at
-- all — if a repeated radar transmission (network retry) calls
-- `process_pass()` a SECOND time for the SAME physical event,
-- instant-speed/AI-flag violations get created AGAIN (average speed was
-- ONLY accidentally protected by the `PendingCrossingCache` logic — see
-- `average_speed_service.py`'s `prev_radar == radar_code` short-circuit).
-- This migration adds TWO layers of protection:
--   1) `idempotency_key` — the caller (radar/edge device) MAY provide this
--      (e.g. the device's own event ID) — if provided, it must be UNIQUE.
--   2) `(radar_code, plate, ts)` — even if the caller does NOT provide an
--      idempotency_key, a SECOND row with the SAME radar+plate+exact
--      timestamp is REJECTED (a retried transmission usually carries the
--      SAME ts, since ts originates on the radar ITSELF, not at the
--      server's receipt time).
--
-- NOTE (applying to an existing, POPULATED production database): if
-- duplicate rows already existed BEFORE this migration, the migration WILL
-- FAIL when the UNIQUE INDEXes below are created — clean up the duplicates
-- manually first (see `SELECT plate, radar_code, ts, COUNT(*) FROM
-- VehiclePass GROUP BY plate, radar_code, ts HAVING COUNT(*) > 1`).

ALTER TABLE VehiclePass ADD COLUMN idempotency_key TEXT;

-- In SQLite (and PostgreSQL), each NULL is treated as DISTINCT within a
-- UNIQUE index — so rows where `idempotency_key` is not provided (NULL) do
-- NOT COLLIDE with each other; only a repeated SAME, NON-NULL value is REJECTED.
CREATE UNIQUE INDEX IF NOT EXISTS idx_vehiclepass_idempotency_key
    ON VehiclePass(idempotency_key);

CREATE UNIQUE INDEX IF NOT EXISTS idx_vehiclepass_dedup_radar_plate_ts
    ON VehiclePass(radar_code, plate, ts);

-- Violation: second-level protection (defense in depth) — so a SECOND
-- Violation row cannot be created for the SAME plate/radar-pair/exact
-- moment/violation-type. Although the `VehiclePass` dedup above stops the
-- process at the EARLIEST point, `FineService.create_violation()` is also
-- called through other paths too (the CV/Human-Review approval flow, `human_review_service.py`).
CREATE UNIQUE INDEX IF NOT EXISTS idx_violation_dedup
    ON Violation(plate, radar_from, radar_to, occurred_at, violation_type);

-- CVDetectionEvent.evidence_hash was NOT NULL, BUT NOT UNIQUE — it was
-- possible to create a DUPLICATE CV event from the same piece of evidence (photo).
CREATE UNIQUE INDEX IF NOT EXISTS idx_cvevent_evidence_hash
    ON CVDetectionEvent(evidence_hash);

-- --- Missing indexes (based on actual repository query patterns) ---

-- `purge_passes_before()` (retention): `WHERE ts < ?` — NEITHER of the
-- existing `idx_vehiclepass_plate_ts`/`idx_vehiclepass_radar_ts` composite
-- indexes uses `ts` as the LEADING column, so this query performs a FULL
-- TABLE SCAN.
CREATE INDEX IF NOT EXISTS idx_vehiclepass_ts ON VehiclePass(ts);

-- `purge_avg_speed_before()`: `WHERE created_at < ?` — the leading column
-- of the existing `idx_avgspeedcalc_plate_created` is `plate`.
CREATE INDEX IF NOT EXISTS idx_avgspeedcalc_created_at ON AverageSpeedCalculation(created_at);

-- `delete_stale_pending()`: there was NO index at all on `WHERE ts < ?`
-- (the PK is only `plate`).
CREATE INDEX IF NOT EXISTS idx_pendingcrossing_ts ON PendingCrossingCache(ts);

-- `list_reviewed_events_for_model()`: `WHERE ai_model_id = ? AND status IN
-- (...) ORDER BY detected_at` — the `ai_model_id` FK was not indexed.
CREATE INDEX IF NOT EXISTS idx_cvevent_ai_model_id ON CVDetectionEvent(ai_model_id);

-- The `CVDetectionEvent.violation_id` FK was also not indexed (for
-- back-lookup from an approved event to Violation).
CREATE INDEX IF NOT EXISTS idx_cvevent_violation_id ON CVDetectionEvent(violation_id);
