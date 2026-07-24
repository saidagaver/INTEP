"""tests/concurrency/test_database_locking.py — `Database`-in kilid/thread-
təhlükəsizlik davranışı (deadlock qarşısının alınması, `:memory:` paylaşılan
bağlantının konkurrensiya altında SIRAYLA icra edilməsi, pool/lock timeout).
Transaksiya SEMANTİKASI (commit/rollback/SAVEPOINT DÜZGÜNLÜYÜ, tək axında)
`tests/integration/core/test_database.py`-dədir — bura YALNIZ birdən çox
axının/kilidin İŞTİRAK ETDİYİ davranış aiddir."""
import threading
import time

import pytest


def _fresh_memory_db():
    import dataclasses
    from radar_sistemi.app.config.settings import get_settings
    from radar_sistemi.app.core.database import Database
    settings = dataclasses.replace(get_settings(), db_path=":memory:")
    return Database(settings)


def test_nested_get_connection_calls_do_not_deadlock():
    """Phase 2G: `self._lock`-un tətbiqi zamanı aşkarlanan REGRESSİYA (bu
    testin YAZILMASI zamanı tapılıb və DÜZƏLDİLİB) — bir servis
    `with db.get_connection() as conn:` açıb bu bloqun İÇİNDƏ (məs. başqa
    bir repository metodu vasitəsilə) YENİDƏN `db.execute()` çağırarsa,
    NESTED çağırış kilidi YENİDƏN almağa CƏHD ETMƏMƏLİDİR (əks halda
    `threading.Lock` reentrant olmadığından DEADLOCK yaranar). Bu, məhz
    `DataGovernanceService.run_quality_checks()`-in real istifadə nümunəsidir."""
    db = _fresh_memory_db()
    db.execute("CREATE TABLE T (id INTEGER PRIMARY KEY, val TEXT)")

    with db.get_connection() as outer_conn:
        outer_conn.execute("INSERT INTO T (val) VALUES ('a')")
        # NESTED çağırış — YENİ bir get_connection()/execute() undertakes,
        # XARİCİ blokun İÇİNDƏ ikən. Bu, ƏVVƏLKİ (səhv) tətbiqdə ƏBƏDİ
        # gözləmə (deadlock) yaradırdı.
        db.execute("INSERT INTO T (val) VALUES ('b')")

    rows = db.execute("SELECT val FROM T ORDER BY val").fetchall()
    assert [r["val"] for r in rows] == ["a", "b"]


def test_memory_get_connection_lock_acquisition_has_timeout():
    """Phase 1 audit tapıntısı: `:memory:` budağı ƏVVƏLLƏR `self._lock`-u
    `timeout` parametrini NƏZƏRƏ ALMADAN (`with self._lock:`) alırdı — kilid
    sərbəst olmasa sonsuz gözləyə bilərdi. İndi `timeout` hörmət edilir və
    kilid tutulmazsa `ConnectionPoolExhaustedException` atılır."""
    from radar_sistemi.app.exceptions import ConnectionPoolExhaustedException

    db = _fresh_memory_db()
    db._lock.acquire()  # kilidi kənardan, əl ilə tutub sərbəst BURAXMIRIQ
    try:
        with pytest.raises(ConnectionPoolExhaustedException):
            with db.get_connection(timeout=0.2):
                pass
    finally:
        db._lock.release()


def test_shared_memory_connection_serializes_concurrent_threads():
    """Phase 2G: `self._lock` ƏVVƏLLƏR yaradılıb amma İSTİFADƏ OLUNMURDU —
    `:memory:` rejimində TƏK paylaşılan bağlantıya çoxlu axından PARALEL
    `execute()` çağırışları NƏZƏRİ olaraq kursor/əməliyyat qarışmasına səbəb
    ola bilərdi. Bu test, kilidin HƏQİQƏTƏN əməliyyatları SIRAYLA
    (interleave OLMADAN) apardığını yoxlayır: hər axın öz INSERT-ini
    TAMAMİLƏ bitirmədən digər axının INSERT-i BAŞLAYA BİLMƏZ."""
    db = _fresh_memory_db()
    db.execute("CREATE TABLE T2 (id INTEGER PRIMARY KEY, thread_name TEXT, step TEXT)")

    events: list = []
    barrier = threading.Barrier(2)

    def worker(name: str):
        barrier.wait()  # hər iki axın EYNİ ANDA başlasın ki, yarış REAL olsun
        with db.get_connection() as conn:
            events.append((name, "start"))
            conn.execute("INSERT INTO T2 (thread_name, step) VALUES (?, 'first')", (name,))
            time.sleep(0.05)  # kilid TUTULARKƏN digər axının GİRMƏYƏ CƏHD etməsi üçün kifayət vaxt
            conn.execute("INSERT INTO T2 (thread_name, step) VALUES (?, 'second')", (name,))
            events.append((name, "end"))

    t1 = threading.Thread(target=worker, args=("t1",))
    t2 = threading.Thread(target=worker, args=("t2",))
    t1.start()
    t2.start()
    t1.join(timeout=5)
    t2.join(timeout=5)
    assert not t1.is_alive() and not t2.is_alive()  # heç bir axın asılı QALMAYIB (deadlock yoxdur)

    # Kilid DÜZGÜN işləyirsə: bir axının "start" və "end" hadisələri ARASINDA
    # DİGƏR axının "start" hadisəsi OLA BİLMƏZ (tam sıralı icra).
    for i in range(0, len(events), 2):
        assert events[i][0] == events[i + 1][0], (
            f"Axınlar QARIŞIB (interleave olub) — kilid gözlənildiyi kimi işləmir: {events}"
        )

    rows = db.execute("SELECT COUNT(*) AS c FROM T2").fetchall()
    assert rows[0]["c"] == 4
