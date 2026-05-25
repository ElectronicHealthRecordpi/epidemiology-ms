"""
Use case: Get epidemiological summary.
Returns top diseases, total encounter count, and active outbreak count.
"""
from datetime import datetime
from typing import Optional

from src.domain.interfaces.data_provider import EncounterDataProvider, PatientDataProvider
from src.infrastructure.analytics.statistical_engine import (
    top_diseases,
    detect_outbreaks_zscore,
)

# Diseases we monitor for automatic outbreak detection
MONITORED_DISEASES = [
    "respiratory",
    "influenza",
    "dengue",
    "diarrhea",
    "gastrointestinal",
    "pneumonia",
    "covid",
    "fever",
    "malaria",
    "tuberculosis",
    "hepatitis",
    "typhoid",
    "cholera",
]


class GetSummaryUseCase:
    def __init__(
        self,
        encounter_provider: EncounterDataProvider,
        patient_provider: PatientDataProvider,
    ) -> None:
        self._encounters = encounter_provider
        self._patients = patient_provider

    async def execute(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> dict:
        encounters = await self._encounters.get_encounters_with_diagnoses(
            start_date, end_date
        )
        patient_locations = await self._patients.get_patient_locations()

        top = top_diseases(encounters, start_date, end_date, top_n=10)
        alerts = detect_outbreaks_zscore(encounters, MONITORED_DISEASES)
        active_alerts = [a for a in alerts if a.risk_level in ("HIGH", "CRITICAL")]

        total_diagnoses = sum(len(e.diagnoses) for e in encounters)

        return {
            "totalEncounters": len(encounters),
            "totalDiagnoses": total_diagnoses,
            "patientsWithLocation": len(patient_locations),
            "activeOutbreakAlerts": len(active_alerts),
            "topDiseases": [
                {"disease": d, "cases": c} for d, c in top
            ],
            "outbreakAlerts": [
                {
                    "diseaseKey": a.disease_key,
                    "riskLevel": a.risk_level,
                    "currentCases": a.current_cases,
                    "expectedCases": a.expected_cases,
                    "zScore": a.z_score,
                }
                for a in active_alerts
            ],
            "generatedAt": datetime.utcnow().isoformat() + "Z",
        }
