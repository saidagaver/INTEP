-- 0007_durable_worker_queue.sql — Phase 1 audit finding: the
-- `BackgroundWorker` (`app/workers/base_worker.py`) queue AND dead-letter
-- list were stored ENTIRELY in in-process memory (`queue.Queue`/Python
-- list) — if the process crashed (or was simply RESTARTED), ALL jobs
-- waiting in the queue AND all dead-letter records were SILENTLY LOST
-- (the Phase 2H "Reliability Hardening" bounded-retry/dead-letter work
-- did NOT SOLVE this — it only improved reliability within a single process lifetime).
--
-- This table gives `BackgroundWorker` OPTIONAL (backward-compatible)
-- SQLite-based durability: if `db`/`job_class` are provided, `enqueue()`
-- also writes EVERY job HERE; when the process RESTARTS, `start()`
-- RECOVERS jobs left INCOMPLETE (`status='PENDING'`), UPDATES `attempts`/
-- `last_error` on failed attempts, and transitions to `status='DEAD_LETTER'` once exhausted.

CREATE TABLE WorkerJob (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    worker_name     TEXT NOT NULL,
    job_type        TEXT NOT NULL,
    payload_json    TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'PENDING',
    attempts        INTEGER NOT NULL DEFAULT 0,
    last_error      TEXT,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL,
    CHECK (status IN ('PENDING', 'DEAD_LETTER')),
    CHECK (attempts >= 0)
);

-- The recovery query in `start()`: `WHERE worker_name = ? AND status = 'PENDING' ORDER BY id`.
CREATE INDEX IF NOT EXISTS idx_workerjob_pending
    ON WorkerJob(worker_name, status, id);
