from __future__ import annotations

"""Validation tool functions for LLM lineage analysis output."""

import copy
import logging
from dataclasses import dataclass, field
from pathlib import Path
import json
import re
from typing import Any

log = logging.getLogger(__name__)

REQUIRED_KEYS = [
    "summary",
    "key_components",
    "dependency_analysis",
    "risk_assessment",
    "optimization_opportunities",
    "anomalies",
    "impact_analysis",
    "recommendations",
]

# ── Default values used when filling in missing top-level keys after JSON repair ──
_REQUIRED_KEY_DEFAULTS: dict[str, Any] = {
    "summary": {
        "total_nodes": 0,
        "total_edges": 0,
        "pipeline_stages": 0,
        "overall_health": "Unknown",
        "top_observations": ["[Analysis truncated — output token limit reached; section recovered by JSON repair]"],
    },
    "key_components": {"source_systems": [], "transformation_layers": [], "output_layers": []},
    "dependency_analysis": {"critical_chains": [], "fan_out_nodes": [], "fan_in_nodes": []},
    "risk_assessment": [],
    "optimization_opportunities": [],
    "anomalies": [],
    "impact_analysis": {
        "blast_radius": "Unknown",
        "affected_dashboards": [],
        "upstream_count": 0,
        "downstream_count": 0,
    },
    "recommendations": [],
    "metadata": {
        "analysis_timestamp": "SYSTEM_WILL_INJECT",
        "lineage_tool_source": "GCP Data Lineage + BigQuery",
        "primary_table": "",
        "analysis_goals": [],
    },
}


def _repair_truncated_json(raw_text: str) -> dict[str, Any] | None:
    """Attempt to salvage a valid JSON dict from an LLM response that was truncated
    by hitting the output token limit.

    The typical failure mode is ``json.JSONDecodeError: Unterminated string starting
    at line N column C (char K)``.  This means the model was mid-way through writing
    a string value when the token budget ran out.  The strategy:

    1. Strip markdown fences (```json … ```).
    2. Return immediately if the JSON is already valid.
    3. Scan the text character-by-character tracking open containers (``{`` / ``[``)
       and safe truncation points (the position of each ``,`` that separates complete
       JSON values).
    4. Try truncation candidates from the *end* (keeping the most content) working
       backwards, closing remaining open brackets/braces, and attempting a parse at
       each candidate.
    5. Return the first successfully parsed dict, or ``None`` if no candidate worked.

    Missing required top-level keys are NOT filled here — callers should call
    ``_fill_missing_required_keys()`` on the result before validation.
    """
    clean = re.sub(r"^```(?:json)?\s*", "", raw_text.strip(), flags=re.IGNORECASE)
    clean = re.sub(r"\s*```$", "", clean).strip()

    # Fast path: already valid
    try:
        result = json.loads(clean)
        if isinstance(result, dict):
            return result
    except json.JSONDecodeError:
        pass

    # Scan for safe truncation candidates: positions of commas that separate complete
    # JSON values, and the open-container stack at that point.
    in_string = False
    escape_next = False
    depth_stack: list[str] = []  # '{' or '['
    candidates: list[tuple[int, list[str]]] = []  # (char_index, depth_stack_copy)

    for i, c in enumerate(clean):
        if escape_next:
            escape_next = False
            continue
        if in_string:
            if c == "\\":
                escape_next = True
            elif c == '"':
                in_string = False
            continue

        if c == '"':
            in_string = True
        elif c in "{[":
            depth_stack.append(c)
        elif c in "}]":
            if depth_stack:
                depth_stack.pop()
        elif c == ",":
            # After a comma the previous value is complete — safe truncation point.
            candidates.append((i, list(depth_stack)))

    if not candidates:
        log.debug("_repair_truncated_json: no safe truncation candidates found.")
        return None

    # Try from most content (last candidate) down to least (first candidate)
    for trunc_i, open_stack in reversed(candidates):
        chunk = clean[:trunc_i]
        closing = "".join("}" if o == "{" else "]" for o in reversed(open_stack))
        attempt_text = chunk + closing
        try:
            result = json.loads(attempt_text)
            if isinstance(result, dict):
                log.info(
                    "_repair_truncated_json: successfully repaired at char %d/%d "
                    "(retained %.0f%% of response, closed %d open container(s)).",
                    trunc_i, len(clean),
                    100.0 * trunc_i / len(clean),
                    len(open_stack),
                )
                return result
        except json.JSONDecodeError:
            continue

    log.debug("_repair_truncated_json: all %d candidates exhausted without valid JSON.", len(candidates))
    return None


def _fill_missing_required_keys(analysis: dict[str, Any]) -> list[str]:
    """Fill in missing REQUIRED_KEYS with empty/stub defaults (in-place).

    Each call receives an independent deep-copy of the default so that mutating
    the returned value in one analysis dict cannot affect another.

    Returns the list of keys that were added so callers can surface warnings.
    """
    added: list[str] = []
    for key in REQUIRED_KEYS:
        if key not in analysis:
            # deep-copy so callers cannot share/mutate the default object
            analysis[key] = copy.deepcopy(_REQUIRED_KEY_DEFAULTS.get(key, []))
            added.append(key)
    return added


@dataclass
class ValidationResult:
    valid: bool
    analysis: dict[str, Any] | None = None
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def validate_request_payload(payload: Any) -> ValidationResult:
    errors: list[str] = []

    if not hasattr(payload, "project_id") or not payload.project_id:
        errors.append("project_id is required.")
    has_file = bool(getattr(payload, "lineage_file", None))
    has_table = bool(getattr(payload, "dataset", None) and getattr(payload, "table", None))
    if not has_file and not has_table:
        errors.append("Provide either lineage_file or both dataset and table.")
    if getattr(payload, "max_retries", 0) < 0:
        errors.append("max_retries must be zero or greater.")
    try:
        from shared.tools.report_templates import normalize_report_template

        normalize_report_template(getattr(payload, "report_template", None))
    except ValueError as exc:
        errors.append(str(exc))

    return ValidationResult(valid=not errors, errors=errors)


def validate_lineage_data(lineage_data: Any) -> ValidationResult:
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(lineage_data, dict):
        return ValidationResult(valid=False, errors=["Lineage data must be a JSON object."])

    if not isinstance(lineage_data.get("table"), str) or not lineage_data.get("table"):
        errors.append("Lineage data is missing table.")

    lineage = lineage_data.get("lineage")
    if not isinstance(lineage, list):
        errors.append("Lineage data must contain a lineage list.")
    else:
        for idx, edge in enumerate(lineage):
            if not isinstance(edge, dict):
                errors.append(f"Lineage edge {idx} is not an object.")
                continue
            if not edge.get("source") or not edge.get("target"):
                errors.append(f"Lineage edge {idx} must contain source and target.")
        if not lineage:
            warnings.append("Lineage graph is empty; report will be partial.")

    columns = lineage_data.get("columns", [])
    if columns is not None and not isinstance(columns, list):
        errors.append("columns must be a list when present.")

    return ValidationResult(valid=not errors, errors=errors, warnings=warnings)


def validate_preprocessed_lineage(preprocessed: Any) -> ValidationResult:
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(preprocessed, dict):
        return ValidationResult(valid=False, errors=["Preprocessed lineage must be an object."])

    chunks = preprocessed.get("chunks")
    if not isinstance(chunks, list) or not chunks:
        errors.append("Preprocessed lineage must contain at least one chunk.")
    else:
        for idx, chunk in enumerate(chunks):
            if not isinstance(chunk, dict):
                errors.append(f"Chunk {idx} is not an object.")
                continue
            if "lineage" not in chunk:
                errors.append(f"Chunk {idx} is missing lineage.")
            if len(json.dumps(chunk, default=str)) > preprocessed.get("max_chunk_chars", 45000) * 1.25:
                warnings.append(f"Chunk {idx} exceeds the target size.")

    if preprocessed.get("lineage_edge_count", 0) == 0:
        warnings.append("No lineage edges were available after preprocessing.")

    return ValidationResult(valid=not errors, errors=errors, warnings=warnings)


def _collect_lineage_nodes(lineage_data: dict[str, Any]) -> set[str]:
    """Collect all known node FQNs from the lineage data.

    FIX P1-ISSUE-2 (node set parity): previously only scanned ``lineage`` edges,
    missing nodes that appear in ``lineage_tables_metadata`` (e.g. downstream
    dashboard tables that are targets but whose edges are not all captured in the
    primary table's upstream/downstream BFS).

    This now mirrors ``attestation._extract_valid_nodes`` so the validation
    allowlist is consistent with the prompt allowlist.
    """
    nodes = set()
    table = lineage_data.get("table")
    if isinstance(table, str):
        nodes.add(table)

    # Edges from top-level lineage list
    for edge in lineage_data.get("lineage", []):
        if not isinstance(edge, dict):
            continue
        source = edge.get("source")
        target = edge.get("target")
        if isinstance(source, str):
            nodes.add(source)
        if isinstance(target, str):
            nodes.add(target)

    # FIXED: also include nodes from lineage_tables_metadata keys
    # (keys are "project.dataset.table"; convert to "bigquery:..." FQN form)
    for fqn_key in lineage_data.get("lineage_tables_metadata", {}):
        nodes.add(f"bigquery:{fqn_key}")

    # Also scan chunks in preprocessed form
    for chunk in lineage_data.get("chunks", []):
        if not isinstance(chunk, dict):
            continue
        for edge in chunk.get("lineage", []):
            if not isinstance(edge, dict):
                continue
            for k in ("source", "target"):
                val = edge.get(k)
                if isinstance(val, str):
                    nodes.add(val)

    return nodes


def _collect_output_nodes(value: Any) -> set[str]:
    found = set()
    if isinstance(value, dict):
        for key, nested in value.items():
            if key in {"node", "name", "location"} and isinstance(nested, str):
                if nested.startswith("bigquery:"):
                    found.add(nested)
            elif key in {
                "nodes",
                "affected_nodes",
                "dependents",
                "sources",
                "downstream_dependents",
            }:
                if isinstance(nested, list):
                    found.update(item for item in nested if isinstance(item, str) and item.startswith("bigquery:"))
            found.update(_collect_output_nodes(nested))
    elif isinstance(value, list):
        for item in value:
            found.update(_collect_output_nodes(item))
    return found


def _is_known_reference(node: str, source_nodes: set[str]) -> bool:
    """Return True if `node` is a recognised lineage reference.

    Three patterns are accepted:
    1. Exact match — the node is literally in the lineage graph.
    2. Prefix / ancestor reference — the LLM uses a dataset or project-level FQN
       (e.g. ``bigquery:project.dataset``) where a longer table-level FQN is known
       (``bigquery:project.dataset.table``).
    3. Sub-field reference — the LLM appends a field name to a known table FQN
       (e.g. ``bigquery:project.dataset.table.columns``).  This is not a real lineage
       node but it is not an invented table; accept it so the analysis is not rejected.
    """
    if node in source_nodes:
        return True
    # Pattern 2: node is a shorter prefix (ancestor) of a known node
    if any(src.startswith(node + ".") for src in source_nodes):
        return True
    # Pattern 3: node is a longer sub-field path rooted at a known node
    if any(node.startswith(src + ".") for src in source_nodes):
        return True
    return False


# ── P1 Issue 2: Hallucinated anomaly detection ────────────────────────────────

# Anomaly type strings that claim metadata is absent for a node.
# Comparison is performed case-insensitively after normalising underscores→spaces.
_MISSING_METADATA_ANOMALY_TYPES: frozenset[str] = frozenset({
    "missing metadata",
    "missing table metadata",
    "no metadata",
    "metadata not available",
    "undocumented table",
})


def _validate_anomaly_content(
    analysis: dict[str, Any],
    lineage_data: dict[str, Any],
) -> list[str]:
    """Cross-check anomaly content against ``lineage_tables_metadata``.

    Returns a list of *warning* strings (not hard errors) so the pipeline does
    not reject an otherwise valid analysis merely because a few anomalies are
    contradicted by the metadata.  The warnings are surfaced in the workflow
    result and in the debug log so they can be acted on.

    Checks implemented:
    1. "Missing Metadata" type anomaly for a table that HAS full metadata in
       ``lineage_tables_metadata`` — the anomaly is a hallucination.
    """
    warnings: list[str] = []
    ltm = lineage_data.get("lineage_tables_metadata", {})
    if not ltm:
        # Nothing to cross-check against — skip silently
        return warnings

    for anomaly in analysis.get("anomalies", []):
        if not isinstance(anomaly, dict):
            continue

        raw_type = anomaly.get("type", "")
        location = anomaly.get("location", "")
        anomaly_id = anomaly.get("anomaly_id", "?")

        # Normalise: lowercase, replace underscores with spaces, strip whitespace
        normalised_type = re.sub(r"[_\-]", " ", str(raw_type)).strip().lower()

        if normalised_type not in _MISSING_METADATA_ANOMALY_TYPES:
            continue

        # Strip "bigquery:" prefix to match the lineage_tables_metadata key format
        table_key = location.removeprefix("bigquery:") if isinstance(location, str) else ""
        if not table_key or table_key not in ltm:
            continue

        entry = ltm[table_key]
        if "error" in entry:
            # The metadata fetch failed — the anomaly may be legitimate
            continue

        meta = entry.get("metadata", {})
        has_description = bool(meta.get("description", "").strip())
        has_columns = bool(entry.get("columns"))
        has_row_count = meta.get("num_rows") is not None
        has_timestamps = meta.get("created") or meta.get("modified")

        if has_description or has_columns or has_row_count or has_timestamps:
            warning = (
                f"Anomaly {anomaly_id} (type={raw_type!r}) claims missing metadata at "
                f"{location!r}, but lineage_tables_metadata contains: "
                f"description={'present' if has_description else 'absent'}, "
                f"columns={len(entry.get('columns', []))}, "
                f"num_rows={meta.get('num_rows')}, "
                f"modified={meta.get('modified')!r}. "
                "This anomaly is likely a hallucination caused by insufficient context "
                "reaching the LLM. Verify P1-ISSUE-1 (metadata propagation) is fixed."
            )
            log.warning("validation_agent: %s", warning)
            warnings.append(warning)

    return warnings


_TRUNCATION_ERROR_PATTERNS = (
    "unterminated string",
    "expecting value",
    "expecting ','",
    "expecting ':'",
    "extra data",
)


def _is_truncation_error(exc_msg: str) -> bool:
    lower = exc_msg.lower()
    return any(p in lower for p in _TRUNCATION_ERROR_PATTERNS)


def validate_analysis(raw_text: str, lineage_data: dict[str, Any]) -> ValidationResult:
    """Parse and validate a raw LLM response string.

    FIX (output-token truncation): when the initial JSON parse fails with a
    truncation-style error (``Unterminated string``, ``Expecting value``, etc.),
    attempt automatic repair via ``_repair_truncated_json()``.  If repair succeeds,
    any top-level keys that were cut off are filled with empty stubs and the result
    is returned as valid with a descriptive warning (not an error), so the pipeline
    can use the best-effort analysis rather than falling back to the fully generic
    deterministic fallback.
    """
    errors: list[str] = []
    warnings: list[str] = []   # FIX P1-ISSUE-2: collect content-level warnings
    repaired = False

    try:
        analysis = _parse_response(raw_text)
    except json.JSONDecodeError as exc:
        if _is_truncation_error(str(exc)):
            # ── Attempt repair before giving up ──────────────────────────────
            log.warning(
                "validate_analysis: JSON parse failed with truncation error (%s). "
                "Attempting automatic repair of truncated LLM response.",
                exc,
            )
            recovered = _repair_truncated_json(raw_text)
            if recovered is not None:
                added_keys = _fill_missing_required_keys(recovered)
                analysis = recovered
                repaired = True
                warnings.append(
                    f"LLM response was truncated (likely hit max_output_tokens limit). "
                    f"JSON repaired automatically; {len(added_keys)} section(s) filled with "
                    f"empty stubs: {added_keys}. "
                    "To prevent truncation: increase max_output_tokens in LineageWorkflowRequest "
                    "(current default 32768; Gemini 2.5 Pro supports up to 65536)."
                )
                log.warning(
                    "validate_analysis: repair succeeded — analysis is usable but incomplete. "
                    "Filled missing keys: %s.",
                    added_keys,
                )
            else:
                log.error("validate_analysis: repair failed — no valid truncation point found.")
                return ValidationResult(valid=False, errors=[f"JSON parse error (truncation, unrecoverable): {exc}"])
        else:
            return ValidationResult(valid=False, errors=[str(exc)])
    except Exception as exc:
        return ValidationResult(valid=False, errors=[str(exc)])

    missing = [key for key in REQUIRED_KEYS if key not in analysis]
    if missing:
        errors.append(f"Missing required top-level keys: {missing}")

    source_nodes = _collect_lineage_nodes(lineage_data)
    referenced_nodes = _collect_output_nodes(analysis)
    invented_nodes = sorted(
        node for node in referenced_nodes if not _is_known_reference(node, source_nodes)
    )
    if invented_nodes:
        preview = ", ".join(invented_nodes[:10])
        errors.append(f"Analysis references nodes not present in lineage input: {preview}")

    # FIX P1-ISSUE-2: cross-check anomaly content against lineage_tables_metadata
    anomaly_warnings = _validate_anomaly_content(analysis, lineage_data)
    warnings.extend(anomaly_warnings)

    return ValidationResult(
        valid=not errors,
        analysis=analysis if not errors else None,
        errors=errors,
        warnings=warnings,
    )


def validate_analysis_dict(analysis: dict[str, Any], lineage_data: dict[str, Any]) -> ValidationResult:
    return validate_analysis(json.dumps(analysis), lineage_data)


def validate_report_outputs(paths: dict[str, str | None], *, require_pdf: bool) -> ValidationResult:
    errors: list[str] = []
    warnings: list[str] = []

    md_path = paths.get("markdown_path")
    if not md_path or not Path(md_path).exists():
        errors.append("Markdown report was not created.")
    elif Path(md_path).stat().st_size == 0:
        errors.append("Markdown report is empty.")

    pdf_path = paths.get("pdf_path")
    if require_pdf:
        if not pdf_path or not Path(pdf_path).exists():
            errors.append("PDF report was requested but not created.")
        elif Path(pdf_path).stat().st_size == 0:
            errors.append("PDF report is empty.")
    elif not pdf_path:
        warnings.append("PDF generation was disabled or skipped.")

    return ValidationResult(valid=not errors, errors=errors, warnings=warnings)


def _parse_response(raw_text: str) -> dict[str, Any]:
    text = raw_text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```$", "", text).strip()

    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object, got {type(data).__name__}.")

    missing = [key for key in REQUIRED_KEYS if key not in data]
    if missing:
        raise ValueError(f"Model response missing required keys: {missing}")

    return data


def _parse_loose_json(raw_text: str) -> dict[str, Any]:
    text = raw_text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```$", "", text).strip()

    # Try direct parse first
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass

    # Extract the first complete {...} block by brace matching
    start = text.find("{")
    if start != -1:
        depth = 0
        for i, ch in enumerate(text[start:], start):
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        data = json.loads(text[start : i + 1])
                        if isinstance(data, dict):
                            return data
                    except json.JSONDecodeError:
                        break

    raise ValueError("Validator response must be a JSON object.")


