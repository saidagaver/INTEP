"""tests/concurrency/test_writer_gate.py — regression coverage for a real,
reproduced HIGH-SEVERITY concurrency defect and its root-cause fix
(`Database._writer_gate`, `core/database.py`).

BACKGROUND: under sustained high write concurrency (~60
simultaneous writers), nothing previously bounded how many threads could
reach `BEGIN IMMEDIATE` at once. Deep tracing proved connection ownership
and `_active_conn` ContextVar propagation were always correct — the actual
mechanism was dozens of threads racing SQLite's single-writer lock
simultaneously, causing severe GIL/OS-scheduling stalls for whichever
thread held the lock; during that stall, SQLite's own busy/locking
machinery could close the connection's transaction out from under it, so
the eventual `COMMIT` failed with "cannot commit - no transaction is
active" — previously either masked by a too-narrow `except` clause, or
(after that was widened) left as a raw, unstructured `sqlite3.Error`
reaching callers.

`test_sustained_high_concurrency_writes_succeed_or_fail_cleanly` is the
direct regression test: this exact pattern (verified by hand against the
pre-fix code, see the commit/PR this test ships with) failed on roughly
half of all attempts within 2-5 rounds before the `_writer_gate` fix, and
has run clean across dozens of manual attempts (tens of thousands of
transactions) after it. The remaining tests verify the fix mechanism
itself deterministically (gate bounds concurrency, releases on exception,
times out cleanly, wraps the specific SQLite error into a structured
`TransactionException` instead of leaking it raw).
"""
import asyncio
import dataclasses
import tempfile
import threading
import time
from pathlib import Path

import pytest

from radar_sistemi.app.config.settings import get_settings
from radar_sistemi.app.core.database import Database
from radar_sistemi.app.exceptions import ConnectionPoolExhaustedException, TransactionException


def _fresh_file_db(tmp_path, **overrides):
    db_path = Path(tmp_path) / "writer_gate_test.db"
    settings = dataclasses.replace(get_settings(), db_path=str(db_path), **overrides)
    return Database(settings)


def test_writer_gate_bounds_concurrent_acquirers(tmp_path):
    """Qapının ÖZÜNÜ (bir `threading.BoundedSemaphore` kimi) TƏCRİD OLUNMUŞ
    yoxlayır — SQLite-in ÖZ tək-yazıcı kilidləməsindən (busy_timeout)
    QARIŞDIRMADAN. (İlk versiya bunu `db.transaction()` vasitəsilə, İKİ
    AÇIQ tranzaksiyanı EYNI ANDA saxlamağa çalışaraq yoxlayırdı — bu,
    həmişə SQLite-in ÖZ tək-yazıcı modelinə görə busy_timeout-a qədər
    gözləməyə səbəb olur, qapının ölçüsündən ASILI OLMAYARAQ, ona görə
    YANLIŞ idi; SQLite HEÇ VAXT iki HƏQİQİ yazı tranzaksiyasını EYNİ ANDA
    açıq saxlamağa İCAZƏ VERMİR, qapı nə qədər böyük olsa da.) Bura
    qapının ÖZ məntiqini (2 tutucu dərhal keçir, 3-cü BLOKLANIR, biri
    buraxanda 3-cü DAVAM EDİR) birbaşa sınayır."""
    db = _fresh_file_db(tmp_path, db_max_concurrent_writers=2)
    gate = db._writer_gate
    assert gate is not None

    release_holders = threading.Event()
    third_got_in = threading.Event()
    third_started = threading.Event()

    def holder():
        assert gate.acquire(timeout=5)
        try:
            release_holders.wait(timeout=10)
        finally:
            gate.release()

    def third():
        third_started.set()
        assert gate.acquire(timeout=10)
        third_got_in.set()
        gate.release()

    t1 = threading.Thread(target=holder)
    t2 = threading.Thread(target=holder)
    t1.start()
    t2.start()
    time.sleep(0.2)  # hər ikisinin `acquire()`-i TAMAMLAMASI üçün kifayət vaxt

    t3 = threading.Thread(target=third)
    t3.start()
    assert third_started.wait(timeout=5)
    time.sleep(0.3)
    assert not third_got_in.is_set(), "3-cü axın gözlənilmədən qapıdan keçdi — qapı 2/2 ötürməli DEYİL"

    release_holders.set()
    t1.join(timeout=10)
    t2.join(timeout=10)
    assert third_got_in.wait(timeout=10), "bir tutan buraxandan sonra 3-cü axın DAVAM ETMƏLİ İDİ"
    t3.join(timeout=10)
    db.close()


def test_writer_gate_does_not_prevent_sequential_write_transactions(tmp_path):
    """Sanity: qapı MÖVCUD, `db.transaction()`-a bağlıdır, AMMA normal
    (ardıcıl, konkurrensiyasız) yazıları HEÇ NƏ ilə MƏHDUDLAŞDIRMIR."""
    db = _fresh_file_db(tmp_path, db_max_concurrent_writers=2)
    db.execute("CREATE TABLE T (id INTEGER PRIMARY KEY AUTOINCREMENT, val TEXT)")
    for i in range(10):
        with db.transaction() as conn:
            conn.execute("INSERT INTO T (val) VALUES (?)", (f"v{i}",))
    count = db.execute("SELECT COUNT(*) AS c FROM T").fetchone()["c"]
    assert count == 10
    db.close()


def test_writer_gate_exhaustion_raises_clear_exception_not_a_hang(tmp_path):
    """Qapı tükənəndə (timeout ərzində sərbəst olmasa) proses ƏBƏDİ
    GÖZLƏMİR — aydın `ConnectionPoolExhaustedException` atılır (pool
    tükənməsi ilə EYNİ, artıq tanınan xəta sinfi)."""
    db = _fresh_file_db(tmp_path, db_max_concurrent_writers=1)
    db.execute("CREATE TABLE T (id INTEGER PRIMARY KEY AUTOINCREMENT, val TEXT)")

    holder_in = threading.Event()
    release_holder = threading.Event()

    def hold():
        with db.transaction() as conn:
            conn.execute("INSERT INTO T (val) VALUES ('holder')")
            holder_in.set()
            release_holder.wait(timeout=5)

    t = threading.Thread(target=hold)
    t.start()
    assert holder_in.wait(timeout=5)

    try:
        with pytest.raises(ConnectionPoolExhaustedException):
            with db.transaction(timeout=0.3):
                pass
    finally:
        release_holder.set()
        t.join(timeout=5)
    db.close()


def test_writer_gate_is_released_after_a_failed_transaction(tmp_path):
    """Qapı istisna zamanı DA buraxılmalıdır (leak olmamalıdır) — bir
    transaksiya uğursuz olsa belə, SONRAKI transaksiyalar qapıdan
    keçə bilməlidir."""
    db = _fresh_file_db(tmp_path, db_max_concurrent_writers=1)
    db.execute("CREATE TABLE T (id INTEGER PRIMARY KEY AUTOINCREMENT, val TEXT)")

    with pytest.raises(ValueError):
        with db.transaction() as conn:
            conn.execute("INSERT INTO T (val) VALUES ('a')")
            raise ValueError("qəsdən uğursuzluq")

    # Qapı BURAXILMAYIBSA, bu, timeout ilə asılı qalardı/istisna atardı.
    with db.transaction(timeout=1.0) as conn:
        conn.execute("INSERT INTO T (val) VALUES ('b')")

    rows = db.execute("SELECT val FROM T ORDER BY val").fetchall()
    assert [r["val"] for r in rows] == ["b"]  # 'a' geri qaytarılıb, 'b' commit olunub
    db.close()


def test_commit_failure_raises_structured_transaction_exception(tmp_path):
    """Yük testi ilə TAPILAN dəqiq sənədləşdirilmiş simptomu SÜNI YARADIR:
    `COMMIT`-in ÖZÜ "cannot commit - no transaction is active" atdığı
    halı — çağırana XAM `sqlite3.OperationalError` YOX, struktur
    `TransactionException` çatmalıdır (bax `core/database.py:
    transaction()`-dakı `isinstance(exc, sqlite3.Error) and "no
    transaction is active"` budağı). Pool-a ƏVVƏLCƏDƏN "flaky" bir
    proksi bağlantı YERLƏŞDİRİLİR ki, `db.transaction()` bunu TƏBİİ
    şəkildə (`get_connection()` vasitəsilə) alsın — `core/database.py`-nin
    ÖZ kodu HEÇ DƏYİŞDİRİLMİR/monkeypatch edilmir, YALNIZ pool-dakı
    bağlantı obyekti."""
    import sqlite3

    db = _fresh_file_db(tmp_path, db_pool_size=1)
    db.execute("CREATE TABLE T (id INTEGER PRIMARY KEY AUTOINCREMENT, val TEXT)")

    real_conn = db._pool.get()

    class _FlakyCommitConn:
        def execute(self, sql, *args, **kwargs):
            if sql.strip() == "COMMIT":
                raise sqlite3.OperationalError("cannot commit - no transaction is active")
            return real_conn.execute(sql, *args, **kwargs)

        def __getattr__(self, name):
            return getattr(real_conn, name)

    db._pool.put(_FlakyCommitConn())

    with pytest.raises(TransactionException, match="konkurrensiya"):
        with db.transaction() as conn:
            conn.execute("INSERT INTO T (val) VALUES ('x')")

    db.close()


def test_sustained_high_concurrency_writes_succeed_or_fail_cleanly():
    """ƏSAS REQRESSİYA TESTİ (bax modul şərhi): eyni nümunə — xarici
    avtomatik-commit oxu + `db.transaction()` + daxili nested `db.execute()`
    çağırışları (audit-loglama nümunəsi) + paylaşılan sətir üzərində
    `INSERT OR REPLACE` — `asyncio.to_thread()` vasitəsilə DAVAMLI yüksək
    konkurrensiya altında. DÜZƏLİŞDƏN ƏVVƏL bu, 2-5 dövrədə ~50% ehtimalla
    uğursuz olurdu (əl ilə yoxlanılıb); DÜZƏLİŞDƏN SONRA çoxlu (onlarla)
    əl ilə cəhddə, HƏR BİRİ 20 dövrə x 60 axın olmaqla, SIFIR uğursuzluq
    müşahidə edilib. Burada CI sürəti üçün DAHA KİÇİK (8 dövrə x 40 axın)
    işə salınır — güclü, sürətli reqressiya siqnalı, hər dəfə bütün
    tarixi miqyası TƏKRARLAMADAN."""

    async def _run():
        work_dir = Path(tempfile.mkdtemp())
        db_path = work_dir / "stress.db"
        settings = dataclasses.replace(get_settings(), db_path=str(db_path), db_pool_size=20)
        db = Database(settings)
        db.execute("CREATE TABLE T (id INTEGER PRIMARY KEY AUTOINCREMENT, val TEXT)")
        db.execute("CREATE TABLE Audit (id INTEGER PRIMARY KEY AUTOINCREMENT, note TEXT)")
        db.execute("CREATE TABLE Pending (plate TEXT PRIMARY KEY, val TEXT)")
        db.execute("INSERT INTO Pending (plate, val) VALUES ('shared', 'x')")

        failures = []

        def do_work(i):
            try:
                db.execute("SELECT val FROM Pending WHERE plate = ?", ("shared",)).fetchone()
                with db.transaction() as conn:
                    conn.execute("INSERT INTO T (val) VALUES (?)", (f"v{i}",))
                    for j in range(3):
                        db.execute("INSERT INTO Audit (note) VALUES (?)", (f"note-{i}-{j}",))
                    db.execute("SELECT COUNT(*) AS c FROM T").fetchone()
                    conn.execute("INSERT OR REPLACE INTO Pending (plate, val) VALUES ('shared', ?)", (f"v{i}",))
                    db.execute("SELECT val FROM Pending WHERE plate = ?", ("shared",)).fetchone()
                return True
            except Exception as exc:  # pragma: no cover - only on genuine regression
                failures.append((i, exc))
                return False

        num_rounds, workers_per_round = 8, 40
        for round_num in range(num_rounds):
            await asyncio.gather(
                *[asyncio.to_thread(do_work, f"{round_num}.{j}") for j in range(workers_per_round)]
            )

        row_count = db.execute("SELECT COUNT(*) AS c FROM T").fetchone()["c"]
        db.close()
        return failures, row_count, num_rounds * workers_per_round

    failures, row_count, expected_rows = asyncio.run(_run())

    assert failures == [], (
        f"{len(failures)} sorğu uğursuz oldu yüksək konkurrensiya altında (regressiya!): {failures[:3]}"
    )
    assert row_count == expected_rows  # HEÇ BİR yazı itməyib/dublikatlaşmayıb
