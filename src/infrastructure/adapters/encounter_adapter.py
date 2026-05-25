import logging
from datetime import datetime, timezone
from typing import List, Optional

from src.domain.entities.encounter_record import DiagnosisRecord, EncounterRecord
from src.domain.interfaces.data_provider import EncounterDataProvider
from src.infrastructure.nats.nats_client import NatsRequestClient

logger = logging.getLogger(__name__)


def _parse_dt(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


class EncounterNatsAdapter(EncounterDataProvider):
    """Fetches encounter data from encounter-ms via NATS."""

    def __init__(self, client: NatsRequestClient) -> None:
        self._client = client

    async def get_encounters_with_diagnoses(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> List[EncounterRecord]:
        payload: dict = {}
        if start_date:
            payload["startDate"] = start_date.isoformat()
        if end_date:
            payload["endDate"] = end_date.isoformat()

        try:
            raw = await self._client.send(
                {"cmd": "epidemiology.get-encounters-data"},
                payload,
                timeout=30.0,
            )
            return self._map(raw or [])
        except Exception as exc:
            logger.error("Failed to fetch encounters from encounter-ms: %s", exc)
            return []

    def _map(self, raw: list) -> List[EncounterRecord]:
        records: List[EncounterRecord] = []
        for e in raw:
            encounter_date = _parse_dt(e.get("encounterDate"))
            if encounter_date is None:
                continue

            diagnoses = [
                DiagnosisRecord(
                    id=d["id"],
                    description=d.get("description", ""),
                    type=d.get("type", "CONFIRMED"),
                    created_at=_parse_dt(d.get("createdAt")) or encounter_date,
                    code=d.get("code"),
                )
                for d in e.get("diagnoses", [])
            ]

            records.append(
                EncounterRecord(
                    id=e["id"],
                    patient_id=e["patientId"],
                    doctor_id=e["doctorId"],
                    encounter_date=encounter_date,
                    type=e.get("type", "CONSULTATION"),
                    status=e.get("status", "COMPLETED"),
                    diagnoses=diagnoses,
                )
            )
        return records
