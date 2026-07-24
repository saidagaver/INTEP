#!/usr/bin/env python3
"""
scripts/seed_demo_data.py — a function that creates sample road/radar/
law/role data, SHARED between main.py AND the tests (DRY, §21 —
previously "hardcoded" into main.py).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from radar_sistemi.app.composition_root import Container
from radar_sistemi.app.config.law_data import SEED_LAW_ARTICLES
from radar_sistemi.app.schemas.dto import RadarRegistrationDTO


def seed_demo_data(container: Container, actor_username: str) -> dict:
    """Returns: {'road_id': int} — useful for subsequent tests/demos."""
    container.authorization_service.seed_defaults()
    for code, article_no, desc, fine, points in SEED_LAW_ARTICLES:
        container.law_service.seed_if_absent(code, article_no, desc, fine, points,
                                               "2020-01-01T00:00:00+04:00")

    road_id = container.road_repository.add_road("Bakı-Şamaxı magistralı")
    radars = [
        ("RADAR-01", 1, 90, "SN-0001"),
        ("RADAR-02", 2, 70, "SN-0002"),
        ("RADAR-03", 3, 90, "SN-0003"),
        ("RADAR-04", 4, 70, "SN-0004"),
        ("RADAR-05", 5, 90, "SN-0005"),
    ]
    for code, seq, limit, serial in radars:
        container.radar_service.register(actor_username, RadarRegistrationDTO(
            radar_code=code, road_id=road_id, sequence_no=seq, speed_limit=limit,
            serial_number=serial,
        ))

    container.road_repository.add_segment("RADAR-01", "RADAR-02", parts=[(5, 30), (7, 60)])
    container.road_repository.add_segment("RADAR-02", "RADAR-03", parts=[(10, 70)])
    container.road_repository.add_segment("RADAR-03", "RADAR-04", parts=[(8, 90)])
    container.road_repository.add_segment("RADAR-04", "RADAR-05", parts=[(10, 70)])
    container.road_repository.add_segment("RADAR-01", "RADAR-05", parts=[(40, 90)])

    return {"road_id": road_id}


if __name__ == "__main__":
    # Staging-readiness pass: force UTF-8 stdout/stderr so Azerbaijani
    # status text doesn't crash with UnicodeEncodeError on a Windows
    # console whose active codepage isn't UTF-8.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    from radar_sistemi.app.composition_root import build_container
    c = build_container()
    c.authorization_service.seed_defaults()  # The Role table must be populated BEFORE Admin.primary_role_name FK
    c.authentication_service.create_admin(None, "elvin.mammadov", "Str0ng!Passw0rd#2026", role="SuperAdmin")
    seed_demo_data(c, "elvin.mammadov")
    print("Demo məlumatları yaradıldı.")
