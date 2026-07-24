"""tests/concurrency/test_base_worker_durability.py — Phase 1 audit
tapıntısı: `BackgroundWorker`-in növbəsi/dead-letter siyahısı TAMAMİLƏ
prosesdaxili yaddaşda idi — proses çöksə/YENİDƏN başlasa BÜTÜN yarımçıq
işlər SÜKUTLA İTİRİLİRDİ. Bu testlər `db`/`job_class` verildikdə real
davamlılığı (SQLite-də saxlanma) sübut edir — hər test "restart"ı, EYNİ
(paylaşılan) `Database` üzərində YENİ bir `BackgroundWorker` instansı
yaratmaqla simulyasiya edir (əvvəlki instans HEÇ VAXT başladılmır/atılır,
məhz "proses çökdü, job-lar yaddaşda qaldı, DB-də isə qaldı" ssenarisi)."""
import time
from dataclasses import dataclass
from pathlib import Path

import pytest

from radar_sistemi.app.workers.base_worker import BackgroundWorker

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent.parent / "migrations"


def _fresh_db():
    import dataclasses as dc

    from radar_sistemi.app.config.settings import get_settings
    from radar_sistemi.app.core.database import Database
    from radar_sistemi.app.core.migrator import apply_pending_migrations

    settings = dc.replace(get_settings(), db_path=":memory:")
    db = Database(settings)
    apply_pending_migrations(db, MIGRATIONS_DIR)
    return db


@dataclass
class _DurableJob:
    value: str


def _wait_until(predicate, timeout=3.0, interval=0.02):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return False


def test_db_without_job_class_raises_valueerror():
    with pytest.raises(ValueError):
        BackgroundWorker("x", lambda job: None, db=object(), job_class=None)


def test_pending_job_survives_simulated_worker_crash_and_is_recovered():
    db = _fresh_db()

    # "Proses 1": job növbəyə qoyulur, AMMA HEÇ VAXT başladılmır/emal
    # olunmur — sonra atılır (çöküş simulyasiyası). `enqueue()` artıq DB-yə
    # yazıb, ona görə iş İTMİR.
    crashed_worker = BackgroundWorker("durable", lambda job: None, db=db, job_class=_DurableJob)
    crashed_worker.enqueue(_DurableJob(value="a"))

    row = db.execute("SELECT COUNT(*) AS c FROM WorkerJob WHERE worker_name = 'durable'").fetchone()
    assert row["c"] == 1  # DB-də REAL bir sətir var, proses "çökməsindən" ASILI OLMAYARAQ

    # "Proses 2": TAMAMİLƏ YENİ bir BackgroundWorker instansı, EYNİ db/ad —
    # start() ÇAĞIRILANDA yarımçıq qalan job-u DB-dən BƏRPA etməlidir.
    processed = []
    recovered_worker = BackgroundWorker("durable", lambda job: processed.append(job.value),
                                         db=db, job_class=_DurableJob)
    recovered_worker.start()
    try:
        assert _wait_until(lambda: processed == ["a"])
    finally:
        recovered_worker.stop()


def test_successful_job_is_deleted_from_db_not_left_behind():
    db = _fresh_db()
    worker = BackgroundWorker("done-test", lambda job: None, db=db, job_class=_DurableJob)
    worker.start()
    try:
        worker.enqueue(_DurableJob(value="ok"))
        worker.drain(timeout=3)
    finally:
        worker.stop()
    row = db.execute("SELECT COUNT(*) AS c FROM WorkerJob WHERE worker_name = 'done-test'").fetchone()
    assert row["c"] == 0


def test_dead_letter_persists_and_is_requeueable_across_worker_instances():
    db = _fresh_db()

    def always_fails(job):
        raise ValueError("boom")

    worker1 = BackgroundWorker("dl-test", always_fails, db=db, job_class=_DurableJob, max_attempts=1)
    worker1.start()
    try:
        worker1.enqueue(_DurableJob(value="x"))
        worker1.drain(timeout=3)
        assert len(worker1.list_dead_letters()) == 1
    finally:
        worker1.stop()

    # "Restart": YENİ instans, EYNİ db/ad. Dead-letter DB-dən (in-memory
    # siyahıdan YOX, çünki YENİ instansın öz siyahısı boşdur) oxunmalıdır.
    processed = []
    worker2 = BackgroundWorker("dl-test", lambda job: processed.append(job.value),
                                db=db, job_class=_DurableJob)
    dead = worker2.list_dead_letters()
    assert len(dead) == 1
    assert dead[0].payload.value == "x"
    assert dead[0].attempts == 1

    worker2.requeue_dead_letter(0)
    worker2.start()
    try:
        assert _wait_until(lambda: processed == ["x"])
        assert worker2.list_dead_letters() == []
    finally:
        worker2.stop()


def test_restarting_same_instance_does_not_duplicate_already_recovered_jobs():
    """`start()`/`stop()`/`start()` EYNİ instansda — bərpa YALNIZ bir dəfə
    baş verməlidir, əks halda artıq yaddaşdakı job-lar DUBLİKAT olardı."""
    db = _fresh_db()
    processed = []
    worker = BackgroundWorker("no-dup-test", lambda job: processed.append(job.value),
                               db=db, job_class=_DurableJob)
    worker.enqueue(_DurableJob(value="once"))
    worker.start()
    worker.drain(timeout=3)
    worker.stop()
    worker.start()  # eyni instans, ikinci dəfə start
    worker.drain(timeout=3)
    worker.stop()
    assert processed == ["once"]  # YALNIZ BİR DƏFƏ emal olunub


def test_retry_backoff_introduces_a_real_delay_between_attempts():
    """Phase 1 audit tapıntısı: ƏVVƏLLƏR uğursuz job dərhal (backoff
    OLMADAN) növbəyə qaytarılırdı. İndi cəhdlər arasında ölçülə bilən
    gecikmə olmalıdır."""
    timestamps = []

    def handler(job):
        timestamps.append(time.monotonic())
        raise ValueError("fail")

    worker = BackgroundWorker("backoff-test", handler, max_attempts=3, retry_backoff_base_seconds=0.2)
    worker.start()
    try:
        worker.enqueue("x")
        worker.drain(timeout=5)
    finally:
        worker.stop()

    assert len(timestamps) == 3
    gaps = [timestamps[i + 1] - timestamps[i] for i in range(len(timestamps) - 1)]
    assert all(g >= 0.15 for g in gaps), f"backoff gecikməsi gözlənildiyi qədər böyük deyil: {gaps}"
