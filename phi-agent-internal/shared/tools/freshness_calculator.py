from __future__ import annotations

"""
Server-side freshness / staleness metrics for lineage table metadata.

Root cause of P2 Issue 6: the LLM prompt requested freshness analysis but
only provided raw ISO timestamp strings.  The LLM has no reliable access to
the current time, so it either skipped the analysis entirely or generated
hallucinated values.

This module computes relative freshness metrics at the exact moment the
workflow runs (using the ``run_start_utc`` timestamp from the orchestrator)
and injects them into the LLM prompt as ``precomputed_freshness``.  The
prompt explicitly instructs the model to use these pre-computed values
rather than attempting to derive them from raw timestamps.
"""

import logging
from datetime import datetime, timezone
from typing import Any

log = logging.getLogger(__name__)

# Per-dataset-layer default SLA thresholds (hours).
# Tables whose last-modified timestamp is older than the threshold are considered stale.
# These values are conservative defaults; future work can read SLAs from table metadata.
_STALE_THRESHOLD_HOURS: dict[str, float] = {
    "landing_layer": 25.0,    # Raw ingestion: expected daily (24h + 1h tolerance)
    "raw_layer":     25.0,    # Alias used in some environments
    "trusted_layer": 26.0,    # Cleansed: runs shortly after landing
    "silver_layer":  26.0,    # Alias
    "analytics_layer": 48.0,  # Aggregated: may run every two days
    "gold_layer":    48.0,    # Alias
    "default":       48.0,    # Catch-all
}

# Freshness grade thresholds (relative to the layer's stale threshold)
_FRESH_GRADE_THRESHOLDS: dict[str, float] = {
    "EXCELLENT": 0.25,  # Updated within 25 % of threshold
    "GOOD":      0.50,  # Updated within 50 % of threshold
    "FAIR":      0.75,  # Updated within 75 % of threshold
    "POOR":      1.00,  # Updated within 100 % of threshold (still not stale)
    # Anything beyond threshold → STALE
}


# ──────────────────────────────────────────────────────────────────────────────
# Timestamp parsing
# ──────────────────────────────────────────────────────────────────────────────

def parse_timestamp(ts_str: str | None) -> datetime | None:
    """Parse a timestamp string in any of the formats BigQuery returns.

    Handles:
    - ``2026-05-07 12:06:57.452000+00:00``  (space-separated, with microseconds)
    - ``2026-05-07 12:06:57+00:00``          (space-separated, no microseconds)
    - ``2026-05-07T12:06:57.452000+00:00``   (ISO 8601 with T)
    - ``2026-05-07T12:06:57Z``               (ISO 8601 with Z suffix)
    - Fallback via ``datetime.fromisoformat``
    """
    if not isinstance(ts_str, str) or not ts_str.strip():
        return None

    ts_str = ts_str.strip()

    for fmt in (
        "%Y-%m-%d %H:%M:%S.%f%z",
        "%Y-%m-%d %H:%M:%S%z",
        "%Y-%m-%dT%H:%M:%S.%f%z",
        "%Y-%m-%dT%H:%M:%S%z",
    ):
        try:
            return datetime.strptime(ts_str, fmt)
        except ValueError:
            continue

    # Last resort: fromisoformat with Z → +00:00 replacement
    try:
        return datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
    except ValueError:
        log.debug("parse_timestamp: could not parse %r", ts_str)
        return None


# ──────────────────────────────────────────────────────────────────────────────
# Core computation
# ──────────────────────────────────────────────────────────────────────────────

def _freshness_grade(hours: float, threshold_hours: float) -> str:
    if hours > threshold_hours:
        return "STALE"
    ratio = hours / threshold_hours if threshold_hours > 0 else 1.0
    for grade, limit in _FRESH_GRADE_THRESHOLDS.items():
        if ratio <= limit:
            return grade
    return "POOR"


def _layer_threshold(table_key: str) -> float:
    """Infer SLA threshold from the dataset part of ``project.dataset.table``."""
    parts = table_key.split(".")
    dataset = parts[-2] if len(parts) >= 2 else ""
    return _STALE_THRESHOLD_HOURS.get(dataset, _STALE_THRESHOLD_HOURS["default"])


def compute_freshness_metrics(
    lineage_data: dict[str, Any],
    reference_time: datetime | str | None = None,
) -> dict[str, Any]:
    """Pre-compute freshness / staleness metrics for all tables in lineage_tables_metadata.

    Args:
        lineage_data:    Full lineage data dict (must contain ``lineage_tables_metadata``).
        reference_time:  The analysis run start time — either a ``datetime`` object or an
                         ISO string.  Defaults to ``datetime.now(timezone.utc)`` which is
                         only used when the function is called outside the orchestrator
                         (e.g. in tests or direct invocations).  In normal workflow
                         execution the orchestrator passes ``run_start_utc``.

    Returns a dict:
    ───────────────
    computed_at      — ISO timestamp of when this computation ran
    reference_time   — The run-start timestamp used as "now" for relative calculations
    tables           — Per-table freshness dict (see below)
    stale_tables     — Sorted list of table keys that are stale
    fresh_tables     — Sorted list of table keys that are fresh
    freshest_table   — Table key with the smallest hours_since_update
    stalest_table    — Table key with the largest hours_since_update
    stale_count      — Number of stale tables
    total_count      — Total tables evaluated

    Each entry in ``tables[key]``:
    ───────────────────────────────
    created              — ISO string or None
    modified             — ISO string or None
    hours_since_update   — float (hours since last modification) or None if unknown
    days_since_update    — float or None
    stale_threshold_hours — float (SLA for this layer)
    is_stale             — bool or None (None = unknown)
    staleness_label      — "fresh" | "stale" | "unknown"
    freshness_grade      — "EXCELLENT" | "GOOD" | "FAIR" | "POOR" | "STALE" | "UNKNOWN"
    error                — present only if the metadata entry had an error
    """
    # Resolve reference time
    if reference_time is None:
        ref = datetime.now(timezone.utc)
        log.debug("compute_freshness_metrics: no reference_time given, using now().")
    elif isinstance(reference_time, str):
        ref = datetime.fromisoformat(reference_time.replace("Z", "+00:00"))
    else:
        ref = reference_time

    # Ensure tz-aware
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=timezone.utc)

    ltm = lineage_data.get("lineage_tables_metadata", {})
    if not ltm:
        log.warning(
            "compute_freshness_metrics: lineage_tables_metadata is empty — "
            "no freshness metrics can be computed."
        )
        return {
            "computed_at": datetime.now(timezone.utc).isoformat(),
            "reference_time": ref.isoformat(),
            "tables": {},
            "stale_tables": [],
            "fresh_tables": [],
            "freshest_table": None,
            "stalest_table": None,
            "stale_count": 0,
            "total_count": 0,
        }

    tables: dict[str, Any] = {}
    stale_tables: list[str] = []
    fresh_tables: list[str] = []

    for table_key, entry in ltm.items():
        threshold = _layer_threshold(table_key)

        if "error" in entry:
            tables[table_key] = {
                "created": None,
                "modified": None,
                "hours_since_update": None,
                "days_since_update": None,
                "stale_threshold_hours": threshold,
                "is_stale": None,
                "staleness_label": "unknown",
                "freshness_grade": "UNKNOWN",
                "error": entry["error"],
            }
            continue

        metadata = entry.get("metadata", {})
        created_ts = parse_timestamp(metadata.get("created"))
        modified_ts = parse_timestamp(metadata.get("modified"))

        if modified_ts is None:
            tables[table_key] = {
                "created": created_ts.isoformat() if created_ts else None,
                "modified": metadata.get("modified"),
                "hours_since_update": None,
                "days_since_update": None,
                "stale_threshold_hours": threshold,
                "is_stale": None,
                "staleness_label": "unknown",
                "freshness_grade": "UNKNOWN",
            }
            log.debug(
                "compute_freshness_metrics: could not parse modified timestamp for %s: %r",
                table_key, metadata.get("modified")
            )
            continue

        hours_since = (ref - modified_ts).total_seconds() / 3600.0
        days_since = hours_since / 24.0
        is_stale = hours_since > threshold
        grade = _freshness_grade(hours_since, threshold)

        tables[table_key] = {
            "created": created_ts.isoformat() if created_ts else None,
            "modified": modified_ts.isoformat(),
            "hours_since_update": round(hours_since, 2),
            "days_since_update": round(days_since, 2),
            "stale_threshold_hours": threshold,
            "is_stale": is_stale,
            "staleness_label": "stale" if is_stale else "fresh",
            "freshness_grade": grade,
        }

        if is_stale:
            stale_tables.append(table_key)
        else:
            fresh_tables.append(table_key)

    # Summary stats
    known_hours = {k: v["hours_since_update"] for k, v in tables.items() if v.get("hours_since_update") is not None}
    freshest = min(known_hours, key=lambda k: known_hours[k]) if known_hours else None
    stalest  = max(known_hours, key=lambda k: known_hours[k]) if known_hours else None

    log.info(
        "compute_freshness_metrics: %d tables evaluated, %d stale, %d fresh, %d unknown. "
        "Freshest: %s (%.1fh), Stalest: %s (%.1fh).",
        len(tables),
        len(stale_tables),
        len(fresh_tables),
        len(tables) - len(stale_tables) - len(fresh_tables),
        freshest, known_hours.get(freshest, 0) if freshest else 0,
        stalest,  known_hours.get(stalest, 0)  if stalest  else 0,
    )

    return {
        "computed_at": datetime.now(timezone.utc).isoformat(),
        "reference_time": ref.isoformat(),
        "tables": tables,
        "stale_tables": sorted(stale_tables),
        "fresh_tables": sorted(fresh_tables),
        "freshest_table": freshest,
        "stalest_table": stalest,
        "stale_count": len(stale_tables),
        "total_count": len(tables),
    }


