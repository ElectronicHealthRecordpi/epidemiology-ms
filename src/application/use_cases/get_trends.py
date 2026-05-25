"""
Use case: Get infection trend analysis for one or more diseases over a date range.
"""
from datetime import datetime
from typing import List, Optional

from src.domain.interfaces.data_provider import EncounterDataProvider
from src.infrastructure.analytics.timeseries_engine import multi_disease_trends


class GetTrendsUseCase:
    def __init__(self, encounter_provider: EncounterDataProvider) -> None:
        self._encounters = encounter_provider

    async def execute(
        self,
        disease_keys: Optional[List[str]] = None,
        granularity: str = "week",
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> dict:
        from src.application.use_cases.get_summary import MONITORED_DISEASES

        keys = disease_keys or MONITORED_DISEASES[:5]
        encounters = await self._encounters.get_encounters_with_diagnoses(
            start_date, end_date
        )

        trends = multi_disease_trends(
            encounters,
            keys,
            granularity=granularity,
            start_date=start_date,
            end_date=end_date,
        )

        # Filter out diseases with no data
        trends = [t for t in trends if t["totalCases"] > 0]

        return {
            "granularity": granularity,
            "startDate": start_date.isoformat() if start_date else None,
            "endDate": end_date.isoformat() if end_date else None,
            "trends": trends,
            "risingDiseases": [t["diseaseKey"] for t in trends if t["trend"] == "RISING"],
            "generatedAt": datetime.utcnow().isoformat() + "Z",
        }
