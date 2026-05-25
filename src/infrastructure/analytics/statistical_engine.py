"""
Statistical engine for epidemiological anomaly detection.
Implements z-score analysis, moving averages, and threshold-based outbreak detection.
"""
from typing import Dict, List, Optional, Tuple
import numpy as np
from datetime import datetime, timedelta
from collections import defaultdict

from src.domain.entities.encounter_record import EncounterRecord
from src.domain.entities.outbreak_prediction import OutbreakAlert


def _risk_level(z_score: float) -> str:
    if z_score >= 3.0:
        return "CRITICAL"
    if z_score >= 2.0:
        return "HIGH"
    if z_score >= 1.5:
        return "MODERATE"
    return "LOW"


def build_weekly_series(
    encounters: List[EncounterRecord],
    disease_key: str,
) -> Dict[str, int]:
    """
    Returns an ordered dict of { ISO-week-label: case_count } for a given disease keyword.
    disease_key is matched case-insensitively against diagnosis description or ICD code.
    """
    week_counts: Dict[str, int] = defaultdict(int)
    key_lower = disease_key.lower()

    for enc in encounters:
        for diag in enc.diagnoses:
            match = key_lower in diag.description.lower() or (
                diag.code and key_lower in diag.code.lower()
            )
            if match:
                iso_week = enc.encounter_date.strftime("%G-W%V")
                week_counts[iso_week] += 1

    return dict(sorted(week_counts.items()))


def build_daily_series(
    encounters: List[EncounterRecord],
    disease_key: str,
) -> Dict[str, int]:
    """Returns { YYYY-MM-DD: count } for a given disease keyword."""
    daily: Dict[str, int] = defaultdict(int)
    key_lower = disease_key.lower()

    for enc in encounters:
        for diag in enc.diagnoses:
            match = key_lower in diag.description.lower() or (
                diag.code and key_lower in diag.code.lower()
            )
            if match:
                day_key = enc.encounter_date.strftime("%Y-%m-%d")
                daily[day_key] += 1

    return dict(sorted(daily.items()))


def simple_moving_average(series: List[float], window: int = 4) -> List[float]:
    """Returns SMA for each position in series (pads with mean for early positions)."""
    if not series:
        return []
    result = []
    for i in range(len(series)):
        start = max(0, i - window + 1)
        result.append(float(np.mean(series[start:i + 1])))
    return result


def detect_outbreaks_zscore(
    encounters: List[EncounterRecord],
    disease_keys: List[str],
    baseline_weeks: int = 12,
    z_threshold: float = 1.5,
) -> List[OutbreakAlert]:
    """
    For each disease key, compute weekly case counts, derive mean/std over the
    baseline period, and flag the most recent week as an outbreak if Z-score
    exceeds the threshold.
    """
    alerts: List[OutbreakAlert] = []

    for key in disease_keys:
        series = build_weekly_series(encounters, key)
        if not series:
            continue

        counts = list(series.values())
        if len(counts) < 2:
            continue

        # Use all-but-last weeks as baseline
        baseline = counts[:-1][-baseline_weeks:]
        current = counts[-1]

        mean = float(np.mean(baseline)) if baseline else 0.0
        std = float(np.std(baseline)) if len(baseline) > 1 else 0.0

        if std < 1e-9:
            # No variance — skip unless current is clearly elevated
            if current > mean * 2:
                z_score = 2.0
            else:
                continue
        else:
            z_score = (current - mean) / std

        if z_score >= z_threshold:
            confidence = min(1.0, z_score / 4.0)
            alerts.append(
                OutbreakAlert(
                    disease_key=key,
                    risk_level=_risk_level(z_score),
                    current_cases=int(current),
                    expected_cases=round(mean, 2),
                    z_score=round(z_score, 3),
                    confidence=round(confidence, 3),
                )
            )

    return sorted(alerts, key=lambda a: a.z_score, reverse=True)


def compute_incidence_by_period(
    encounters: List[EncounterRecord],
    start_date: Optional[datetime],
    end_date: Optional[datetime],
    granularity: str = "week",  # "day" | "week" | "month"
) -> Dict[str, Dict[str, int]]:
    """
    Returns { disease_description: { period_label: count } } for the given date range.
    Aggregates all unique diagnosis descriptions found in the period.
    """
    filtered = [
        e for e in encounters
        if (start_date is None or e.encounter_date >= start_date)
        and (end_date is None or e.encounter_date <= end_date)
    ]

    counts: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))

    for enc in filtered:
        if granularity == "day":
            period = enc.encounter_date.strftime("%Y-%m-%d")
        elif granularity == "month":
            period = enc.encounter_date.strftime("%Y-%m")
        else:  # week
            period = enc.encounter_date.strftime("%G-W%V")

        for diag in enc.diagnoses:
            label = diag.code if diag.code else diag.description[:50]
            counts[label][period] += 1

    return {k: dict(sorted(v.items())) for k, v in counts.items()}


def top_diseases(
    encounters: List[EncounterRecord],
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    top_n: int = 10,
) -> List[Tuple[str, int]]:
    """Returns the top-N diseases by total case count within the given period."""
    filtered = [
        e for e in encounters
        if (start_date is None or e.encounter_date >= start_date)
        and (end_date is None or e.encounter_date <= end_date)
    ]

    counts: Dict[str, int] = defaultdict(int)
    for enc in filtered:
        for diag in enc.diagnoses:
            label = diag.code if diag.code else diag.description[:50]
            counts[label] += 1

    return sorted(counts.items(), key=lambda x: x[1], reverse=True)[:top_n]
