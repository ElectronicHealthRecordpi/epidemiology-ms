"""
NATS message handlers — presentation layer.

Each handler:
  1. Subscribes to a NestJS-compatible NATS subject (JSON-serialized pattern).
  2. Parses the { id, data } request envelope.
  3. Delegates to the appropriate use case.
  4. Publishes the { id, response } reply envelope.

Error replies use { id, err: { status, message } } to match NestJS RpcException format.
"""
import json
import logging
from datetime import datetime, timezone
from typing import Optional

from nats.aio.client import Client as NATSClient
from nats.aio.msg import Msg

from src.application.use_cases.get_summary import GetSummaryUseCase
from src.application.use_cases.predict_outbreak import PredictOutbreakUseCase
from src.application.use_cases.get_heatmap import GetHeatmapUseCase
from src.application.use_cases.get_incidence_statistics import GetIncidenceStatisticsUseCase
from src.application.use_cases.get_trends import GetTrendsUseCase
from src.application.use_cases.get_clusters import GetClustersUseCase

logger = logging.getLogger(__name__)


def _parse_date(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def _ok(correlation_id: str, response: dict) -> bytes:
    return json.dumps({"id": correlation_id, "response": response, "isDisposed": True}).encode()


def _err(correlation_id: str, status: int, message: str) -> bytes:
    return json.dumps(
        {"id": correlation_id, "err": {"status": status, "message": message}, "isDisposed": True}
    ).encode()


class EpidemiologyHandlers:
    def __init__(
        self,
        nc: NATSClient,
        summary_uc: GetSummaryUseCase,
        outbreak_uc: PredictOutbreakUseCase,
        heatmap_uc: GetHeatmapUseCase,
        incidence_uc: GetIncidenceStatisticsUseCase,
        trends_uc: GetTrendsUseCase,
        clusters_uc: GetClustersUseCase,
    ) -> None:
        self._nc = nc
        self._summary = summary_uc
        self._outbreak = outbreak_uc
        self._heatmap = heatmap_uc
        self._incidence = incidence_uc
        self._trends = trends_uc
        self._clusters = clusters_uc

    async def register_all(self) -> None:
        patterns = {
            '{"cmd":"epidemiology.get-summary"}': self._handle_summary,
            '{"cmd":"epidemiology.predict-outbreak"}': self._handle_predict_outbreak,
            '{"cmd":"epidemiology.get-heatmap"}': self._handle_heatmap,
            '{"cmd":"epidemiology.get-incidence-stats"}': self._handle_incidence,
            '{"cmd":"epidemiology.get-trends"}': self._handle_trends,
            '{"cmd":"epidemiology.get-clusters"}': self._handle_clusters,
        }
        for subject, handler in patterns.items():
            await self._nc.subscribe(subject, cb=handler)
            logger.info("Subscribed to NATS subject: %s", subject)

    # ─────────────────────────────────────────────────────────────────────
    # Helpers
    # ─────────────────────────────────────────────────────────────────────

    async def _reply(self, msg: Msg, payload: bytes) -> None:
        if msg.reply:
            await self._nc.publish(msg.reply, payload)

    async def _safe_handle(self, msg: Msg, handler_fn) -> None:
        body = json.loads(msg.data.decode())
        correlation_id: str = body.get("id", "")
        data: dict = body.get("data") or {}
        try:
            result = await handler_fn(data)
            await self._reply(msg, _ok(correlation_id, result))
        except Exception as exc:
            logger.exception("Error handling NATS message: %s", exc)
            await self._reply(msg, _err(correlation_id, 500, str(exc)))

    # ─────────────────────────────────────────────────────────────────────
    # Handlers
    # ─────────────────────────────────────────────────────────────────────

    async def _handle_summary(self, msg: Msg) -> None:
        async def fn(data: dict):
            return await self._summary.execute(
                start_date=_parse_date(data.get("startDate")),
                end_date=_parse_date(data.get("endDate")),
            )
        await self._safe_handle(msg, fn)

    async def _handle_predict_outbreak(self, msg: Msg) -> None:
        async def fn(data: dict):
            return await self._outbreak.execute(
                disease_keys=data.get("diseaseKeys"),
                baseline_weeks=int(data.get("baselineWeeks", 12)),
                z_threshold=float(data.get("zThreshold", 1.5)),
            )
        await self._safe_handle(msg, fn)

    async def _handle_heatmap(self, msg: Msg) -> None:
        async def fn(data: dict):
            return await self._heatmap.execute(
                disease_key=data.get("diseaseKey"),
                start_date=_parse_date(data.get("startDate")),
                end_date=_parse_date(data.get("endDate")),
            )
        await self._safe_handle(msg, fn)

    async def _handle_incidence(self, msg: Msg) -> None:
        async def fn(data: dict):
            return await self._incidence.execute(
                start_date=_parse_date(data.get("startDate")),
                end_date=_parse_date(data.get("endDate")),
                granularity=data.get("granularity", "week"),
                top_n=int(data.get("topN", 15)),
            )
        await self._safe_handle(msg, fn)

    async def _handle_trends(self, msg: Msg) -> None:
        async def fn(data: dict):
            return await self._trends.execute(
                disease_keys=data.get("diseaseKeys"),
                granularity=data.get("granularity", "week"),
                start_date=_parse_date(data.get("startDate")),
                end_date=_parse_date(data.get("endDate")),
            )
        await self._safe_handle(msg, fn)

    async def _handle_clusters(self, msg: Msg) -> None:
        async def fn(data: dict):
            disease_key = data.get("diseaseKey", "")
            if not disease_key:
                raise ValueError("diseaseKey is required for cluster analysis")
            return await self._clusters.execute(
                disease_key=disease_key,
                eps_km=float(data.get("epsKm", 5.0)),
                min_samples=int(data.get("minSamples", 3)),
                start_date=_parse_date(data.get("startDate")),
                end_date=_parse_date(data.get("endDate")),
            )
        await self._safe_handle(msg, fn)
