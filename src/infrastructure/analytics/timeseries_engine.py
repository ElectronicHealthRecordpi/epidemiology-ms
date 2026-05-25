"""
Time-series analysis engine for epidemiological trend detection.
Computes linear trends, growth rates, and period-over-period comparisons.
"""
from typing import Dict, List, Optional, Tuple
import numpy as np
from datetime import datetime

from src.domain.entities.encounter_record import EncounterRecord
from src.infrastructure.analytics.statistical_engine import (
    build_daily_series,
    build_weekly_series,
    simple_moving_average,
)


def compute_trend_slope(values: List[float]) -> float:
    """Returns the linear regression slope (cases per period) for the series."""
    if len(values) < 2:
        return 0.0
    x = np.arange(len(values), dtype=float)
    y = np.array(values, dtype=float)
    coeffs = np.polyfit(x, y, 1)
    return float(coeffs[0])


def trend_direction(slope: float, mean: float) -> str:
    """Classifies trend as RISING, FALLING, or STABLE."""
    if mean < 1e-9:
        return "STABLE"
    relative = slope / mean
    if relative > 0.05:
        return "RISING"
    if relative < -0.05:
        return "FALLING"
    return "STABLE"


def build_trend_response(
    encounters: List[EncounterRecord],
    disease_key: str,
    granularity: str = "week",
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
) -> dict:
    """
    Builds a full trend analysis response for a given disease and granularity.
    Returns a structured dict ready to be serialized and returned via NATS.
    """
    filtered = [
        e for e in encounters
        if (start_date is None or e.encounter_date >= start_date)
        and (end_date is None or e.encounter_date <= end_date)
    ]

    if granularity == "day":
        series = build_daily_series(filtered, disease_key)
    else:
        series = build_weekly_series(filtered, disease_key)

    if not series:
        return {
            "diseaseKey": disease_key,
            "granularity": granularity,
            "dataPoints": [],
            "movingAverage": [],
            "slope": 0.0,
            "trend": "STABLE",
            "totalCases": 0,
        }

    labels = list(series.keys())
    values = [float(v) for v in series.values()]
    ma = simple_moving_average(values, window=4)
    slope = compute_trend_slope(values)
    mean_val = float(np.mean(values)) if values else 0.0

    data_points = [
        {"period": lbl, "cases": int(val), "movingAvg": round(ma[i], 2)}
        for i, (lbl, val) in enumerate(zip(labels, values))
    ]

    return {
        "diseaseKey": disease_key,
        "granularity": granularity,
        "dataPoints": data_points,
        "slope": round(slope, 4),
        "trend": trend_direction(slope, mean_val),
        "totalCases": int(sum(values)),
        "averageCasesPerPeriod": round(mean_val, 2),
    }


def multi_disease_trends(
    encounters: List[EncounterRecord],
    disease_keys: List[str],
    granularity: str = "week",
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
) -> List[dict]:
    """Returns trend analysis for multiple diseases."""
    return [
        build_trend_response(encounters, key, granularity, start_date, end_date)
        for key in disease_keys
    ]
