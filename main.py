"""
Epidemiology Microservice — entry point.

Architecture:
  - uvicorn HTTP server runs in a background daemon thread (health checks, port from env).
  - NATS subscriber runs in the main asyncio event loop.

This separation avoids event-loop conflicts where uvicorn's internal lifecycle
management could prevent NATS subscriptions from being registered.
"""
import asyncio
import logging
import signal
import sys
import threading

import nats
import uvicorn
from fastapi import FastAPI

from src.config.settings import settings
from src.infrastructure.nats.nats_client import NatsRequestClient
from src.infrastructure.adapters.encounter_adapter import EncounterNatsAdapter
from src.infrastructure.adapters.patient_adapter import PatientNatsAdapter
from src.application.use_cases.get_summary import GetSummaryUseCase
from src.application.use_cases.predict_outbreak import PredictOutbreakUseCase
from src.application.use_cases.get_heatmap import GetHeatmapUseCase
from src.application.use_cases.get_incidence_statistics import GetIncidenceStatisticsUseCase
from src.application.use_cases.get_trends import GetTrendsUseCase
from src.application.use_cases.get_clusters import GetClustersUseCase
from src.presentation.nats_handlers import EpidemiologyHandlers
from src.presentation.http_router import router as health_router

# ─────────────────────────────────────────────────────────────────────────────
# Logging  (configure before uvicorn can override the root logger)
# ─────────────────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
    force=True,   # override any handlers added by imported libraries
)
logger = logging.getLogger("epidemiology-ms")

# ─────────────────────────────────────────────────────────────────────────────
# FastAPI app (health checks only)
# ─────────────────────────────────────────────────────────────────────────────
app = FastAPI(
    title="Epidemiology Microservice",
    description="Epidemiological analytics — disease incidence, outbreak prediction, clustering.",
    version="1.0.0",
)
app.include_router(health_router)


# ─────────────────────────────────────────────────────────────────────────────
# HTTP server — runs in its own daemon thread so it never blocks the NATS loop
# ─────────────────────────────────────────────────────────────────────────────
def _start_http_server() -> None:
    """Run uvicorn in a dedicated thread with its own event loop."""
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=settings.PORT,
        log_level=settings.LOG_LEVEL.lower(),
        access_log=False,
    )


# ─────────────────────────────────────────────────────────────────────────────
# NATS subscriber — runs in the main asyncio event loop
# ─────────────────────────────────────────────────────────────────────────────
async def run_nats_subscriber() -> None:
    logger.info("Connecting to NATS servers: %s", settings.nats_server_list)

    async def _error_cb(e: Exception) -> None:
        logger.error("NATS error: %s", e)

    async def _disconnected_cb() -> None:
        logger.warning("NATS disconnected — will reconnect automatically")

    async def _reconnected_cb() -> None:
        logger.info("NATS reconnected")

    nc = await nats.connect(
        servers=settings.nats_server_list,
        reconnect_time_wait=2,
        max_reconnect_attempts=-1,
        error_cb=_error_cb,
        disconnected_cb=_disconnected_cb,
        reconnected_cb=_reconnected_cb,
    )
    logger.info("NATS connected")

    # ── Dependency wiring ────────────────────────────────────────────────────
    nats_client = NatsRequestClient(nc)
    encounter_adapter = EncounterNatsAdapter(nats_client)
    patient_adapter   = PatientNatsAdapter(nats_client)

    summary_uc   = GetSummaryUseCase(encounter_adapter, patient_adapter)
    outbreak_uc  = PredictOutbreakUseCase(encounter_adapter, patient_adapter)
    heatmap_uc   = GetHeatmapUseCase(encounter_adapter, patient_adapter)
    incidence_uc = GetIncidenceStatisticsUseCase(encounter_adapter)
    trends_uc    = GetTrendsUseCase(encounter_adapter)
    clusters_uc  = GetClustersUseCase(encounter_adapter, patient_adapter)

    handlers = EpidemiologyHandlers(
        nc=nc,
        summary_uc=summary_uc,
        outbreak_uc=outbreak_uc,
        heatmap_uc=heatmap_uc,
        incidence_uc=incidence_uc,
        trends_uc=trends_uc,
        clusters_uc=clusters_uc,
    )
    await handlers.register_all()
    logger.info("Epidemiology-MS NATS subscriber is ready — all handlers registered.")

    # ── Keep alive until shutdown ────────────────────────────────────────────
    stop_event = asyncio.Event()

    def _shutdown(*_: object) -> None:
        logger.info("Shutdown signal received.")
        loop = asyncio.get_event_loop()
        loop.call_soon_threadsafe(stop_event.set)

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, _shutdown)
        except (NotImplementedError, OSError):
            signal.signal(sig, _shutdown)

    await stop_event.wait()
    logger.info("Draining NATS connection...")
    await nc.drain()
    logger.info("NATS connection closed.")


# ─────────────────────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    # Start HTTP health server in a background daemon thread
    http_thread = threading.Thread(
        target=_start_http_server,
        name="uvicorn-health",
        daemon=True,
    )
    http_thread.start()
    logger.info("HTTP health server starting on port %d (background thread)", settings.PORT)

    # Run the NATS subscriber in the main async loop
    try:
        asyncio.run(run_nats_subscriber())
    except KeyboardInterrupt:
        pass
    finally:
        logger.info("Epidemiology-MS stopped.")
        sys.exit(0)


