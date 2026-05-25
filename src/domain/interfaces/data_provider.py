from abc import ABC, abstractmethod
from datetime import datetime
from typing import List, Optional

from src.domain.entities.encounter_record import EncounterRecord
from src.domain.entities.patient_location import PatientLocation


class EncounterDataProvider(ABC):
    @abstractmethod
    async def get_encounters_with_diagnoses(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> List[EncounterRecord]:
        pass


class PatientDataProvider(ABC):
    @abstractmethod
    async def get_patient_locations(self) -> List[PatientLocation]:
        pass
