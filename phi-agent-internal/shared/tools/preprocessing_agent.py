from __future__ import annotations

"""Preprocessing tool functions for lineage payloads."""

import logging
from copy import deepcopy
from typing import Any

log = logging.getLogger(__name__)


def preprocess_lineage(
    lineage_data: dict[str, Any],
    *,
    max_chunk_chars: int = 45000,
) -> dict[str, Any]:
    normalized = deepcopy(lineage_data)
    normalized.setdefault("lineage", [])
    normalized.setdefault("metadata", {})
    normalized.setdefault("columns", [])

    edges = normalized.get("lineage", [])
    chunks: list[dict[str, Any]] = []
    current_edges: list[dict[str, Any]] = []
    current_size = 0

    for edge in edges:
        edge_size = len(str(edge))
        if current_edges and current_size + edge_size > max_chunk_chars:
            chunks.append(_build_chunk(normalized, current_edges, max_chunk_chars))
            current_edges = []
            current_size = 0
        current_edges.append(edge)
        current_size += edge_size

    if current_edges or not chunks:
        chunks.append(_build_chunk(normalized, current_edges, max_chunk_chars))

    # FIX P1-ISSUE-1: lineage_tables_metadata must be preserved in the preprocessed output
    # so that build_prompt() can serialize per-table metadata (descriptions, row counts,
    # timestamps, column schemas) into the LLM prompt. Dropping it here caused the LLM to
    # report "metadata not available" for every table except the primary one.
    # Also handle None explicitly (deepcopy of None-valued key).
    ltm = normalized.get("lineage_tables_metadata") or {}
    ltm_count = len(ltm)
    ltm_with_data = sum(1 for v in ltm.values() if isinstance(v, dict) and "metadata" in v)
    log.info(
        "preprocess_lineage: preserving lineage_tables_metadata with %d tables "
        "(%d with full metadata, %d with errors/missing).",
        ltm_count, ltm_with_data, ltm_count - ltm_with_data,
    )
    if ltm_count == 0:
        log.warning(
            "preprocess_lineage: lineage_tables_metadata is EMPTY in the input. "
            "The LLM will not have per-table metadata. "
            "Verify that data_agent.ingest_lineage() fetched lineage_tables_metadata correctly."
        )

    return {
        "table": normalized.get("table"),
        "metadata": normalized.get("metadata", {}),
        "columns": normalized.get("columns", []),
        # FIXED: was missing; caused LLM metadata loss
        "lineage_tables_metadata": ltm,
        "chunks": chunks,
        "lineage_edge_count": len(edges),
        "chunk_count": len(chunks),
        "max_chunk_chars": max_chunk_chars,
        "complexity": _complexity(len(edges), len(normalized.get("columns", []))),
        # Diagnostics — consumed by observability tooling
        "_diagnostics": {
            "metadata_table_count": ltm_count,
            "metadata_tables_with_data": ltm_with_data,
            "column_count": len(normalized.get("columns", [])),
            "edge_count": len(edges),
            "chunk_count": len(chunks),
        },
    }


def fixed_size_preprocess_fallback(
    lineage_data: dict[str, Any],
    *,
    max_edges_per_chunk: int = 50,
    max_chunk_chars: int = 45000,
) -> dict[str, Any]:
    normalized = deepcopy(lineage_data)
    edges = normalized.get("lineage", [])
    chunks = [
        _build_chunk(normalized, edges[idx : idx + max_edges_per_chunk], max_chunk_chars)
        for idx in range(0, len(edges), max_edges_per_chunk)
    ]
    if not chunks:
        chunks = [_build_chunk(normalized, [], max_chunk_chars)]

    # FIX P1-ISSUE-1: same fix as preprocess_lineage — preserve lineage_tables_metadata
    ltm = normalized.get("lineage_tables_metadata", {})
    log.info(
        "fixed_size_preprocess_fallback: preserving lineage_tables_metadata with %d tables.",
        len(ltm),
    )

    return {
        "table": normalized.get("table"),
        "metadata": normalized.get("metadata", {}),
        "columns": normalized.get("columns", []),
        # FIXED: was missing in fallback path too
        "lineage_tables_metadata": ltm,
        "chunks": chunks,
        "lineage_edge_count": len(edges),
        "chunk_count": len(chunks),
        "max_chunk_chars": max_chunk_chars,
        "complexity": _complexity(len(edges), len(normalized.get("columns", []))),
        "fallback_used": "fixed_size_preprocessing",
    }


def _build_chunk(base: dict[str, Any], edges: list[dict[str, Any]], max_chunk_chars: int) -> dict[str, Any]:
    return {
        "table": base.get("table"),
        "metadata": base.get("metadata", {}),
        "columns": base.get("columns", []),
        "lineage": edges,
        "max_chunk_chars": max_chunk_chars,
    }


def _complexity(edge_count: int, column_count: int) -> str:
    score = edge_count + max(column_count // 5, 0)
    if score >= 100:
        return "high"
    if score >= 25:
        return "medium"
    return "low"


