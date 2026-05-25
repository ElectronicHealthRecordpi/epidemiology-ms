"""
Use case: Get geographical disease clusters for Mapbox marker rendering.
"""
from datetime import datetime
from typing import Optional

from src.domain.interfaces.data_provider import EncounterDataProvider, PatientDataProvider
from src.infrastructure.analytics.clustering_engine import cluster_disease_cases


class GetClustersUseCase:
    def __init__(
        self,
        encounter_provider: EncounterDataProvider,
        patient_provider: PatientDataProvider,
    ) -> None:
        self._encounters = encounter_provider
        self._patients = patient_provider

    async def execute(
        self,
        disease_key: str,
        eps_km: float = 5.0,
        min_samples: int = 3,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> dict:
        encounters = await self._encounters.get_encounters_with_diagnoses(
            start_date, end_date
        )
        patient_locations = await self._patients.get_patient_locations()

        clusters = cluster_disease_cases(
            encounters,
            patient_locations,
            disease_key=disease_key,
            eps_km=eps_km,
            min_samples=min_samples,
        )

        geojson_features = []
        for cluster in clusters:
            geojson_features.append(
                {
                    "type": "Feature",
                    "properties": {
                        "clusterId": cluster.cluster_id,
                        "diseaseKey": cluster.disease_key,
                        "caseCount": cluster.case_count,
                        "intensity": cluster.intensity,
                    },
                    "geometry": {
                        "type": "Point",
                        "coordinates": [cluster.center_lng, cluster.center_lat],
                    },
                }
            )

        return {
            "diseaseKey": disease_key,
            "totalClusters": len(clusters),
            "totalClusteredCases": sum(c.case_count for c in clusters),
            "clusters": [
                {
                    "clusterId": c.cluster_id,
                    "centerLat": c.center_lat,
                    "centerLng": c.center_lng,
                    "caseCount": c.case_count,
                    "intensity": c.intensity,
                    "coordinates": [
                        {"lat": lat, "lng": lng} for lat, lng in c.coordinates
                    ],
                }
                for c in clusters
            ],
            "geojson": {
                "type": "FeatureCollection",
                "features": geojson_features,
            },
            "generatedAt": datetime.utcnow().isoformat() + "Z",
        }
