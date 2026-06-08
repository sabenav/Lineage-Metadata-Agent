from __future__ import annotations

"""Data ingestion tool functions for lineage analysis."""

import json
from pathlib import Path
from typing import Any

def load_lineage_from_file(lineage_file: str) -> dict[str, Any]:
    with open(lineage_file, encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError("Lineage file must contain a JSON object.")
    return data


def ingest_lineage(
    *,
    project_id: str,
    location: str,
    dataset: str,
    table: str,
    lineage_file: str | None = None,
    save_lineage: str | None = None,
) -> dict[str, Any]:
    if lineage_file:
        lineage_data = load_lineage_from_file(lineage_file)
    else:
        from attestation import fetch_lineage_data

        lineage_data = fetch_lineage_data(project_id, location, dataset, table)

    if save_lineage:
        Path(save_lineage).write_text(json.dumps(lineage_data, indent=2), encoding="utf-8")

    return lineage_data


