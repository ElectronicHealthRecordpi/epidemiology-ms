from dataclasses import dataclass, field
from datetime import datetime
from typing import List


@dataclass
class OutbreakAlert:
    disease_key: str
    risk_level: str  # LOW, MODERATE, HIGH, CRITICAL
    current_cases: int
    expected_cases: float
    z_score: float
    confidence: float
    affected_zones: List[dict] = field(default_factory=list)
    prediction_date: datetime = field(default_factory=datetime.utcnow)
