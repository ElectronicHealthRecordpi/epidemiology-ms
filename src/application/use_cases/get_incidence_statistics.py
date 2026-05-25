"""
Use case: Get incidence statistics grouped by disease and time period.
"""
from datetime import datetime
from typing import Optional

from src.domain.interfaces.data_provider import EncounterDataProvider
from src.infrastructure.analytics.statistical_engine import (
    compute_incidence_by_period,
    top_diseases,
)


class GetIncidenceStatisticsUseCase:
    def __init__(self, encounter_provider: EncounterDataProvider) -> None:
        self._encounters = encounter_provider

    async def execute(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        granularity: str = "week",
        top_n: int = 15,
    ) -> dict:
        encounters = await self._encounters.get_encounters_with_diagnoses(
            start_date, end_date
        )

        incidence = compute_incidence_by_period(
            encounters, start_date, end_date, granularity
        )
        top = top_diseases(encounters, start_date, end_date, top_n=top_n)

        # Build ranked incidence list with period breakdown
        ranked = []
        for disease, total in top:
            period_data = incidence.get(disease, {})
            ranked.append(
                {
                    "disease": disease,
                    "totalCases": total,
                    "byPeriod": [
                        {"period": p, "cases": c} for p, c in period_data.items()
                    ],
                }
            )

        return {
            "granularity": granularity,
            "startDate": start_date.isoformat() if start_date else None,
            "endDate": end_date.isoformat() if end_date else None,
            "totalEncounters": len(encounters),
            "diseases": ranked,
            "generatedAt": datetime.utcnow().isoformat() + "Z",
        }
