"""tests/integration/services/test_route_service.py — Dijkstra/A*/Cache/Closures."""
import pytest

from radar_sistemi.app.exceptions import NoRouteFoundException
from radar_sistemi.app.models.entities import RadarEntity


def _build_diamond_graph(container):
    """RADAR-01 -> (02 -> 03 -> 04) -> 05  (uzun, təhlükəsiz)
                -> (05 birbaşa)              (qısa, riskli)"""
    road_id = container.road_repository.add_road("Test Road")
    for code, seq, lat, lon in [
        ("RADAR-01", 1, 40.40, 49.86), ("RADAR-02", 2, 40.35, 49.60),
        ("RADAR-03", 3, 40.28, 49.40), ("RADAR-04", 4, 40.20, 49.15),
        ("RADAR-05", 5, 40.10, 48.90),
    ]:
        container.radar_repository.upsert(RadarEntity(radar_code=code, road_id=road_id, sequence_no=seq,
                                                         speed_limit=90, lat=lat, lon=lon))
    container.road_repository.add_segment("RADAR-01", "RADAR-02", [(10, 90)])
    container.road_repository.add_segment("RADAR-02", "RADAR-03", [(10, 90)])
    container.road_repository.add_segment("RADAR-03", "RADAR-04", [(10, 90)])
    container.road_repository.add_segment("RADAR-04", "RADAR-05", [(10, 90)])
    container.road_repository.add_segment("RADAR-01", "RADAR-05", [(35, 90)])
    return road_id


def test_find_route_picks_smallest_tmin(container):
    _build_diamond_graph(container)
    result = container.route_service.find_route("RADAR-01", "RADAR-05")
    # Birbaşa yol (35km) 4-hop yoldan (40km) daha KİÇİK Tmin-ə malikdir —
    # heç bir tie olmadığı üçün Dijkstra DƏQİQ bunu seçməlidir.
    assert result.distance_km == 35
    assert result.path == ["RADAR-01", "RADAR-05"]


def test_no_route_found_raises(container):
    container.road_repository.add_road("Isolated")
    with pytest.raises(NoRouteFoundException):
        container.route_service.find_route("RADAR-GHOST-1", "RADAR-GHOST-2")


def test_closure_forces_longer_route(container):
    _build_diamond_graph(container)
    direct = container.route_service.find_route("RADAR-01", "RADAR-05")
    assert direct.path == ["RADAR-01", "RADAR-05"]

    container.road_repository.add_closure(1, "təmir", "tester", radar_from="RADAR-01", radar_to="RADAR-05")
    rerouted = container.route_service.find_route("RADAR-01", "RADAR-05")
    assert len(rerouted.path) > 2  # artıq uzun yoldan getməli


def test_route_cache_hit_increments(container):
    _build_diamond_graph(container)
    first = container.route_service.get_cached_route("RADAR-01", "RADAR-02")
    second = container.route_service.get_cached_route("RADAR-01", "RADAR-02")
    assert first.distance_km == second.distance_km
    cached_row = container.route_repository.get_cached("RADAR-01", "RADAR-02")
    assert cached_row is not None


def test_a_star_matches_dijkstra_distance(container):
    _build_diamond_graph(container)
    dijkstra_result = container.route_service.find_route("RADAR-01", "RADAR-04")
    coords = {r.radar_code: (r.lat, r.lon) for r in container.radar_repository.list_all()}
    a_star_result = container.route_service.find_route_a_star("RADAR-01", "RADAR-04", coords)
    assert a_star_result is not None
    assert a_star_result.distance_km == dijkstra_result.distance_km
