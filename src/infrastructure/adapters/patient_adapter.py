import logging
from typing import List

from src.domain.entities.patient_location import PatientLocation
from src.domain.interfaces.data_provider import PatientDataProvider
from src.infrastructure.nats.nats_client import NatsRequestClient

logger = logging.getLogger(__name__)


class PatientNatsAdapter(PatientDataProvider):
    """Fetches patient location data from patient-ms via NATS."""

    def __init__(self, client: NatsRequestClient) -> None:
        self._client = client

    async def get_patient_locations(self) -> List[PatientLocation]:
        try:
            raw = await self._client.send(
                {"cmd": "epidemiology.get-patient-locations"},
                {},
                timeout=30.0,
            )
            return self._map(raw or [])
        except Exception as exc:
            logger.error("Failed to fetch patient locations from patient-ms: %s", exc)
            return []

    def _map(self, raw: list) -> List[PatientLocation]:
        locations: List[PatientLocation] = []
        for p in raw:
            lat = p.get("latitude")
            lng = p.get("longitude")
            if lat is None or lng is None:
                continue
            locations.append(
                PatientLocation(
                    id=p["id"],
                    latitude=float(lat),
                    longitude=float(lng),
                    name=f"{p.get('name', '')} {p.get('lastName', '')}".strip() or None,
                )
            )
        return locations
