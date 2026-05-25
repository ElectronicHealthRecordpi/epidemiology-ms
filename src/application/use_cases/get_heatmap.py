"""
Use case: Build heatmap data for Mapbox rendering.
Returns normalized [lat, lng, weight] points for a specific disease or all diagnoses.
"""
from datetime import datetime
from typing import Optional

from src.domain.interfaces.data_provider import EncounterDataProvider, PatientDataProvider
from src.infrastructure.analytics.clustering_engine import build_heatmap_points


class GetHeatmapUseCase:
    def __init__(
        self,
        encounter_provider: EncounterDataProvider,
        patient_provider: PatientDataProvider,
    ) -> None:
        self._encounters = encounter_provider
        self._patients = patient_provider

    async def execute(
        self,
        disease_key: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> dict:
        encounters = await self._encounters.get_encounters_with_diagnoses(
            start_date, end_date
        )
        patient_locations = await self._patients.get_patient_locations()

        points = build_heatmap_points(
            encounters,
            patient_locations,
            disease_key=disease_key,
            start_date=start_date,
            end_date=end_date,
        )

        return {
            "diseaseKey": disease_key or "ALL",
            "points": points,
            "totalPoints": len(points),
            "mapboxFormat": {
                "type": "heatmap",
                "data": {
                    "type": "FeatureCollection",
                    "features": [
                        {
                            "type": "Feature",
                            "properties": {"weight": p["weight"]},
                            "geometry": {
                                "type": "Point",
                                "coordinates": [p["lng"], p["lat"]],
                            },
                        }
                        for p in points
                    ],
                },
            },
            "generatedAt": datetime.utcnow().isoformat() + "Z",
        }
