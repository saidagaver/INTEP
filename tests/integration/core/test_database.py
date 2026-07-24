"""tests/integration/core/test_database.py — Database/QueryBuilder/tranzaksiya
testləri (transaction semantics, rollback correctness, QueryBuilder). Xalis
KONKURRENSIYA (thread/lock/deadlock) testləri `tests/concurrency/
test_database_locking.py`-dədir — bax həmin faylın modul şərhi."""
import sqlite3

import pytest

from radar_sistemi.app.core.database import QueryBuilder


def test_transaction_commits_on_success(container):
    with container.db.transaction() as conn:
        conn.execute("INSERT INTO Road (name, road_code) VALUES (?, ?)", ("Test Road", "ROAD-T1"))
    row = container.db.execute("SELECT name FROM Road WHERE road_code = ?", ("ROAD-T1",)).fetchone()
    assert row["name"] == "Test Road"


def test_nested_transaction_uses_real_savepoint_for_partial_rollback(container):
    """Production-hardening pass (Phase 6): nested `transaction()` ARTIQ
    real SAVEPOINT istifadə edir — daxili blokun istisnası ÇAĞIRAN
    tərəfindən UDULSA belə (yenidən atılmasa), YALNIZ daxili blokun
    yazıları geri qaytarılmalıdır, xarici blokun ƏVVƏLKİ yazıları QALMALIDIR."""
    with container.db.transaction() as conn:
        conn.execute("INSERT INTO Road (name, road_code) VALUES (?, ?)", ("Outer Road", "ROAD-SP1"))
        try:
            with container.db.transaction() as inner_conn:
                assert inner_conn is conn  # eyni bağlantı paylaşılır
                inner_conn.execute("INSERT INTO Road (name, road_code) VALUES (?, ?)", ("Inner Road", "ROAD-SP2"))
                raise ValueError("daxili xəta — çağıran tərəfindən udulacaq")
        except ValueError:
            pass  # BİLƏRƏKDƏN udulur — xarici tranzaksiya davam edir

    outer_row = container.db.execute("SELECT name FROM Road WHERE road_code = ?", ("ROAD-SP1",)).fetchone()
    inner_row = container.db.execute("SELECT name FROM Road WHERE road_code = ?", ("ROAD-SP2",)).fetchone()
    assert outer_row is not None  # xarici yazı QALIB
    assert inner_row is None      # daxili yazı SAVEPOINT-ə geri qaytarılıb


def test_original_exception_survives_when_rollback_itself_fails(container, monkeypatch):
    """Yük testi ilə TAPILAN real baq (bax `core/database.py`-dəki ətraflı
    şərh, `transaction()`/`get_connection()` daxilində): yüksək
    konkurrensiya altında CPython-un sqlite3 modulu bəzən "no transaction is
    active" xətasını `sqlite3.OperationalError`-un ATA sinfi olan
    `sqlite3.DatabaseError` kimi qaytarır. ƏVVƏLLƏR dar `except
    sqlite3.OperationalError:` bunu TUTMURDU — nəticədə ORİJİNAL istisna
    (bura: `ValueError`) ÇAĞIRANA HEÇ VAXT ÇATMIRDI, ƏVƏZİNƏ bu ikinci
    dərəcəli "no transaction active" xətası sızırdı. Bu test ROLLBACK-in
    ÖZÜNÜN uğursuz olduğu vəziyyəti SÜNI YARADIR (real konkurrensiya
    şəraitini hər dəfə yenidən yaratmaq etibarsız olardı) və ORİJİNAL
    istisnanın SAĞ ÇIXDIĞINI təsdiqləyir."""
    real_conn = container.db._shared_conn

    class _FlakyRollbackConn:
        """`sqlite3.Connection` dəyişilməzdir (monkeypatch edilə bilməz) —
        bura nazik bir proksi ilə YALNIZ `ROLLBACK` çağırışını tutur, qalan
        HƏR ŞEYİ real bağlantıya ötürür."""
        def execute(self, sql, *args, **kwargs):
            if sql.strip() == "ROLLBACK":
                raise sqlite3.DatabaseError("cannot rollback - no transaction is active")
            return real_conn.execute(sql, *args, **kwargs)

        def __getattr__(self, name):
            return getattr(real_conn, name)

    monkeypatch.setattr(container.db, "_shared_conn", _FlakyRollbackConn())

    with pytest.raises(ValueError, match="orijinal xəta"):
        with container.db.transaction() as conn:
            conn.execute("INSERT INTO Road (name, road_code) VALUES (?, ?)", ("X", "ROAD-FLAKY"))
            raise ValueError("orijinal xəta")


def test_transaction_rolls_back_on_exception(container):
    container.db.execute("INSERT INTO Road (name, road_code) VALUES (?, ?)", ("A", "ROAD-DUP"))
    try:
        with container.db.transaction() as conn:
            conn.execute("INSERT INTO Road (name, road_code) VALUES (?, ?)", ("B", "ROAD-OTHER"))
            conn.execute("INSERT INTO Road (name, road_code) VALUES (?, ?)", ("C", "ROAD-DUP"))  # UNIQUE toqquşması
    except sqlite3.IntegrityError:
        pass

    other_row = container.db.execute("SELECT name FROM Road WHERE road_code = ?", ("ROAD-OTHER",)).fetchone()
    assert other_row is None  # tranzaksiya daxilindəki HƏR İKİ yazı geri qaytarılıb (ROAD-OTHER da)

    dup_count = container.db.execute(
        "SELECT COUNT(*) AS c FROM Road WHERE road_code = ?", ("ROAD-DUP",)
    ).fetchone()["c"]
    assert dup_count == 1  # yalnız İLK (tranzaksiyadan KƏNAR, artıq commit olunmuş) yazı qalıb


def test_query_builder_uses_prepared_statements():
    sql, params = QueryBuilder("Radar").select("radar_code", "status").where("radar_code = ?", "RADAR-01").build()
    assert "RADAR-01" not in sql  # dəyər sətir birləşdirməsi ilə YERLƏŞDİRİLMİR
    assert "?" in sql
    assert params == ("RADAR-01",)


def test_query_builder_supports_where_in_order_by_and_limit():
    sql, params = (
        QueryBuilder("Radar")
        .where_in("radar_code", ["RADAR-01", "RADAR-02"])
        .order_by("radar_code")
        .limit(5)
        .build()
    )
    assert "IN (?, ?)" in sql
    assert "ORDER BY radar_code" in sql
    assert "LIMIT 5" in sql
    assert params == ("RADAR-01", "RADAR-02")


def test_query_builder_where_in_empty_matches_nothing():
    sql, params = QueryBuilder("Radar").where_in("radar_code", []).build()
    assert "1 = 0" in sql  # boş IN() SÜKUTLA "hər şey uyğun gəlir"-ə DEYİL, "heç nə uyğun gəlmir"-ə düşür
    assert params == ()


def test_active_conn_is_not_shared_across_database_instances():
    """Phase 1 audit tapıntısı: `_active_conn` ƏVVƏLLƏR MODUL-səviyyəli idi —
    bu, İKİ AYRI `Database` instansının `transaction()` çağırışları EYNİ
    axında İÇ-İÇƏ düşərsə, DAXİLİ (`db_b`) çağırışın YANLIŞLIQLA XARİCİ
    (`db_a`) bağlantısını yenidən istifadə etməsinə səbəb olurdu — yəni
    `db_b` üçün nəzərdə tutulan yazılar SÜKUTLA `db_a`-ya düşə bilərdi.
    Bu test HƏR İKİ instansın TAM MÜSTƏQİL qaldığını sübut edir."""
    from tests.concurrency.test_database_locking import _fresh_memory_db

    db_a = _fresh_memory_db()
    db_b = _fresh_memory_db()

    with db_a.transaction() as conn_a:
        with db_b.transaction() as conn_b:
            assert conn_a is not conn_b  # ƏSAS İDDİA: instansların bağlantıları QARIŞMIR
            with db_a.get_connection() as inner_a:
                assert inner_a is conn_a  # db_a-nın öz nested çağırışı ÖZ bağlantısını görür
            with db_b.get_connection() as inner_b:
                assert inner_b is conn_b  # db_b-nin öz nested çağırışı ÖZ bağlantısını görür
