"""
Spatial clustering engine using DBSCAN for epidemiological geographic analysis.
Converts lat/lng coordinates to Cartesian space for accurate distance computation.
"""
from typing import Dict, List, Optional, Tuple
from collections import defaultdict
import numpy as np

from src.domain.entities.disease_cluster import DiseaseCluster
from src.domain.entities.encounter_record import EncounterRecord
from src.domain.entities.patient_location import PatientLocation

# Earth radius in km
_EARTH_RADIUS_KM = 6371.0


def _haversine_matrix(coords: np.ndarray) -> np.ndarray:
    """
    Computes a pairwise haversine distance matrix (in km) for an Nx2 array
    of [lat_rad, lng_rad] coordinates.
    """
    lat = coords[:, 0]
    lng = coords[:, 1]
    dlat = lat[:, None] - lat[None, :]
    dlng = lng[:, None] - lng[None, :]
    a = np.sin(dlat / 2) ** 2 + np.cos(lat[:, None]) * np.cos(lat[None, :]) * np.sin(dlng / 2) ** 2
    return 2 * _EARTH_RADIUS_KM * np.arcsin(np.sqrt(a))


def _dbscan(
    coords: np.ndarray,
    eps_km: float,
    min_samples: int,
) -> np.ndarray:
    """
    Simple DBSCAN implementation using haversine distances.
    Returns a label array (-1 = noise, >=0 = cluster id).
    """
    n = len(coords)
    labels = np.full(n, -1, dtype=int)
    visited = np.zeros(n, dtype=bool)
    cluster_id = 0

    dist_matrix = _haversine_matrix(np.deg2rad(coords))

    def region_query(idx: int) -> List[int]:
        return [j for j in range(n) if dist_matrix[idx, j] <= eps_km]

    for i in range(n):
        if visited[i]:
            continue
        visited[i] = True
        neighbors = region_query(i)
        if len(neighbors) < min_samples:
            labels[i] = -1  # noise
        else:
            labels[i] = cluster_id
            seed_set = list(neighbors)
            k = 0
            while k < len(seed_set):
                q = seed_set[k]
                if not visited[q]:
                    visited[q] = True
                    q_neighbors = region_query(q)
                    if len(q_neighbors) >= min_samples:
                        seed_set.extend(q_neighbors)
                if labels[q] == -1:
                    labels[q] = cluster_id
                k += 1
            cluster_id += 1

    return labels


def cluster_disease_cases(
    encounters: List[EncounterRecord],
    patient_locations: List[PatientLocation],
    disease_key: str,
    eps_km: float = 5.0,
    min_samples: int = 3,
) -> List[DiseaseCluster]:
    """
    Clusters patient coordinates for encounters matching the disease_key.
    Returns a list of DiseaseCluster objects.
    """
    location_map: Dict[str, PatientLocation] = {p.id: p for p in patient_locations}
    key_lower = disease_key.lower()

    coords: List[Tuple[float, float]] = []
    for enc in encounters:
        loc = location_map.get(enc.patient_id)
        if loc is None:
            continue
        for diag in enc.diagnoses:
            match = key_lower in diag.description.lower() or (
                diag.code and key_lower in diag.code.lower()
            )
            if match:
                coords.append((loc.latitude, loc.longitude))
                break  # one case per encounter

    if len(coords) < min_samples:
        return []

    coord_array = np.array(coords)
    labels = _dbscan(coord_array, eps_km=eps_km, min_samples=min_samples)

    cluster_coords: Dict[int, List[Tuple[float, float]]] = defaultdict(list)
    for idx, label in enumerate(labels):
        if label >= 0:
            cluster_coords[int(label)].append(coords[idx])

    clusters: List[DiseaseCluster] = []
    for cid, points in cluster_coords.items():
        arr = np.array(points)
        center_lat = float(np.mean(arr[:, 0]))
        center_lng = float(np.mean(arr[:, 1]))
        intensity = min(1.0, len(points) / 20.0)
        clusters.append(
            DiseaseCluster(
                cluster_id=cid,
                disease_key=disease_key,
                center_lat=center_lat,
                center_lng=center_lng,
                case_count=len(points),
                intensity=round(intensity, 3),
                coordinates=points,
            )
        )

    return sorted(clusters, key=lambda c: c.case_count, reverse=True)


def build_heatmap_points(
    encounters: List[EncounterRecord],
    patient_locations: List[PatientLocation],
    disease_key: Optional[str] = None,
    start_date=None,
    end_date=None,
) -> List[dict]:
    """
    Returns a list of { lat, lng, weight } dicts suitable for Mapbox heatmap layers.
    If disease_key is None, all diagnoses are included.
    """
    location_map: Dict[str, PatientLocation] = {p.id: p for p in patient_locations}
    key_lower = disease_key.lower() if disease_key else None

    # lat-lng → weight accumulator
    point_weights: Dict[Tuple[float, float], float] = defaultdict(float)

    for enc in encounters:
        if start_date and enc.encounter_date < start_date:
            continue
        if end_date and enc.encounter_date > end_date:
            continue

        loc = location_map.get(enc.patient_id)
        if loc is None:
            continue

        matched = False
        for diag in enc.diagnoses:
            if key_lower is None:
                matched = True
            else:
                if key_lower in diag.description.lower() or (
                    diag.code and key_lower in diag.code.lower()
                ):
                    matched = True

            if matched:
                point_weights[(round(loc.latitude, 5), round(loc.longitude, 5))] += 1.0
                break

    if not point_weights:
        return []

    max_weight = max(point_weights.values())

    return [
        {
            "lat": lat,
            "lng": lng,
            "weight": round(weight / max_weight, 4),  # normalized 0-1 for Mapbox
        }
        for (lat, lng), weight in point_weights.items()
    ]
