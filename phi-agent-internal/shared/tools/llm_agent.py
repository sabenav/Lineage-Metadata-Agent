from __future__ import annotations

"""LLM analysis tool functions.

Changes from original:
  P1-ISSUE-1: Added diagnostics in build_analysis_prompt() to surface missing
  lineage_tables_metadata early — before the LLM call — so the problem is caught
  even if the preprocessing fix has not yet propagated to all code paths.
"""

import logging
from typing import Any

log = logging.getLogger(__name__)


def build_analysis_prompt(
    lineage_data: dict[str, Any],
    *,
    correction: str | None = None,
    domain_context: str = "",
) -> str:
    """Build the analysis prompt and log metadata coverage diagnostics.

    FIX P1-ISSUE-1 (diagnostic): Logs a WARNING if lineage_tables_metadata is
    missing or empty so that monitoring can detect the problem even in production
    environments where the root cause (preprocessing dropping the key) may have
    been partially fixed.
    """
    from attestation import build_prompt

    # ── Diagnostic: validate metadata coverage before building prompt ─────────
    ltm = lineage_data.get("lineage_tables_metadata", {}) if isinstance(lineage_data, dict) else {}
    ltm_count = len(ltm)
    ltm_with_data = sum(1 for v in ltm.values() if isinstance(v, dict) and "metadata" in v)
    ltm_errors = ltm_count - ltm_with_data

    has_dag = bool(lineage_data.get("precomputed_dag_analysis")) if isinstance(lineage_data, dict) else False
    has_freshness = bool(lineage_data.get("precomputed_freshness")) if isinstance(lineage_data, dict) else False

    log.info(
        "build_analysis_prompt diagnostics: "
        "metadata_table_count=%d, tables_with_full_metadata=%d, tables_with_errors=%d, "
        "precomputed_dag=%s, precomputed_freshness=%s",
        ltm_count, ltm_with_data, ltm_errors,
        "yes" if has_dag else "NO",
        "yes" if has_freshness else "NO",
    )

    if ltm_count == 0:
        log.warning(
            "build_analysis_prompt: lineage_tables_metadata is EMPTY. "
            "The LLM will not have per-table metadata (descriptions, row counts, column schemas, "
            "timestamps) and will likely produce hallucinated 'missing metadata' findings. "
            "ROOT CAUSE: preprocess_lineage() was not propagating lineage_tables_metadata. "
            "VERIFY: preprocessing_agent.py has been updated with the P1-ISSUE-1 fix."
        )
    elif ltm_errors > 0:
        log.warning(
            "build_analysis_prompt: %d of %d tables in lineage_tables_metadata have errors "
            "(metadata fetch failed at ingestion time). The LLM will have partial metadata.",
            ltm_errors, ltm_count,
        )

    if not has_dag:
        log.warning(
            "build_analysis_prompt: precomputed_dag_analysis is missing. "
            "The LLM will construct dependency chains from raw edges (may produce flattened paths). "
            "VERIFY: workflow._enrich_preprocessed() is being called before _run_analysis_with_recovery()."
        )

    if not has_freshness:
        log.warning(
            "build_analysis_prompt: precomputed_freshness is missing. "
            "The LLM will not have staleness metrics and may skip freshness analysis. "
            "VERIFY: workflow._enrich_preprocessed() is being called before _run_analysis_with_recovery()."
        )

    # ── Build prompt ──────────────────────────────────────────────────────────
    prompt = build_prompt(lineage_data, domain_context=domain_context)
    if correction:
        prompt = f"{prompt}\n\n{correction}"

    # ── Post-build diagnostics ────────────────────────────────────────────────
    prompt_chars = len(prompt)
    # Rough token estimate: ~4 chars per token for English/JSON mixed content
    token_estimate = prompt_chars // 4
    log.info(
        "build_analysis_prompt: prompt built, chars=%d, token_estimate~=%d.",
        prompt_chars, token_estimate,
    )

    return prompt


def analyze_lineage(
    lineage_data: dict[str, Any],
    *,
    project_id: str,
    location: str,
    model_name: str,
    max_output_tokens: int = 32768,
    correction: str | None = None,
    domain_context: str = "",
    _prebuilt_prompt: str | None = None,
) -> str:
    """Call the Vertex AI LLM with the given lineage data and return the raw response.

    max_output_tokens: passed directly to call_vertex_ai().  Raised from the old
    default of 8192 → 32768 to prevent JSON truncation on large lineage graphs.
    Gemini 2.5 Pro supports up to 65536 output tokens.
    """
    from attestation import call_vertex_ai

    # Use a pre-built prompt if supplied (avoids a redundant build when the caller
    # already constructed the prompt for debug logging).
    prompt = _prebuilt_prompt if _prebuilt_prompt is not None else build_analysis_prompt(
        lineage_data, correction=correction, domain_context=domain_context
    )

    return call_vertex_ai(
        prompt,
        project_id=project_id,
        location=location,
        model_name=model_name,
        max_output_tokens=max_output_tokens,
    )


