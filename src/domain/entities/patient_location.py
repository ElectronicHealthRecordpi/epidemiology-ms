from dataclasses import dataclass
from typing import Optional


@dataclass
class PatientLocation:
    id: str
    latitude: float
    longitude: float
    name: Optional[str] = None
