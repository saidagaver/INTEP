"""tests/integration/repositories/test_repositories.py — Repository Pattern testləri."""
import pytest

from radar_sistemi.app.models.entities import RadarEntity, ViolationEntity


def test_road_and_radar_repository(container):
    road_id = container.road_repository.add_road("Test Road")
    assert container.road_repository.get_by_id(road_id).name == "Test Road"

    container.radar_repository.upsert(RadarEntity(radar_code="RADAR-01", road_id=road_id,
                                                     sequence_no=1, speed_limit=90))
    radar = container.radar_repository.get_by_code("RADAR-01")
    assert radar.speed_limit == 90
    assert radar.is_operational is True

    container.radar_repository.update_status("RADAR-01", "OFFLINE")
    assert container.radar_repository.get_by_code("RADAR-01").is_operational is False


def test_road_segment_and_closure(container):
    road_id = container.road_repository.add_road("Test Road")
    for code, seq in [("RADAR-01", 1), ("RADAR-02", 2)]:
        container.radar_repository.upsert(RadarEntity(radar_code=code, road_id=road_id,
                                                         sequence_no=seq, speed_limit=90))
    container.road_repository.add_segment("RADAR-01", "RADAR-02", [(10, 90)])
    assert ("RADAR-01", "RADAR-02") in container.road_repository.list_distinct_pairs()

    assert container.road_repository.is_segment_closed("RADAR-01", "RADAR-02") is False
    closure_id = container.road_repository.add_closure(road_id, "test", "tester",
                                                          radar_from="RADAR-01", radar_to="RADAR-02")
    assert container.road_repository.is_segment_closed("RADAR-01", "RADAR-02") is True
    container.road_repository.reopen_closure(closure_id)
    assert container.road_repository.is_segment_closed("RADAR-01", "RADAR-02") is False


def test_vehicle_repository_registers_owner_history(container):
    vehicle_id = container.vehicle_repository.create(vin="VF1AAAAA000123456", current_plate="77 XY 777")
    container.vehicle_repository.register_owner(vehicle_id, "Owner A")
    container.vehicle_repository.register_owner(vehicle_id, "Owner B")

    current = container.vehicle_repository.get_current_owner(vehicle_id)
    assert current.owner_name == "Owner B"

    history = container.vehicle_repository.get_ownership_history(vehicle_id)
    assert [h.owner_name for h in history] == ["Owner A", "Owner B"]
    assert history[0].active == 0  # köhnə sahib artıq aktiv deyil


def test_violation_repository_lifecycle(container):
    violation_id = container.violation_repository.create(ViolationEntity(
        id=None, plate="77 XY 777", violation_type="instant_speed",
        occurred_at="2026-07-10T09:00:00+04:00", created_at="2026-07-10T09:00:00+04:00",
        fine_amount=50.0, penalty_points=1, status="ACTIVE", hash="h1",
    ))
    assert container.violation_repository.get_by_id(violation_id).status == "ACTIVE"

    container.violation_repository.update_lifecycle(violation_id, status="CANCELLED", cancel_reason="test")
    assert container.violation_repository.get_by_id(violation_id).status == "CANCELLED"

    count = container.violation_repository.count_active_by_plate_since("77 XY 777", "2020-01-01T00:00:00+04:00")
    assert count == 0  # CANCELLED aktiv sayılmır


def test_violation_repository_rejects_unknown_order_by_column(container):
    """Phase 1 audit tapıntısı: `list_all(order_by=...)` ƏVVƏLLƏR sütun adını
    f-string ilə birbaşa SQL-ə yerləşdirirdi. İndi ağ-siyahıda olmayan hər
    hansı dəyər (məs. SQL Injection cəhdi) `ValueError` ilə RƏDD edilir."""
    with pytest.raises(ValueError):
        container.violation_repository.list_all(order_by="id; DROP TABLE Violation--")


def test_violation_repository_rejects_unknown_lifecycle_field(container):
    """Eyni tapıntı: `update_lifecycle(**fields)` sütun adlarını YOXLAMADAN
    `UPDATE ... SET {k} = ?` ifadəsinə yerləşdirirdi. İndi ağ-siyahıda
    olmayan sahə adı `ValueError` ilə RƏDD edilir."""
    violation_id = container.violation_repository.create(ViolationEntity(
        id=None, plate="77 XY 777", violation_type="instant_speed",
        occurred_at="2026-07-10T09:00:00+04:00", created_at="2026-07-10T09:00:00+04:00",
        fine_amount=50.0, penalty_points=1, status="ACTIVE", hash="h2",
    ))
    with pytest.raises(ValueError):
        container.violation_repository.update_lifecycle(
            violation_id, **{"status = 'PAID' WHERE 1=1--": "x"}
        )


def test_law_repository_versioning(container):
    container.law_repository.insert_seed("IXM-TEST", "1", "desc", 30.0, 0, "2020-01-01T00:00:00+04:00", "hash0")
    article = container.law_repository.get_effective("IXM-TEST")
    assert article.fine_amount == 30.0

    from radar_sistemi.app.models.entities import LawArticleEntity
    new_id = container.law_repository.amend_transactional(LawArticleEntity(
        id=None, code="IXM-TEST", article_no="1", description="desc v2", fine_amount=50.0,
        penalty_points=1, effective_from="2099-01-01T00:00:00+04:00", sha256_checksum="hash1",
    ))
    chain = container.law_repository.get_version_chain("IXM-TEST")
    assert len(chain) == 2
    assert chain[0].next_version_id == new_id
    assert chain[1].previous_version_id == chain[0].id


def test_role_repository_permission_grants(container):
    container.role_repository.seed_role("TestRole", "desc")
    container.role_repository.seed_permission("TEST_PERM", "desc")
    container.role_repository.grant("TestRole", "TEST_PERM")
    container.authentication_service.create_admin(None, "test.user", "Str0ng!Passw0rd#2026")
    container.role_repository.assign_role_to_user("test.user", "TestRole")
    assert container.role_repository.has_permission("test.user", "TEST_PERM") is True
    assert container.role_repository.has_permission("test.user", "OTHER_PERM") is False
