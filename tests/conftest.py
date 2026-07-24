"""
tests/conftest.py — v5 (Mərhələ 2 §20): bütün testlər üçün ORTAQ fixture-lar.

`RADAR_ENV=testing` MÜTLƏQ hər hansı `radar_sistemi.app.config` importundan
ƏVVƏL təyin olunmalıdır (Settings `lru_cache` ilə BİR DƏFƏ qurulur) — ona
görə bu, faylın ƏN YUXARISINDA, hər hansı `radar_sistemi` importundan
ƏVVƏL edilir.

Hər test öz TƏCRİD OLUNMUŞ (`:memory:`) bazasını alır — `Database.__init__`
`:memory:` üçün AYRI bir bağlantı yaratdığından, `build_container()`-in
HƏR çağırışı tam təmiz, digər testlərdən TƏSİRLƏNMƏYƏN bir baza deməkdir.
"""
import os

os.environ.setdefault("RADAR_ENV", "testing")
os.environ.setdefault("RADAR_TOKEN_SIGNING_KEY", "test-signing-key-not-for-production")

import pytest

from radar_sistemi.app.composition_root import build_container


@pytest.fixture
def container():
    """Hər testdə TƏZƏ, təcrid olunmuş (`:memory:`) konteyner.

    Phase 1 audit tapıntısı (bu turun statik-analiz keçidi zamanı
    aşkarlanıb): `Database`-in `:memory:` bağlantısı HEÇ VAXT `.close()`
    edilmirdi — hər test öz bağlantısını yalnız GC-ə (`ResourceWarning:
    unclosed database`) etibar edərək buraxırdı. Funksional səhv DEYİL
    (`:memory:` real OS resursunu uzun müddət tutmur), AMMA təmiz test
    gigiyenası deyil — bura `yield` + `db.close()` əlavə edir."""
    c = build_container()
    yield c
    c.db.close()


@pytest.fixture
def admin_container(container):
    """`container` + artıq yaradılmış/giriş edilmiş SuperAdmin sessiyası.
    Bu, HƏQİQİ bootstrap yaradılışıdır (`actor_username=None`) — konteynerdə
    hələ HEÇ BİR admin yoxdur, ona görə `create_admin` bunu icazəsiz qəbul
    edir (bax `AuthenticationService.create_admin` bootstrap məntiqi)."""
    container.authorization_service.seed_defaults()
    container.authentication_service.create_admin(
        None, "test.superadmin", "Str0ng!Passw0rd#2026", role="SuperAdmin"
    )
    return container
