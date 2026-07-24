"""
app/services/route_service.py — v5 (Phase 2 §9): the full optimization of
route_engine.py.

**Dijkstra** (`find_route`): the SAME logic as v4's `route_engine.
min_time_route()` (Tmin-based, INSTEAD of distance) — now operates via
`RoadRepository`/`RouteRepository` (NOT raw SQL).

**A* Groundwork** (`find_route_a_star`): since radars now have GPS
(`lat`/`lon`, from Phase 1) fields, a working A* with an ACTUAL
Haversine-based heuristic is provided. BUT this is ONLY for analytics/
planning — the legal calculation (`TrafficProcessingService`) ALWAYS uses
Dijkstra (`find_route`), because: (a) Dijkstra already GUARANTEES the
GLOBAL minimum and the radar graph is usually small (hundreds of nodes) —
A*'s performance advantage is IRRELEVANT here; (b) some radars may lack
GPS, in which case the A* heuristic is not available.

**Closed Roads/One Way**: closed segments (`RoadClosure`) are EXCLUDED
when the graph is built (inherited from v4). "One Way" — each
`RoadSegment` is now written as a SEPARATE row for EACH direction
(`add_segment()` creates two rows); a one-way road can naturally be
modeled by calling `add_segment` ONCE in only one direction (NO
additional schema change is NEEDED).

**Dynamic Limit**: `sub_limit` is now stored ON the RoadSegment ITSELF
(each segment can have a different limit) — if "dynamic" is meant to
imply a limit that CHANGES at RUNTIME (day/night), this requires a NEW
schema column (`RoadSegment.sub_limit` CHANGING over time) and is out of
scope for this phase (noted in the README).

**Route Validation**: `NoRouteFoundException` if `find_route()` has no result.

**Route Confidence**: in ADDITION to the `find_route()` result, a
"confidence" indicator is computed based on HOW MANY alternatives the
route has (100% if there is a SINGLE unique path, lower if there are many
alternatives, since it's somewhat uncertain WHICH path the driver took).
"""
import heapq
import math
from typing import Dict, List, NamedTuple, Optional, Tuple

from ..exceptions import NoRouteFoundException


class RouteResult(NamedTuple):
    distance_km: float
    tmin_hours: float
    path: List[str]
    confidence: float  # 0.0-1.0


class RouteService:
    def __init__(self, road_repository, route_repository):
        self.road_repository = road_repository
        self.route_repository = route_repository

    # --- graph construction (for Dijkstra) ---
    def _build_time_graph(self) -> Dict[str, List[Tuple[str, float, float]]]:
        graph: Dict[str, List[Tuple[str, float, float]]] = {}
        for r_from, r_to in self.road_repository.list_distinct_pairs():
            if self.road_repository.is_segment_closed(r_from, r_to):
                continue
            parts = self.road_repository.get_segment_parts(r_from, r_to)
            if not parts:
                continue
            dist = sum(p[0] for p in parts)
            tmin = sum(p[0] / p[1] for p in parts if p[1] > 0)
            graph.setdefault(r_from, []).append((r_to, dist, tmin))
        return graph

    def find_route(self, radar_from: str, radar_to: str, raise_if_missing: bool = True) -> Optional[RouteResult]:
        """Dijkstra, over Tmin (inherited from v4) — the ONLY method that
        MUST BE USED for legal calculations (see the module-level comment)."""
        if radar_from == radar_to:
            return RouteResult(0.0, 0.0, [radar_from], confidence=1.0)

        graph = self._build_time_graph()
        heap: list = [(0.0, radar_from, 0.0, (radar_from,))]
        visited = set()
        alt_route_count = 0

        while heap:
            tmin_sum, node, dist_sum, path = heapq.heappop(heap)
            if node in visited:
                alt_route_count += 1  # it was possible to reach the same node via another path
                continue
            visited.add(node)
            if node == radar_to:
                confidence = 1.0 / (1 + alt_route_count) if alt_route_count else 1.0
                return RouteResult(dist_sum, tmin_sum, list(path), confidence=round(confidence, 2))
            for neighbor, seg_dist, seg_tmin in graph.get(node, []):
                if neighbor in visited:
                    continue
                heapq.heappush(heap, (tmin_sum + seg_tmin, neighbor, dist_sum + seg_dist, path + (neighbor,)))

        if raise_if_missing:
            raise NoRouteFoundException(radar_from, radar_to)
        return None

    def find_route_a_star(self, radar_from: str, radar_to: str,
                           radar_coords: Dict[str, Tuple[float, float]]) -> Optional[RouteResult]:
        """A* — with a Haversine-based heuristic (see the module-level
        comment: ONLY for analytics, NOT for legal calculations).
        `radar_coords`: {radar_code: (lat, lon)} — FALLS BACK to Dijkstra
        (`find_route`) if a radar without GPS is encountered."""
        if radar_from not in radar_coords or radar_to not in radar_coords:
            return self.find_route(radar_from, radar_to, raise_if_missing=False)

        graph = self._build_time_graph()

        def haversine_km(a: str, b: str) -> float:
            lat1, lon1 = radar_coords[a]
            lat2, lon2 = radar_coords[b]
            r = 6371.0
            phi1, phi2 = math.radians(lat1), math.radians(lat2)
            dphi = math.radians(lat2 - lat1)
            dlambda = math.radians(lon2 - lon1)
            hav = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
            return 2 * r * math.asin(math.sqrt(hav))

        # An assumed average speed (90 km/h) is used to convert the heuristic into the
        # Tmin unit (hours) — this is an "optimistic" (admissible) heuristic: the real
        # Tmin will never be SMALLER than this.
        assumed_max_speed = 90.0

        def heuristic(node: str) -> float:
            if node not in radar_coords:
                return 0.0
            return haversine_km(node, radar_to) / assumed_max_speed

        open_heap: list = [(heuristic(radar_from), 0.0, radar_from, 0.0, (radar_from,))]
        best_cost: Dict[str, float] = {radar_from: 0.0}

        while open_heap:
            _, tmin_sum, node, dist_sum, path = heapq.heappop(open_heap)
            if node == radar_to:
                return RouteResult(dist_sum, tmin_sum, list(path), confidence=1.0)
            for neighbor, seg_dist, seg_tmin in graph.get(node, []):
                new_cost = tmin_sum + seg_tmin
                if new_cost < best_cost.get(neighbor, float("inf")):
                    best_cost[neighbor] = new_cost
                    priority = new_cost + heuristic(neighbor)
                    heapq.heappush(open_heap, (priority, new_cost, neighbor, dist_sum + seg_dist, path + (neighbor,)))

        return None

    # --- Cache (analytics-oriented, see comment) ---
    def get_cached_route(self, radar_from: str, radar_to: str) -> Optional[RouteResult]:
        cached = self.route_repository.get_cached(radar_from, radar_to)
        if cached:
            self.route_repository.touch_cache_hit(radar_from, radar_to)
            distance_km, tmin_hours, route_path = cached
            return RouteResult(distance_km, tmin_hours, route_path.split(","), confidence=1.0)
        result = self.find_route(radar_from, radar_to, raise_if_missing=False)
        if result is None:
            return None
        self.route_repository.store_cache(radar_from, radar_to, result.distance_km, result.tmin_hours,
                                            ",".join(result.path))
        return result

    def invalidate_cache(self, radar_from: Optional[str] = None, radar_to: Optional[str] = None) -> None:
        self.route_repository.invalidate_cache(radar_from, radar_to)

    def log_route_history(self, requested_by: str, radar_from: str, radar_to: str) -> Optional[RouteResult]:
        result = self.find_route(radar_from, radar_to, raise_if_missing=False)
        self.route_repository.log_history(
            requested_by, radar_from, radar_to,
            result.distance_km if result else None, result.tmin_hours if result else None,
            ",".join(result.path) if result else None,
        )
        return result

    def log_traffic(self, radar_from: str, radar_to: str, avg_speed_kmh: Optional[float],
                     density_level: Optional[str]) -> None:
        self.route_repository.log_traffic(radar_from, radar_to, avg_speed_kmh, density_level)

    def add_alternative(self, radar_from: str, radar_to: str, path: List[str],
                         distance_km: Optional[float] = None, tmin_hours: Optional[float] = None,
                         priority: int = 0) -> int:
        return self.route_repository.add_alternative(radar_from, radar_to, ",".join(path),
                                                        distance_km, tmin_hours, priority)

    def list_alternatives(self, radar_from: str, radar_to: str):
        return self.route_repository.list_alternatives(radar_from, radar_to)
