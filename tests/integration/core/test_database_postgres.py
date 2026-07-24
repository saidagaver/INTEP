"""tests/integration/core/test_database_postgres.py — `PostgresDatabase`-in ÖZ
DAXİLİ MƏNTİQİNİN (pool idarəetməsi, contextvar-scoping, tranzaksiya
sıralaması, `?`->`%s` parametr çevrilməsi) vahid (unit) testləri.

DÜRÜSTLÜK BƏYANATI (bax `core/database_postgres.py` modul şərhi): bu
testlər HƏQİQİ bir PostgreSQL bağlantısı İSTİFADƏ ETMİR (sandbox-da yoxdur)
— `psycopg2.pool.ThreadedConnectionPool`-u SAXTA (fake) bir pool/connection
ilə ƏVƏZ EDİR ki, adapterin ÖZ Python məntiqi (nə vaxt commit/rollback
çağırdığı, contextvar-ın necə işlədiyi) YOXLANILA bilsin. Bu, REAL Postgres
protokol davranışının (kilidləmə, MVCC və s.) YOXLANMASI DEYİL — yalnız bu
sinifin YAZILMIŞ məntiqinin özü doğrudur."""
import pytest

pytest.importorskip("psycopg2")
import psycopg2.pool  # noqa: E402

from radar_sistemi.app.core.database_postgres import (  # noqa: E402
    PostgresDatabase,
    _maybe_append_returning_id,
    _translate_placeholders,
)
from radar_sistemi.app.exceptions import ConnectionPoolExhaustedException  # noqa: E402


class _FakeCursor:
    """Real psycopg2 kursorlarının `Database.execute()`-in (final closure
    pass) YENİ materiallaşdırma məntiqinin ehtiyac duyduğu hissəsini
    (`.description`/`.fetchall()`/`.rowcount`) təqlid edir — bax
    `PostgresDatabase.execute()`-in öz şərhi."""
    def __init__(self, conn):
        self.conn = conn
        self.description = None
        self.rowcount = -1

    def execute(self, sql, params):
        self.conn.executed.append((sql, params))
        if sql.strip().upper().startswith("SELECT"):
            self.description = (("col",),)  # boş-olmayan -> fetchall() çağırılacaq
        else:
            self.description = None
            self.rowcount = 1

    def fetchone(self):
        return None

    def fetchall(self):
        return []


class _FakeConnection:
    def __init__(self):
        self.commits = 0
        self.rollbacks = 0
        self.executed = []

    def cursor(self):
        return _FakeCursor(self)

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


class _FakePool:
    def __init__(self, *args, **kwargs):
        self.issued = []
        self.returned = []
        self.init_args = args
        self.init_kwargs = kwargs

    def getconn(self):
        conn = _FakeConnection()
        self.issued.append(conn)
        return conn

    def putconn(self, conn):
        self.returned.append(conn)

    def closeall(self):
        pass


class _ExhaustedPool(_FakePool):
    def getconn(self):
        raise psycopg2.pool.PoolError("pool exhausted (fake)")


@pytest.fixture
def fake_db(monkeypatch):
    monkeypatch.setattr(psycopg2.pool, "ThreadedConnectionPool", _FakePool)
    return PostgresDatabase(dsn="postgresql://fake/fake")


def test_connect_timeout_is_passed_to_psycopg2_as_an_integer(monkeypatch):
    """Real-Postgres integration validation pass: libpq's `connect_timeout`
    connection option MUST be a whole number of seconds — passing the
    float default (`10.0`) unchanged fails immediately at connection time
    with `psycopg2.OperationalError: invalid integer value "10.0" for
    connection option "connect_timeout"`. The fake pool used by every
    other test in this file never invokes real psycopg2 connection logic,
    so it could not have caught this — this test asserts the exact type
    passed to the (fake, but kwarg-capturing) pool constructor instead."""
    monkeypatch.setattr(psycopg2.pool, "ThreadedConnectionPool", _FakePool)
    db = PostgresDatabase(dsn="postgresql://fake/fake", connect_timeout=10.0)
    assert db._pool.init_kwargs["connect_timeout"] == 10
    assert isinstance(db._pool.init_kwargs["connect_timeout"], int)


# --- `_maybe_append_returning_id()` (real-Postgres integration validation
# pass — fixes `cur.lastrowid` always being `None` against Postgres) ---

def test_returning_id_appended_to_plain_insert_into_id_keyed_table():
    assert _maybe_append_returning_id("INSERT INTO Road (name) VALUES (%s)") == \
        "INSERT INTO Road (name) VALUES (%s) RETURNING id"


def test_returning_id_not_appended_to_natural_key_table():
    """`Radar`-ın PK-si `radar_code`-dur (BIGSERIAL `id` YOXDUR) —
    `RETURNING id` əlavə edilsə "column id does not exist" xətası atardı."""
    assert _maybe_append_returning_id("INSERT INTO Radar (radar_code) VALUES (%s)") == \
        "INSERT INTO Radar (radar_code) VALUES (%s)"


def test_returning_id_not_appended_when_already_present():
    sql = "INSERT INTO Road (name) VALUES (%s) RETURNING id, name"
    assert _maybe_append_returning_id(sql) == sql


def test_returning_id_not_appended_to_select_update_delete():
    for sql in ("SELECT * FROM Road", "UPDATE Road SET name = %s", "DELETE FROM Road"):
        assert _maybe_append_returning_id(sql) == sql


class _FakeCursorWithReturning(_FakeCursor):
    """`_FakeCursor` heç vaxt real sətir qaytarmır (`fetchone()` HƏMİŞƏ
    `None`) — bu, `RETURNING id`-nin faktiki DƏYƏRİ necə ötürdüyünü sınamaq
    üçün kifayət deyil. Bu alt-sinif `RETURNING` olan ifadələr üçün sintetik
    bir `{"id": ...}` sətri qaytarır (real `RealDictCursor`-un
    davranışının minimal təqlidi)."""
    NEXT_ID = 42

    def execute(self, sql, params):
        super().execute(sql, params)
        if "RETURNING" in sql.upper():
            self.description = (("id",),)

    def fetchone(self):
        if self.description == (("id",),):
            return {"id": self.NEXT_ID}
        return None

    def fetchall(self):
        if self.description == (("id",),):
            return [{"id": self.NEXT_ID}]
        return []


def test_lastrowid_is_populated_via_returning_id_through_connection_adapter(fake_db, monkeypatch):
    """`_PgConnectionAdapter.execute()` (transaction()-daxili yol) — `cur.
    lastrowid` artıq SQLite-la EYNİ işləməlidir."""
    monkeypatch.setattr(_FakeConnection, "cursor", lambda self: _FakeCursorWithReturning(self))
    with fake_db.transaction() as conn:
        cur = conn.execute("INSERT INTO Road (name) VALUES (?)", ("Test Road",))
        assert cur.lastrowid == _FakeCursorWithReturning.NEXT_ID


def test_lastrowid_is_populated_via_returning_id_through_standalone_execute(fake_db, monkeypatch):
    """`PostgresDatabase.execute()` (avtomatik-commit, transaction() XARİCİ yol)."""
    monkeypatch.setattr(_FakeConnection, "cursor", lambda self: _FakeCursorWithReturning(self))
    cur = fake_db.execute("INSERT INTO Road (name) VALUES (?)", ("Test Road",))
    assert cur.lastrowid == _FakeCursorWithReturning.NEXT_ID
    assert cur.fetchall() == []  # sintetik RETURNING sətri `rows`-a SIZMIR


def test_translate_placeholders_converts_question_marks_to_percent_s():
    assert _translate_placeholders("SELECT * FROM t WHERE a = ? AND b = ?") == \
        "SELECT * FROM t WHERE a = %s AND b = %s"


def test_translate_placeholders_ignores_question_marks_inside_string_literals():
    sql = "SELECT * FROM t WHERE note = 'is this ok?' AND id = ?"
    assert _translate_placeholders(sql) == "SELECT * FROM t WHERE note = 'is this ok?' AND id = %s"


def test_execute_commits_a_standalone_statement(fake_db):
    fake_db.execute("INSERT INTO t (a) VALUES (?)", (1,))
    conn = fake_db._pool.issued[0]
    assert conn.commits == 1
    assert conn.rollbacks == 0
    # Real-Postgres integration validation pass: `RETURNING id` is now
    # transparently appended to plain INSERTs (see
    # `_maybe_append_returning_id()`) so `cur.lastrowid` works against real
    # Postgres — table "t" is not in `_TABLES_WITHOUT_SERIAL_ID_PK`, so it
    # qualifies, and this is the real SQL now sent to the driver.
    assert conn.executed == [("INSERT INTO t (a) VALUES (%s) RETURNING id", (1,))]


def test_execute_rolls_back_on_driver_error(fake_db, monkeypatch):
    def _raise(*a, **kw):
        raise psycopg2.Error("simulated driver error")
    monkeypatch.setattr(_FakeCursor, "execute", _raise)
    from radar_sistemi.app.exceptions import TransactionException
    with pytest.raises(TransactionException):
        fake_db.execute("INSERT INTO t (a) VALUES (?)", (1,))
    conn = fake_db._pool.issued[0]
    assert conn.rollbacks >= 1
    assert conn.commits == 0


def test_transaction_commits_once_for_multiple_nested_execute_calls(fake_db):
    """Unit of Work: `transaction()` bloku daxilindəki `execute()` çağırışları
    ÖZLƏRİ commit ETMƏMƏLİDİR — YALNIZ xarici `transaction()` bloku bitəndə
    TƏK dəfə commit olunmalıdır (`database.py`-dəki SQLite versiyası ilə EYNİ
    Unit of Work semantikası)."""
    with fake_db.transaction() as conn:
        fake_db.execute("INSERT INTO t (a) VALUES (?)", (1,))
        fake_db.execute("INSERT INTO t (a) VALUES (?)", (2,))
    assert conn.commits == 1  # DÜZGÜN: iki execute() DEYİL, xarici transaction() commit edir
    assert conn.rollbacks == 0


def test_transaction_rolls_back_on_exception(fake_db):
    class _Boom(Exception):
        pass

    with pytest.raises(_Boom):
        with fake_db.transaction() as conn:
            fake_db.execute("INSERT INTO t (a) VALUES (?)", (1,))
            raise _Boom()
    # QEYD: həm `transaction()`-un, həm də (bax `get_connection()`) daxili
    # `except` sipərinin ÖZ rollback() çağırışı ola bilər — bu, real
    # Postgres-də ZƏRƏRSİZ (idempotent) təkrar-rollback-dır, DƏQİQ SAYI
    # DEYİL, YALNIZ "ən azı bir rollback baş verdi" yoxlanılır.
    assert conn.rollbacks >= 1
    assert conn.commits == 0


def test_nested_transaction_call_reuses_the_same_connection(fake_db):
    with fake_db.transaction() as outer_conn:
        with fake_db.transaction() as inner_conn:
            assert inner_conn is outer_conn  # yeni BEGIN AÇILMIR, EYNİ bağlantı paylaşılır


def test_nested_transaction_issues_real_savepoint_and_rolls_back_on_inner_error(fake_db):
    """Production-hardening pass (Phase 6): nested `transaction()` ARTIQ
    real SAVEPOINT əmrləri göndərir — daxili blok istisna atarsa `ROLLBACK
    TO SAVEPOINT` + `RELEASE SAVEPOINT` icra olunmalıdır (SQLite adapterinin
    EYNİ davranışı ilə paralel, bax `tests/integration/core/test_database.py`)."""
    class _Boom(Exception):
        pass

    with fake_db.transaction() as outer_conn:
        with pytest.raises(_Boom):
            with fake_db.transaction() as inner_conn:
                assert inner_conn is outer_conn
                raise _Boom()

    executed_sql = [sql for sql, _params in outer_conn.executed]
    assert any(s.startswith("SAVEPOINT ") for s in executed_sql)
    assert any(s.startswith("ROLLBACK TO SAVEPOINT ") for s in executed_sql)
    assert any(s.startswith("RELEASE SAVEPOINT ") for s in executed_sql)


def test_connection_is_returned_to_pool_after_transaction(fake_db):
    """`conn` (staging-readiness pass) artıq `_PgConnectionAdapter`-dır
    (bax `database_postgres.py` modul şərhi — `conn.execute(...)`-un HƏR
    İKİ backend üçün işləməsi ÜÇÜN) — pool-a QAYIDAN isə HƏMİŞƏ XAM
    (real) bağlantı obyektidir, ona görə burada `_pool.issued[0]`
    (real bağlantı) yoxlanılır, sarılmış `conn` DEYİL."""
    with fake_db.transaction() as conn:
        assert hasattr(conn, "execute")  # sarma (wrapper) həqiqətən `.execute()` təmin edir
    assert fake_db._pool.issued[0] in fake_db._pool.returned


def test_transaction_yielded_connection_supports_execute_like_sqlite(fake_db):
    """CRITICAL parity baqının reqressiya testi (staging-readiness pass,
    tapılıb bu turda düzəldilib): xam `psycopg2` bağlantısının HEÇ bir
    `.execute()` metodu YOXDUR (yalnız `.cursor()`) — AMMA repository qatı
    BÜTÜN kod bazasında `conn.execute(sql, params)`-i HƏR İKİ backend üçün
    EYNİ şəkildə çağırır (bax `TrafficProcessingService`-in `conn`-u NESTED
    repository çağırışlarına birbaşa ötürməsi). Bu test `db.transaction()`-
    un yield etdiyi obyektin HƏQİQƏTƏN `.execute()`-ə cavab verdiyini —
    HƏM ən xarici, HƏM DƏ nested (SAVEPOINT) budaqda — sübut edir. Bu
    fix-dən ƏVVƏL bu, `AttributeError: 'connection' object has no
    attribute 'execute'` ilə UĞURSUZ olardı."""
    with fake_db.transaction() as outer_conn:
        outer_conn.execute("INSERT INTO t (a) VALUES (?)", (1,))
        with fake_db.transaction() as inner_conn:
            assert inner_conn is outer_conn  # eyni sarılmış bağlantı paylaşılır
            inner_conn.execute("INSERT INTO t (a) VALUES (?)", (2,))

    conn = fake_db._pool.issued[0]
    executed_sql = [sql for sql, _params in conn.executed]
    # bax test_execute_commits_a_standalone_statement-dəki eyni izahat:
    # `RETURNING id` indi transparent əlavə olunur.
    assert "INSERT INTO t (a) VALUES (%s) RETURNING id" in executed_sql
    assert conn.commits == 1


def test_pool_exhaustion_raises_structured_exception(monkeypatch):
    monkeypatch.setattr(psycopg2.pool, "ThreadedConnectionPool", _ExhaustedPool)
    db = PostgresDatabase(dsn="postgresql://fake/fake")
    # Real-Postgres integration validation pass: `get_connection()` now
    # retries-with-backoff up to `timeout` seconds (matching the SQLite
    # pool's genuine blocking-wait semantics — bax `_get_pooled_connection`-
    # in öz şərhi) instead of failing on the very first `PoolError`. A
    # short explicit `timeout` keeps this always-exhausted-pool test fast
    # instead of waiting out the default 10s.
    with pytest.raises(ConnectionPoolExhaustedException):
        with db.get_connection(timeout=0.05):
            pass
