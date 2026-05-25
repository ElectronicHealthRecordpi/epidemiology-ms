from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, List


@dataclass
class DiagnosisRecord:
    id: str
    description: str
    type: str
    created_at: datetime
    code: Optional[str] = None


@dataclass
class EncounterRecord:
    id: str
    patient_id: str
    doctor_id: str
    encounter_date: datetime
    type: str
    status: str
    diagnoses: List[DiagnosisRecord] = field(default_factory=list)
