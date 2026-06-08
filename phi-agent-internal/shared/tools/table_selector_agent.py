from __future__ import annotations

"""Table selector tool functions.

The first version keeps selection deterministic: explicit request values win.
Future GCP metadata discovery or LLM-based ranking can plug into this contract.
"""

from dataclasses import dataclass


@dataclass
class SelectedTable:
    project_id: str
    dataset: str
    table: str
    reason: str


def select_table(
    *,
    project_id: str,
    dataset: str | None,
    table: str | None,
    lineage_file: str | None = None,
) -> SelectedTable | None:
    if lineage_file:
        return None
    if not dataset or not table:
        raise ValueError("dataset and table are required when lineage_file is not provided.")
    return SelectedTable(
        project_id=project_id,
        dataset=dataset,
        table=table,
        reason="Explicit dataset/table input from workflow request.",
    )


