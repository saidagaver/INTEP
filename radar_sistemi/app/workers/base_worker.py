"""
app/workers/base_worker.py — v5 (Phase 2 §19): Background Worker.

NOTE (scope): there is NO external message queue (Kafka/Redis/Celery) —
this is a lightweight, in-process worker abstraction based on
`queue.Queue` + `threading.Thread`. Purpose: to separate long-running/
potentially delayed tasks (image processing, notification delivery,
cleanup) from the MAIN flow (request/pass processing) — there is no
real distributed queue, it runs within a SINGLE process, but on a
separate thread.

Phase 2H (Worker Reliability Hardening — Phase 1 audit §10/§17 P1-7):
the failure/recovery paths of `base_worker.py` were PREVIOUSLY untested
(45% coverage, only incidental/indirect) and a failed job was SILENTLY
LOST (logged, but never retried, never tracked anywhere). Now:

  - **Bounded retry + dead-letter queue**: the same pattern already
    proven in `IntegrationHub` (see `integrations/integration_hub.py`) —
    a job is retried up to `max_attempts` (default 3) times (re-queued
    so other pending jobs are NOT blocked); if all attempts fail it goes
    into the "dead letter" list and can be tracked/retried via
    `list_dead_letters()`/`requeue_dead_letter()`.
  - **Protecting the run loop ITSELF**: previously only the
    `job_handler(job)` call was protected (try/except) — if an
    unexpected error occurred within the run loop ITSELF (e.g. internal
    state corruption), the THREAD would die SILENTLY and no one would
    know. Now the entire loop body is protected.
  - **`is_alive()`**: for monitoring/health-check purposes, to check
    whether the worker thread is ACTUALLY running.

Phase 1 audit (finding from this round): Phase 2H made the
`queue.Queue`/in-memory dead-letter list reliable within the RUNTIME
LIFETIME of a single process, BUT if the process CRASHED/RESTARTED, ALL
jobs still in the queue AND those already in the dead letter were LOST.
If `db`/`job_class` (optional, backward-compatible) are provided,
`enqueue()` also writes each job to the `WorkerJob` table, `start()`
recovers it, and `list_dead_letters()`/`requeue_dead_letter()` read from
the DB — so no job is silently lost even AFTER a process restart. This
version also adds (exponential) BACKOFF between retries — previously a
failed job was IMMEDIATELY put back at the end of the queue (no backoff).
"""
import json
import queue
import threading
import time
from dataclasses import asdict, dataclass
from typing import Any, Callable, List, Optional, Type

from ..core.db_protocol import DatabaseLike
from ..core.logger import get_logger
from ..core.metrics import worker_dead_letter_gauge, worker_jobs_total

logger = get_logger("workers.base")


def _record_worker_metric(worker_name: str, outcome: str) -> None:
    worker_jobs_total.labels(worker=worker_name, outcome=outcome).inc()


def _set_dead_letter_gauge(worker_name: str, count: int) -> None:
    worker_dead_letter_gauge.labels(worker=worker_name).set(count)


@dataclass
class WorkerDeadLetterItem:
    """Same concept as `IntegrationHub.DeadLetterItem`, for workers (see
    `integrations/integration_hub.py`). `db_id` is only populated if `db`
    is configured (the `WorkerJob.id` in the DB)."""
    payload: Any
    error: str
    attempts: int
    db_id: Optional[int] = None


@dataclass
class _QueuedJob:
    """INTERNAL wrapper for a job placed on the queue — tracks the attempt
    count. The caller (`enqueue()`) is NOT aware of this/does not see it,
    it only passes the raw `payload` — and `job_handler` always receives
    the raw `payload`, never this wrapper. `db_id` is only populated if
    `db` is configured."""
    payload: Any
    attempts: int = 0
    db_id: Optional[int] = None


class BackgroundWorker:
    """`job_handler(job)` processes each item placed on the queue. The
    handler should NOT crash on error — `run()` catches and logs the
    error, RETRIES up to `max_attempts` times, and eventually moves it to
    the dead letter and continues with the NEXT job (a single bad job
    must NEVER take down the entire worker)."""

    def __init__(self, name: str, job_handler: Callable[[Any], None], max_queue_size: int = 1000,
                 max_attempts: int = 3, retry_backoff_base_seconds: float = 0.05,
                 db: Optional[DatabaseLike] = None, job_class: Optional[Type[Any]] = None):
        """`db`/`job_class` are OPTIONAL — if not provided, behavior is
        IDENTICAL to Phase 2H (pure in-memory, backward-compatible). Both
        must be provided TOGETHER: `job_class` (the dataclass type of the
        job payload) is needed to convert the JSON recovered from the DB
        back into an object."""
        if db is not None and job_class is None:
            raise ValueError("`db` verilibsə `job_class` da verilməlidir (DB-dən bərpa üçün payload tipi)")
        self.name = name
        self.job_handler = job_handler
        self.max_attempts = max_attempts
        self.retry_backoff_base_seconds = retry_backoff_base_seconds
        self.db = db
        self.job_class = job_class
        self._queue: "queue.Queue[_QueuedJob]" = queue.Queue(maxsize=max_queue_size)
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._dead_letters: List[WorkerDeadLetterItem] = []
        self._dead_letters_lock = threading.Lock()
        self._recovered = False
        # Phase 1 audit finding (discovered through this implementation's
        # OWN tests): if `enqueue()` is called BEFORE the FIRST `start()`,
        # the job is written BOTH to the DB (status=PENDING) AND directly
        # to the in-memory queue — the recovery in `start()` would then
        # read that SAME row from the DB AGAIN and create a DUPLICATE.
        # This set tracks WHICH `db_id`s are ALREADY in memory so recovery
        # can SKIP them.
        self._known_db_ids: set = set()
        self._known_db_ids_lock = threading.Lock()

    def enqueue(self, job: Any) -> None:
        db_id = None
        if self.db is not None:
            db_id = self._db_insert(job)
            with self._known_db_ids_lock:
                self._known_db_ids.add(db_id)
        self._queue.put(_QueuedJob(payload=job, db_id=db_id))

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        if not self._recovered:
            # ONLY ONCE during this instance's LIFETIME: if `db` is
            # configured, RECOVERS `PENDING` jobs left over from a
            # previous (crashed/restarted) process from the DB into
            # memory. On repeated `start()`/`stop()` cycles (SAME
            # instance, SAME process) recovery is NOT repeated —
            # otherwise jobs already in memory would become DUPLICATES.
            self._recovered = True
            if self.db is not None:
                self._recover_pending_from_db()
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name=f"worker-{self.name}", daemon=True)
        self._thread.start()
        logger.info(f"Worker başladıldı: {self.name}")

    def stop(self, timeout: float = 5.0) -> None:
        """NOTE: waits until the job CURRENTLY EXECUTING (if any)
        COMPLETES — `_stop_event` is only checked at the START of a new
        loop iteration, it does NOT interrupt a `job_handler()` call that
        has already started. Jobs REMAINING in the queue (not yet
        started) are NOT lost — they stay in the queue and continue to
        be processed on the NEXT `start()` call."""
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=timeout)
        logger.info(f"Worker dayandırıldı: {self.name}")

    def is_alive(self) -> bool:
        """For monitoring/health-check: is the worker thread ACTUALLY
        running? (see Phase 1 audit §11 Observability recommendation)."""
        return self._thread is not None and self._thread.is_alive()

    def _run(self) -> None:
        while not self._stop_event.is_set():
            try:
                self._process_one()
            except Exception as exc:  # pragma: no cover - last line of defense for an unexpected INTERNAL error
                # Phase 2H: this is NOT an error raised by `job_handler`
                # ITSELF (that is already caught inside `_process_one()`)
                # — this is an unexpected problem in the loop ITSELF.
                # Previously such an error would SILENTLY KILL the
                # THREAD; now it is logged and the loop CONTINUES.
                logger.exception(f"Worker '{self.name}' run-loop-unda gözlənilməz xəta: {exc}")

    def _process_one(self) -> None:
        try:
            queued_job = self._queue.get(timeout=0.5)
        except queue.Empty:
            return
        try:
            self.job_handler(queued_job.payload)
        except Exception as exc:
            queued_job.attempts += 1
            if queued_job.attempts < self.max_attempts:
                backoff = min(self.retry_backoff_base_seconds * (2 ** (queued_job.attempts - 1)), 2.0)
                logger.warning(
                    f"Worker '{self.name}' job cəhdi {queued_job.attempts}/{self.max_attempts} "
                    f"uğursuz, {backoff:.2f}s sonra YENİDƏN növbəyə qoyulur: {exc}"
                )
                if self.db is not None and queued_job.db_id is not None:
                    self._db_mark_pending(queued_job.db_id, queued_job.attempts, str(exc))
                # Phase 1 audit finding: PREVIOUSLY there was NO delay
                # here — a failed job was IMMEDIATELY placed back at the
                # end of the queue (no backoff). A small/exponential
                # delay occupies this (shared, single-threaded) worker
                # for only a brief moment — OTHER jobs WAITING in the
                # queue are still AHEAD (FIFO) by the time this job
                # reappears.
                time.sleep(backoff)
                self._queue.put(queued_job)  # to the END of the queue
                _record_worker_metric(self.name, "retried")
            else:
                logger.exception(
                    f"Worker '{self.name}' job DEAD-LETTER-ə düşdü "
                    f"({self.max_attempts} cəhddən sonra): {exc}"
                )
                if self.db is not None and queued_job.db_id is not None:
                    self._db_mark_dead_letter(queued_job.db_id, queued_job.attempts, str(exc))
                    self._forget_known_db_id(queued_job.db_id)
                else:
                    with self._dead_letters_lock:
                        self._dead_letters.append(
                            WorkerDeadLetterItem(payload=queued_job.payload, error=str(exc),
                                                  attempts=queued_job.attempts)
                        )
                _record_worker_metric(self.name, "dead_letter")
                _set_dead_letter_gauge(self.name, len(self.list_dead_letters()))
        else:
            if self.db is not None and queued_job.db_id is not None:
                self._db_delete(queued_job.db_id)
                self._forget_known_db_id(queued_job.db_id)
            _record_worker_metric(self.name, "success")
        finally:
            self._queue.task_done()

    def _forget_known_db_id(self, db_id: int) -> None:
        """The job is no longer in the IN-MEMORY queue (it either
        completed successfully or went to the dead letter) — it could
        otherwise reappear in the recovery list (but since it's marked
        `DEAD_LETTER`/deleted in the DB, `_recover_pending_from_db()`
        will NOT load it again), so there is NO NEED to keep tracking
        this id."""
        with self._known_db_ids_lock:
            self._known_db_ids.discard(db_id)

    def list_dead_letters(self) -> List[WorkerDeadLetterItem]:
        """If `db` is configured, reads from the DB (for a CORRECT result
        even AFTER a process restart); otherwise returns the in-memory
        list."""
        if self.db is not None:
            return self._db_list_dead_letters()
        with self._dead_letters_lock:
            return list(self._dead_letters)

    def requeue_dead_letter(self, index: int) -> None:
        """Selects an item from the dead-letter list and returns it to
        the queue, RESETTING its attempt count (SAME semantics as
        `IntegrationHub.requeue_dead_letter` — when an operator has
        RESOLVED the problem and wants to RETRY, a COMPLETELY NEW
        attempt cycle must begin)."""
        if self.db is not None:
            item = self._db_list_dead_letters()[index]
            # `_db_list_dead_letters()` only returns items read from the
            # DB — `WorkerDeadLetterItem.db_id` is ALWAYS populated for
            # these (`Optional` is ONLY for the in-memory, `db=None`
            # mode; see the docstring on `WorkerDeadLetterItem`).
            assert item.db_id is not None
            self._db_mark_pending(item.db_id, attempts=0, last_error=None)
            with self._known_db_ids_lock:
                self._known_db_ids.add(item.db_id)
            self._queue.put(_QueuedJob(payload=item.payload, attempts=0, db_id=item.db_id))
            _set_dead_letter_gauge(self.name, len(self.list_dead_letters()))
            return
        with self._dead_letters_lock:
            item = self._dead_letters.pop(index)
        self._queue.put(_QueuedJob(payload=item.payload, attempts=0))
        _set_dead_letter_gauge(self.name, len(self.list_dead_letters()))

    def drain(self, timeout: float = 5.0) -> None:
        """Waits until ALL jobs in the queue (INCLUDING retries) are
        finished (useful in tests). `queue.Queue.join()`'s
        `unfinished_tasks` counter increases on every `put()` and
        decreases on every `task_done()` — when a job is put back on the
        queue (retry), this CORRECTLY ensures that `drain()` waits until
        the retry ITSELF also finishes."""
        self._queue.join()

    # --- Durability: when `db`/`job_class` are configured ---
    #
    # Type-safety hardening pass: each method narrows `self.db`/
    # `self.job_class` with an `assert` at the top and binds it to a
    # local variable. This is NOT new behavior — all of these methods
    # are already ONLY called from branches where the caller has already
    # checked `self.db is not None` (see `enqueue()`/`start()`/
    # `_process_one()`/`requeue_dead_letter()`/`list_dead_letters()`);
    # `__init__` already requires `db`/`job_class` to be provided
    # TOGETHER. The `assert` simply makes this EXISTING invariant
    # statically VISIBLE.

    def _db_insert(self, job: Any) -> int:
        assert self.db is not None
        from ..utils.datetime_utils import now_azt
        now_iso = now_azt().isoformat()
        cur = self.db.execute(
            """INSERT INTO WorkerJob (worker_name, job_type, payload_json, status, attempts,
                                       created_at, updated_at)
               VALUES (?, ?, ?, 'PENDING', 0, ?, ?)""",
            (self.name, type(job).__name__, json.dumps(asdict(job)), now_iso, now_iso),
        )
        return cur.lastrowid

    def _db_mark_pending(self, db_id: int, attempts: int, last_error: Optional[str]) -> None:
        assert self.db is not None
        from ..utils.datetime_utils import now_azt
        self.db.execute(
            "UPDATE WorkerJob SET status = 'PENDING', attempts = ?, last_error = ?, updated_at = ? WHERE id = ?",
            (attempts, last_error, now_azt().isoformat(), db_id),
        )

    def _db_mark_dead_letter(self, db_id: int, attempts: int, last_error: str) -> None:
        assert self.db is not None
        from ..utils.datetime_utils import now_azt
        self.db.execute(
            "UPDATE WorkerJob SET status = 'DEAD_LETTER', attempts = ?, last_error = ?, "
            "updated_at = ? WHERE id = ?",
            (attempts, last_error, now_azt().isoformat(), db_id),
        )

    def _db_delete(self, db_id: int) -> None:
        assert self.db is not None
        self.db.execute("DELETE FROM WorkerJob WHERE id = ?", (db_id,))

    def _db_list_dead_letters(self) -> List[WorkerDeadLetterItem]:
        assert self.db is not None
        assert self.job_class is not None
        job_class = self.job_class
        rows = self.db.execute(
            "SELECT id, payload_json, attempts, last_error FROM WorkerJob "
            "WHERE worker_name = ? AND status = 'DEAD_LETTER' ORDER BY id",
            (self.name,),
        ).fetchall()
        return [
            WorkerDeadLetterItem(
                payload=job_class(**json.loads(row["payload_json"])),
                error=row["last_error"] or "", attempts=row["attempts"], db_id=row["id"],
            )
            for row in rows
        ]

    def _recover_pending_from_db(self) -> None:
        assert self.db is not None
        assert self.job_class is not None
        job_class = self.job_class
        rows = self.db.execute(
            "SELECT id, payload_json, attempts FROM WorkerJob WHERE worker_name = ? "
            "AND status = 'PENDING' ORDER BY id",
            (self.name,),
        ).fetchall()
        recovered = 0
        for row in rows:
            with self._known_db_ids_lock:
                # Already placed in memory by this instance's OWN
                # `enqueue()` call (see the `_known_db_ids` comment in
                # the constructor) — loading it again would create a
                # DUPLICATE.
                if row["id"] in self._known_db_ids:
                    continue
                self._known_db_ids.add(row["id"])
            payload = job_class(**json.loads(row["payload_json"]))
            self._queue.put(_QueuedJob(payload=payload, attempts=row["attempts"], db_id=row["id"]))
            recovered += 1
        if recovered:
            logger.info(
                f"Worker '{self.name}': {recovered} tamamlanmamış job DB-dən BƏRPA edildi "
                f"(proses restart-ından sonra)"
            )
