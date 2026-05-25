"""
Use case: Predict disease outbreaks using statistical anomaly detection.
Uses Z-score analysis over historical weekly case counts.
"""
from datetime import datetime
from typing import List, Optional

from src.domain.interfaces.data_provider import EncounterDataProvider, PatientDataProvider
from src.infrastructure.analytics.statistical_engine import detect_outbreaks_zscore
from src.infrastructure.analytics.clustering_engine import cluster_disease_cases


class PredictOutbreakUseCase:
    def __init__(
        self,
        encounter_provider: EncounterDataProvider,
        patient_provider: PatientDataProvider,
    ) -> None:
        self._encounters = encounter_provider
        self._patients = patient_provider

    async def execute(
        self,
        disease_keys: Optional[List[str]] = None,
        baseline_weeks: int = 12,
        z_threshold: float = 1.5,
    ) -> dict:
        from src.application.use_cases.get_summary import MONITORED_DISEASES

        keys = disease_keys or MONITORED_DISEASES
        encounters = await self._encounters.get_encounters_with_diagnoses()
        patient_locations = await self._patients.get_patient_locations()

        alerts = detect_outbreaks_zscore(
            encounters,
            keys,
            baseline_weeks=baseline_weeks,
            z_threshold=z_threshold,
        )

        results = []
        for alert in alerts:
            clusters = cluster_disease_cases(
                encounters,
                patient_locations,
                alert.disease_key,
                eps_km=10.0,
                min_samples=2,
            )

            affected_zones = [
                {
                    "clusterId": c.cluster_id,
                    "centerLat": c.center_lat,
                    "centerLng": c.center_lng,
                    "casesInZone": c.case_count,
                    "intensity": c.intensity,
                }
                for c in clusters
            ]

            results.append(
                {
                    "diseaseKey": alert.disease_key,
                    "riskLevel": alert.risk_level,
                    "currentCases": alert.current_cases,
                    "expectedCases": alert.expected_cases,
                    "zScore": alert.z_score,
                    "confidence": alert.confidence,
                    "affectedZones": affected_zones,
                    "predictionDate": alert.prediction_date.isoformat() + "Z",
                }
            )

        return {
            "predictions": results,
            "totalAlerts": len(results),
            "highRiskAlerts": sum(
                1 for r in results if r["riskLevel"] in ("HIGH", "CRITICAL")
            ),
            "generatedAt": datetime.utcnow().isoformat() + "Z",
        }
