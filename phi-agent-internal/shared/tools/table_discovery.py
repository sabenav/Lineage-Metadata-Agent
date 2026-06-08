from __future__ import annotations

"""BigQuery metadata discovery tool functions."""

from typing import Any


def discover_datasets(*, project_id: str, limit: int = 500) -> list[dict[str, Any]]:
    from google.cloud import bigquery

    client = bigquery.Client(project=project_id)
    datasets = list(client.list_datasets(project=project_id, max_results=limit))
    return [
        {
            "dataset_id": dataset.dataset_id,
            "project": dataset.project,
            "full_dataset_id": dataset.full_dataset_id,
        }
        for dataset in sorted(datasets, key=lambda item: item.dataset_id.lower())
    ]


def discover_tables(
    *,
    project_id: str,
    dataset: str,
    limit: int = 500,
) -> list[dict[str, Any]]:
    from google.cloud import bigquery

    client = bigquery.Client(project=project_id)
    query = f"""
        SELECT
          table_name,
          table_type,
          creation_time
        FROM `{project_id}.{dataset}.INFORMATION_SCHEMA.TABLES`
        ORDER BY creation_time DESC
        LIMIT @limit
    """
    job_config = bigquery.QueryJobConfig(
        query_parameters=[
            bigquery.ScalarQueryParameter("limit", "INT64", limit),
        ]
    )
    rows = client.query(query, job_config=job_config).result()
    return [dict(row.items()) for row in rows]


