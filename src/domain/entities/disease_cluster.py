from dataclasses import dataclass, field
from typing import List, Tuple


@dataclass
class DiseaseCluster:
    cluster_id: int
    disease_key: str
    center_lat: float
    center_lng: float
    case_count: int
    intensity: float
    coordinates: List[Tuple[float, float]] = field(default_factory=list)
