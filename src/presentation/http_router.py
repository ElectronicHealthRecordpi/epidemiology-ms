"""
FastAPI HTTP router — health check and service info endpoints.
Allows container orchestrators and monitoring tools to verify liveness.
"""
from datetime import datetime

from fastapi import APIRouter

router = APIRouter(prefix="/health", tags=["health"])


@router.get("")
async def health_check():
    return {
        "status": "ok",
        "service": "epidemiology-ms",
        "timestamp": datetime.utcnow().isoformat() + "Z",
    }


@router.get("/info")
async def service_info():
    return {
        "service": "epidemiology-ms",
        "version": "1.0.0",
        "transport": "NATS",
        "endpoints": [
            "epidemiology.get-summary",
            "epidemiology.predict-outbreak",
            "epidemiology.get-heatmap",
            "epidemiology.get-incidence-stats",
            "epidemiology.get-trends",
            "epidemiology.get-clusters",
        ],
    }
