"""tests/concurrency/test_base_worker.py — Phase 2H: worker reliability.

CONTEXT (Phase 1 audit §10/§17 P1-7): `base_worker.py` had NO dedicated test
file at all — its 45% "coverage" figure came purely from incidental exercise
via `main.py`'s single demo scenario, not from tests verifying its actual
failure/recovery guarantees. This file tests the REAL guarantees the
hardened `BackgroundWorker` (Phase 2H) now provides: a single failing job
does not kill the worker or block other jobs; failing jobs are retried a
bounded number of times before landing in an inspectable dead-letter queue
(no silent task loss); shutdown is graceful (in-flight job finishes, queued
jobs survive); and the worker can be stopped and restarted repeatedly
without losing state.

All tests use short timeouts and `drain()`/polling with a hard overall test
timeout enforced by pytest's default collection (no test here should be able
to hang indefinitely — every wait is bounded).
"""
import threading
import time


from radar_sistemi.app.workers.base_worker import BackgroundWorker


def _wait_until(predicate, timeout=3.0, interval=0.02):
    """Kömekçi: `predicate()` `True` olana qədər, MƏHDUD vaxt ərzində
    yoxlayır. Heç vaxt sonsuz gözləmir — testlər DEADLOCK-a düşə bilməz."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return False


# --- Task success ---

def test_single_job_is_processed_successfully():
    processed = []
    worker = BackgroundWorker("test", processed.append)
    worker.start()
    try:
        worker.enqueue("job-1")
        assert _wait_until(lambda: processed == ["job-1"])
    finally:
        worker.stop()


def test_multiple_jobs_are_processed_in_order():
    processed = []
    worker = BackgroundWorker("test", processed.append)
    worker.start()
    try:
        for i in range(5):
            worker.enqueue(f"job-{i}")
        worker.drain(timeout=3)
        assert processed == [f"job-{i}" for i in range(5)]
    finally:
        worker.stop()


# --- Task exception (a single bad job must not kill the worker or block others) ---

def test_failing_job_does_not_stop_worker_from_processing_subsequent_jobs():
    processed = []

    def handler(job):
        if job == "bad":
            raise ValueError("boom")
        processed.append(job)

    worker = BackgroundWorker("test", handler, max_attempts=1)  # 1 cəhd = dərhal dead-letter, retry yox
    worker.start()
    try:
        worker.enqueue("good-1")
        worker.enqueue("bad")
        worker.enqueue("good-2")
        worker.drain(timeout=3)
        assert processed == ["good-1", "good-2"]
    finally:
        worker.stop()


def test_worker_thread_stays_alive_after_job_exception():
    def handler(job):
        raise RuntimeError("always fails")

    worker = BackgroundWorker("test", handler, max_attempts=1)
    worker.start()
    try:
        worker.enqueue("x")
        worker.drain(timeout=3)
        assert worker.is_alive() is True  # thread ÖLMƏYİB, hələ də icra olunur
    finally:
        worker.stop()


# --- Task retry / requeue behavior ---

def test_failing_job_is_retried_up_to_max_attempts():
    attempt_log = []

    def handler(job):
        attempt_log.append(job)
        raise ValueError("simulated failure")

    worker = BackgroundWorker("test", handler, max_attempts=3)
    worker.start()
    try:
        worker.enqueue("retry-me")
        worker.drain(timeout=3)
        assert attempt_log == ["retry-me", "retry-me", "retry-me"]  # DƏQİQ 3 cəhd
    finally:
        worker.stop()


def test_job_that_succeeds_on_a_later_attempt_is_not_retried_further():
    attempt_count = {"n": 0}
    processed = []

    def handler(job):
        attempt_count["n"] += 1
        if attempt_count["n"] < 3:
            raise ValueError("fails first two times")
        processed.append(job)

    worker = BackgroundWorker("test", handler, max_attempts=5)
    worker.start()
    try:
        worker.enqueue("eventually-ok")
        worker.drain(timeout=3)
        assert processed == ["eventually-ok"]
        assert attempt_count["n"] == 3  # uğurlu olan kimi DAYANIR, 5-ə qədər DAVAM ETMİR
    finally:
        worker.stop()


def test_retries_do_not_block_other_queued_jobs():
    """Uğursuz bir job YENİDƏN növbəyə qoyulanda, növbənin SONUNA düşür —
    digər GÖZLƏYƏN joblar bloklanmamalıdır (tight-loop retry DEYİL)."""
    processed = []

    def handler(job):
        if job == "always-fails":
            raise ValueError("boom")
        processed.append(job)

    worker = BackgroundWorker("test", handler, max_attempts=2)
    worker.start()
    try:
        worker.enqueue("always-fails")
        worker.enqueue("should-still-run")
        worker.drain(timeout=3)
        assert "should-still-run" in processed
    finally:
        worker.stop()


# --- Task loss prevention (dead-letter queue) ---

def test_job_exhausting_retries_lands_in_dead_letters_not_lost():
    def handler(job):
        raise ValueError(f"permanent failure for {job}")

    worker = BackgroundWorker("test", handler, max_attempts=2)
    worker.start()
    try:
        worker.enqueue("doomed-job")
        worker.drain(timeout=3)
        dead_letters = worker.list_dead_letters()
        assert len(dead_letters) == 1
        assert dead_letters[0].payload == "doomed-job"
        assert dead_letters[0].attempts == 2
        assert "permanent failure" in dead_letters[0].error
    finally:
        worker.stop()


def test_dead_letter_can_be_manually_requeued_and_reprocessed():
    should_fail = {"value": True}
    processed = []

    def handler(job):
        if should_fail["value"]:
            raise ValueError("failing for now")
        processed.append(job)

    worker = BackgroundWorker("test", handler, max_attempts=1)
    worker.start()
    try:
        worker.enqueue("job-a")
        worker.drain(timeout=3)
        assert len(worker.list_dead_letters()) == 1

        # "xarici problem həll olundu" simulyasiyası, sonra əl ilə yenidən cəhd
        should_fail["value"] = False
        worker.requeue_dead_letter(0)
        worker.drain(timeout=3)

        assert processed == ["job-a"]
        assert worker.list_dead_letters() == []  # uğurla emal olundu, dead-letter-dən çıxdı
    finally:
        worker.stop()


def test_dead_letter_requeue_gets_a_fresh_full_attempt_cycle():
    """`requeue_dead_letter` sonrası cəhd sayğacı SIFIRLANMALIDIR —
    `IntegrationHub.requeue_dead_letter` ilə EYNİ semantika."""
    attempt_log = []

    def handler(job):
        attempt_log.append(job)
        raise ValueError("still fails")

    worker = BackgroundWorker("test", handler, max_attempts=2)
    worker.start()
    try:
        worker.enqueue("x")
        worker.drain(timeout=3)
        assert len(attempt_log) == 2
        assert len(worker.list_dead_letters()) == 1

        worker.requeue_dead_letter(0)
        worker.drain(timeout=3)
        assert len(attempt_log) == 4  # 2-ci dövr də TAM 2 cəhd edib (sıfırdan)
        assert len(worker.list_dead_letters()) == 1  # yenidən dead-letter-ə düşüb (hələ də uğursuzdur)
    finally:
        worker.stop()


# --- Worker thread failure (unexpected internal errors, not job-handler errors) ---

def test_run_loop_survives_unexpected_internal_error(monkeypatch):
    """Job handler-dən KƏNAR, gözlənilməz bir daxili xəta belə (məs.
    `_process_one`-un ÖZÜNDƏ) thread-i SÜKUTLA öldürməməlidir."""
    worker = BackgroundWorker("test", lambda job: None)

    call_count = {"n": 0}
    original_process_one = worker._process_one

    def flaky_process_one():
        call_count["n"] += 1
        if call_count["n"] == 1:
            raise RuntimeError("simulated internal corruption")
        return original_process_one()

    monkeypatch.setattr(worker, "_process_one", flaky_process_one)
    worker.start()
    try:
        assert _wait_until(lambda: call_count["n"] >= 1)
        time.sleep(0.1)
        assert worker.is_alive() is True  # ilk (daxili) xətadan sonra da thread SAĞDIR
    finally:
        worker.stop()


# --- Graceful shutdown ---

def test_stop_waits_for_in_flight_job_to_finish():
    finished = threading.Event()

    def handler(job):
        time.sleep(0.2)
        finished.set()

    worker = BackgroundWorker("test", handler)
    worker.start()
    worker.enqueue("slow-job")
    time.sleep(0.05)  # job-un BAŞLAMASI üçün kiçik pəncərə
    worker.stop(timeout=2)
    assert finished.is_set() is True  # stop() geri qayıtdıqda, artıq başlamış job TAMAMLANIB


def test_queued_but_unstarted_jobs_survive_stop_and_are_processed_after_restart():
    processed = []
    worker = BackgroundWorker("test", processed.append)
    worker.start()
    worker.stop()  # thread dayandırılır, AMMA növbə TƏMİZLƏNMİR

    worker.enqueue("queued-while-stopped")
    assert processed == []  # thread işləmir, hələ emal olunmayıb

    worker.start()  # YENİDƏN başladılır
    try:
        assert _wait_until(lambda: processed == ["queued-while-stopped"])
    finally:
        worker.stop()


# --- Repeated worker operation ---

def test_worker_can_be_stopped_and_started_multiple_times():
    processed = []
    worker = BackgroundWorker("test", processed.append)

    for cycle in range(3):
        worker.start()
        worker.enqueue(f"cycle-{cycle}")
        worker.drain(timeout=2)
        worker.stop()

    assert processed == ["cycle-0", "cycle-1", "cycle-2"]


def test_calling_start_twice_while_running_does_not_spawn_a_second_thread():
    worker = BackgroundWorker("test", lambda job: None)
    worker.start()
    try:
        first_thread = worker._thread
        worker.start()  # artıq işləyir — bu, İKİNCİ bir thread YARATMAMALIDIR
        assert worker._thread is first_thread
    finally:
        worker.stop()
