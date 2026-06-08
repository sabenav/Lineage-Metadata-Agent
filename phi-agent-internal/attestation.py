"""

attestation.py

==============

Pipeline:

  1. fetch_lineage_data()  — pull live lineage + BQ metadata via lineage.py

  2. build_prompt()        — inject data into prompt template

  3. call_vertex_ai()      — call Vertex AI REST API using GCP ADC credentials

  4. parse_response()      — strip fences, parse + validate JSON

  5. generate_markdown()   — convert analysis dict to Attestation Pack .md

  6. generate_pdf()        — convert markdown -> PDF via md2pdf (optional)
 
Authentication:

    Uses GCP Application Default Credentials (ADC) configured via gcloud CLI.

    Run `gcloud auth application-default login` if not already set up.
 
Dependencies (all already in venv):

    google-auth, google-api-python-client, google-cloud-bigquery, requests
 
Run:

    python attestation.py

    python attestation.py --project-id anz-cloud-migration --dataset gold_layer --table revenue

    python attestation.py --lineage-file saved_lineage.json

"""
 
import json

import logging

import os

import re

import sys

from datetime import datetime, timezone

from pathlib import Path
 
# ---------------------------------------------------------------------------

# Import lineage helpers from lineage.py (same directory)

# ---------------------------------------------------------------------------

sys.path.insert(0, str(Path(__file__).parent))

from lineage import build_fqn, get_table_lineage, get_bigquery_metadata, get_all_lineage_table_metadata
 
# ---------------------------------------------------------------------------

# Logging

# ---------------------------------------------------------------------------

logging.basicConfig(

    level=logging.INFO,

    format="%(asctime)s [%(levelname)s] %(message)s",

    datefmt="%Y-%m-%d %H:%M:%S",

)

log = logging.getLogger(__name__)
 
# ---------------------------------------------------------------------------

# Constants

# ---------------------------------------------------------------------------

OUTPUT_MD  = "Attestation_Pack.md"

OUTPUT_PDF = "Attestation_Pack.pdf"
 
REQUIRED_KEYS = [

    "summary", "key_components", "dependency_analysis", "risk_assessment",

    "optimization_opportunities", "anomalies", "impact_analysis", "recommendations",

]
 
 
# ---------------------------------------------------------------------------

# Prompt template

# ---------------------------------------------------------------------------

PROMPT_TEMPLATE = """
You are an expert data engineering analyst specialising in data lineage review,
pipeline risk assessment, and architectural optimisation.

TASK:
Analyse the data lineage and BigQuery metadata below. Return your ENTIRE response
as a single, raw, valid JSON object. No markdown fences, no prose, no text outside the JSON.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
DOMAIN CONTEXT (supplementary business knowledge):
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
<<<DOMAIN_CONTEXT>>>

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
DATA LINEAGE AND METADATA INPUT:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
The "lineage_tables_metadata" key below contains descriptions, column schemas, row counts,
and created/modified timestamps for EVERY table in the lineage graph. This metadata is ALWAYS
present — do NOT claim metadata is absent or unavailable for any table listed there.

<<<LINEAGE_DATA>>>

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
PRE-COMPUTED DAG ANALYSIS (server-side graph traversal — use these values verbatim):
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
IMPORTANT: Use the paths, fan-out nodes, fan-in nodes, and blast_radius values from
this pre-computed analysis for dependency_analysis. Do NOT reconstruct chains yourself
from the raw edge list — doing so creates incorrect linear paths from branching DAGs.

<<<PRECOMPUTED_DAG>>>

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
PRE-COMPUTED FRESHNESS METRICS (server-side staleness — use these values verbatim):
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
IMPORTANT: These metrics were computed at the exact moment of this analysis run.
Use hours_since_update and is_stale from this section for freshness/staleness analysis.
Do NOT attempt to compute time differences yourself from the raw modified timestamps —
you do not have reliable access to the current time.

<<<PRECOMPUTED_FRESHNESS>>>

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
VALID NODE ALLOWLIST — CRITICAL: READ BEFORE WRITING ANY JSON
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

The following are the ONLY valid data-asset identifiers that exist in this lineage graph.
Every reference to a table, dataset, or pipeline node anywhere in your JSON output MUST
be copied verbatim from this list — no changes, no additions, no abbreviations:

<<<VALID_NODES>>>

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
NODE REFERENCE GUARDRAILS — VIOLATIONS WILL CAUSE REJECTION
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

RULE 1 — Exact match only.
  Every value in "node", "name", "location", "nodes", "affected_nodes", "dependents",
  "sources", "downstream_dependents", and "consumers" that refers to a data asset MUST
  be an exact string from the VALID NODE ALLOWLIST above. No other strings are allowed.

RULE 2 — No sub-field suffixes.
  Do NOT append field names like ".columns", ".metadata", ".schema", ".rows", ".partitions"
  or any other suffix to a node identifier.
  WRONG: "bigquery:project.dataset.table.columns"
  RIGHT: "bigquery:project.dataset.table"

RULE 3 — No dataset-level or project-level shortening.
  Always use the full three-part "bigquery:project.dataset.table" form.
  Do NOT use a two-part "bigquery:project.dataset" form — that is a dataset, not a table.
  WRONG: "bigquery:anz-cloud-migration.analytics_layer"
  RIGHT: "bigquery:anz-cloud-migration.analytics_layer.claims_summary"

RULE 4 — No invented or inferred nodes.
  Do NOT reference any table, view, or pipeline stage that does not appear in the
  VALID NODE ALLOWLIST. If a dependency you want to describe is not in the list,
  omit it rather than guessing its name.

RULE 5 — Omit rather than violate.
  If a section (e.g. highest_fanout_nodes) would require a node not in the allowlist,
  leave that array empty rather than inserting an invalid node.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
ANALYSIS INSTRUCTIONS:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

1. Read every field of the metadata input: table FQNs, lineage edges, table descriptions,
   column names, column types, column descriptions, row counts (num_rows), and
   created/modified timestamps from lineage_tables_metadata. Use ALL of this data as
   evidence — do not claim any field is absent without first checking lineage_tables_metadata.

2. MAP DEPENDENCY CHAINS using precomputed_dag_analysis.critical_chains:
   - Use the "path" arrays from precomputed_dag_analysis.critical_chains for the "nodes"
     field of each critical_chain entry. These are server-verified correct paths.
   - Use precomputed_dag_analysis.fan_out_nodes for highest_fanout_nodes.
   - Use precomputed_dag_analysis.fan_in_nodes for highest_fanin_nodes.
   - Use precomputed_dag_analysis.blast_radius for impact_analysis blast_radius values.
   - The lineage graph may have BRANCHING paths (multiple sources feeding one target,
     or one source feeding multiple targets). Preserve this structure — do not flatten.

3. Detect risks: single points of failure, bottlenecks, stale data, missing SLAs,
   circular or orphaned dependencies, data type mismatches. For stale data, use
   precomputed_freshness.tables[table_key].is_stale and hours_since_update.

4. Identify optimisation opportunities: redundant pipelines, unnecessary data movement,
   derived columns that could be computed on-demand, schema inefficiencies.

5. FLAG ANOMALIES with AGGREGATION AWARENESS:
   When evaluating row counts, first determine if the table is an aggregation/summary:
   a) Table name contains: "summary", "agg", "mart", "rollup", "pivot", "cube"
   b) Table description mentions: "aggregates", "summarises", "groups", "counts per"
   c) The table has dimension/grouping columns (e.g. policy_type, claim_status, region, date)
      whose cardinalities multiply to approximately the observed num_rows.
   If ANY of these conditions are true, do NOT flag the row count as anomalous. Instead,
   document the expected cardinality in the description as confirmation.
   Other anomaly types to flag: undocumented tables, columns missing descriptions,
   schema inconsistencies between layers, cadence mismatches.

6. COLUMN-LEVEL QUALITY ANALYSIS:
   For tables where column metadata is available in lineage_tables_metadata, generate
   specific inferred validation rules. Examples:
   - If a table has columns "approved_claims" and "total_claims": approved_claims <= total_claims
   - If a table has columns "avg_claim_amount" or "total_claim_amount": value >= 0
   - For claim_status or policy_type columns: value IN (enumerate observed or expected values)
   - For financial amount columns (INTEGER type): note that INTEGER may represent cents;
     flag as "Datatype Consideration" with confidence="Low" and evidence_type="inferred"
     (not as a confirmed defect).
   Add a "validation_rules" array to each relevant anomaly entry.

7. FRESHNESS ANALYSIS:
   Use precomputed_freshness.tables for each table. Report hours_since_update and
   is_stale from those pre-computed values. Tables with is_stale=true should be
   included in risk_assessment with appropriate severity.

8. COMPLETE BLAST-RADIUS IMPACT ANALYSIS:
   Every node in the lineage graph must appear in impact_analysis. Use
   precomputed_dag_analysis.blast_radius to determine downstream_dependents.
   Pay particular attention to analytics_layer dashboard tables (e.g. customer_risk_dashboard,
   policy_performance_dashboard): describe the specific business process or report they serve.

9. Produce prioritised (P1/P2/P3), evidence-based recommendations citing specific
   column names, row counts, and table descriptions as supporting evidence.

RISK EVIDENCE REQUIREMENTS:
  confidence — "High" only when directly supported by metadata values (num_rows, column type,
    explicit description). "Medium" when inferred from naming/structure. "Low" for speculative.
  evidence_type:
    "observed"   — evidence comes directly from metadata fields (num_rows, types, timestamps)
    "inferred"   — evidence comes from column or table names, patterns
    "structural" — evidence comes from graph topology (fan-in/out, chain length)
  IMPORTANT: Severity "High" requires confidence "High" and evidence_type "observed".
  Do NOT assign High severity based on structural or inferred evidence alone.

KEY COMPONENTS — REQUIRED SPECIFICITY:
  source_systems[].description:
    Use the table's actual metadata.description from lineage_tables_metadata as your starting
    point. State what specific business entity or event it captures. Include the num_rows count.
    List 2-3 of the most important column names and what they represent.
  source_systems[].type:
    Classify as one of: raw_ingestion, external_feed, cdc_capture, api_source, file_drop.
  transformation_layers[].logic_summary:
    Identify the upstream source tables from the lineage edges. Describe what specific
    cleaning, joining, or enrichment occurs — infer from column differences between input
    and output schemas. Name the join keys where identifiable from column names.
  transformation_layers[].type:
    Classify as one of: cleanse_validate, enrich_join, aggregate, deduplicate, conform.
  output_layers[].description:
    Describe the specific business purpose — what analytical question or report this table
    answers. Use the table's metadata.description combined with its column names as evidence.
  output_layers[].type:
    Classify as one of: analytical_mart, dashboard_feed, reporting_table, operational_extract.

CRITICAL CHAINS — REQUIRED DEPTH:
  description: Narrate the full end-to-end data journey for this chain using the path from
    precomputed_dag_analysis.critical_chains. Explain what business data flows through it
    and why the chain exists.
  business_impact: State the specific business process, report, or decision that depends
    on this chain being fresh and correct.
  risk_if_broken: State the concrete, specific consequence if any node in this chain fails
    (e.g. "The daily claims settlement report consumed by Finance will not refresh, causing
    manual reconciliation delays").

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
CRITICAL TIMESTAMP RULE — READ BEFORE WRITING JSON
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- Do NOT generate any date or time values anywhere in your response.
- The "analysis_timestamp" field will be overwritten by the system — set it to the
  literal string "SYSTEM_WILL_INJECT" as a placeholder.
- Do NOT include timestamps in risk rationale, anomaly descriptions, or recommendations.
- The timestamps visible in lineage_tables_metadata are data modification timestamps,
  not analysis timestamps — reference them by description only, never by copying
  the actual date string into a field.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
OUTPUT CONSTRAINTS:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

- Ground every finding in the provided metadata. Where inference from column names or
  descriptions is necessary, clearly state it is inferred.
- Output ONLY a raw JSON object. Nothing else. No markdown fences. No trailing text.
- Use sequential IDs: chain_id as "CC-01", "CC-02", …; risk_id as "R-01", "R-02", …;
  opportunity_id as "O-01", "O-02", …; anomaly_id as "A-01", "A-02", …
- All string values must be on a single line (no embedded newlines inside JSON strings).

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
REQUIRED JSON SCHEMA:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

{
  "summary": {
    "total_nodes": <int>,
    "total_edges": <int>,
    "pipeline_stages": <int>,
    "overall_health": "<Healthy|At Risk|Critical>",
    "top_observations": ["<str>"]
  },
  "key_components": {
    "source_systems":        [{"name": "<VALID_NODE>", "description": "", "type": "<raw_ingestion|external_feed|cdc_capture|api_source|file_drop>"}],
    "transformation_layers": [{"name": "<VALID_NODE>", "logic_summary": "", "type": "<cleanse_validate|enrich_join|aggregate|deduplicate|conform>"}],
    "output_layers":         [{"name": "<VALID_NODE>", "description": "", "type": "<analytical_mart|dashboard_feed|reporting_table|operational_extract>", "consumers": ["<VALID_NODE>"]}]
  },
  "dependency_analysis": {
    "critical_chains":      [{"chain_id": "CC-01", "nodes": ["<VALID_NODE>"], "description": "", "business_impact": "", "risk_if_broken": ""}],
    "highest_fanout_nodes": [{"node": "<VALID_NODE>", "downstream_count": 0, "dependents": ["<VALID_NODE>"]}],
    "highest_fanin_nodes":  [{"node": "<VALID_NODE>", "upstream_count": 0,   "sources":    ["<VALID_NODE>"]}]
  },
  "risk_assessment": [{
    "risk_id": "",
    "risk_type": "",
    "affected_nodes": ["<VALID_NODE>"],
    "severity": "<High|Medium|Low>",
    "rationale": "",
    "mitigation": "",
    "confidence": "<High|Medium|Low>",
    "evidence_type": "<observed|inferred|structural>"
  }],
  "optimization_opportunities": [{
    "opportunity_id": "",
    "type": "",
    "affected_nodes": ["<VALID_NODE>"],
    "description": "",
    "suggested_action": "",
    "expected_benefit": ""
  }],
  "anomalies": [{
    "anomaly_id": "",
    "type": "",
    "location": "<VALID_NODE>",
    "description": "",
    "resolution": "",
    "validation_rules": [{"column": "", "check": "", "rationale": ""}]
  }],
  "impact_analysis": [{
    "node": "<VALID_NODE>",
    "criticality": "<High|Medium|Low>",
    "upstream_count": 0,
    "downstream_count": 0,
    "downstream_dependents": ["<VALID_NODE>"],
    "blast_radius": "",
    "mitigation": ""
  }],
  "recommendations": [{
    "priority": "<P1|P2|P3>",
    "title": "",
    "description": "",
    "linked_risks": [],
    "linked_opportunities": [],
    "effort": "<Low|Medium|High>",
    "impact": "<Low|Medium|High>"
  }],
  "metadata": {
    "analysis_timestamp": "SYSTEM_WILL_INJECT",
    "analysis_goals": [],
    "lineage_tool_source": ""
  }
}

NOTE: Every field annotated <VALID_NODE> above MUST contain a string from the
VALID NODE ALLOWLIST. Do not use any other string in those positions.
"""
 
 
# ===========================================================================

# 1. fetch_lineage_data

# ===========================================================================
 
def fetch_lineage_data(project, location, dataset, table):

    """Fetch live lineage edges + BigQuery table metadata/schema via lineage.py."""

    from google.auth import default as gauth_default

    credentials, _ = gauth_default()
 
    log.info("Fetching lineage for %s.%s.%s ...", project, dataset, table)

    fqn     = build_fqn(project, dataset, table)

    lineage = get_table_lineage(project, location, fqn, credentials)
 
    log.info("Fetching BigQuery metadata ...")

    metadata, columns = get_bigquery_metadata(project, dataset, table)
 
    log.info("Fetching metadata for all lineage tables ...")

    lineage_tables_metadata = get_all_lineage_table_metadata(lineage)

    accessible = sum(1 for v in lineage_tables_metadata.values() if "error" not in v)
    failed     = len(lineage_tables_metadata) - accessible
    log.info(
        "Lineage table metadata: %d/%d tables fetched successfully%s",
        accessible,
        len(lineage_tables_metadata),
        f" ({failed} failed)" if failed else "",
    )

    result = {

        "table":                  fqn,

        "lineage":                lineage,

        "metadata":               metadata,

        "columns":                columns,

        "lineage_tables_metadata": lineage_tables_metadata,

    }

    log.info("Fetched %d lineage edges, %d columns for %s", len(lineage), len(columns), fqn)

    return result
 
 
# ===========================================================================

# 2. build_prompt

# ===========================================================================
 
def _extract_valid_nodes(lineage_data: dict) -> list[str]:
    """Return a sorted, deduplicated list of every BigQuery table FQN that appears
    in the lineage graph.  These become the node allowlist injected into the prompt.

    Handles two shapes:
    - Raw lineage_data: ``lineage`` is a top-level list of edge dicts.
    - Preprocessed data: ``lineage`` lives inside each element of ``chunks``.
    Both shapes are supported so the allowlist is always complete.
    """
    nodes: set[str] = set()

    primary = lineage_data.get("table")
    if isinstance(primary, str) and primary:
        nodes.add(primary)

    def _add_edges(edge_list: list) -> None:
        for edge in edge_list:
            if not isinstance(edge, dict):
                continue
            for key in ("source", "target"):
                val = edge.get(key)
                if isinstance(val, str) and val:
                    nodes.add(val)

    # Top-level lineage list (raw lineage_data form)
    _add_edges(lineage_data.get("lineage", []))

    # Chunk-level lineage lists (preprocessed form)
    for chunk in lineage_data.get("chunks", []):
        if isinstance(chunk, dict):
            _add_edges(chunk.get("lineage", []))

    # lineage_tables_metadata keys are "project.dataset.table" — convert to FQN
    for fqn_key in lineage_data.get("lineage_tables_metadata", {}):
        nodes.add(f"bigquery:{fqn_key}")

    return sorted(nodes)


def build_prompt(lineage_data, prompt_template=PROMPT_TEMPLATE, domain_context: str = ""):
    """Inject serialised lineage_data, a valid-node allowlist, pre-computed enrichments,
    and optional domain context into the prompt.

    Required placeholders in prompt_template:
      <<<LINEAGE_DATA>>>        — full serialised lineage data (including lineage_tables_metadata)
      <<<VALID_NODES>>>         — node FQN allowlist
      <<<PRECOMPUTED_DAG>>>     — server-computed DAG analysis (P2 Issue 5 fix)
      <<<PRECOMPUTED_FRESHNESS>>> — server-computed staleness metrics (P2 Issue 6 fix)
      <<<DOMAIN_CONTEXT>>>      — optional business context
    """
    # Validate required placeholders
    for placeholder in ("<<<LINEAGE_DATA>>>", "<<<VALID_NODES>>>"):
        if placeholder not in prompt_template:
            raise ValueError(f"prompt_template must contain: {placeholder}")

    # Warn (not error) if new placeholders are missing — allows old templates to still work
    for placeholder in ("<<<PRECOMPUTED_DAG>>>", "<<<PRECOMPUTED_FRESHNESS>>>"):
        if placeholder not in prompt_template:
            log.warning(
                "build_prompt: prompt_template is missing %s — "
                "pre-computed enrichment will not be injected. "
                "Update the prompt template to include this placeholder.",
                placeholder,
            )

    # ── Serialise full lineage data (includes lineage_tables_metadata after P1-Issue-1 fix) ──
    lineage_str = json.dumps(lineage_data, indent=2) if isinstance(lineage_data, dict) else str(lineage_data)

    # ── Build the node allowlist ──────────────────────────────────────────────
    valid_nodes = _extract_valid_nodes(lineage_data) if isinstance(lineage_data, dict) else []
    if valid_nodes:
        nodes_block = "\n".join(f"  - {n}" for n in valid_nodes)
        nodes_block = f"There are {len(valid_nodes)} valid nodes:\n{nodes_block}"
    else:
        nodes_block = "(No explicit node list available — use only the FQNs present in the lineage data above.)"

    # ── Pre-computed DAG analysis (P2 Issue 5) ────────────────────────────────
    dag_data = lineage_data.get("precomputed_dag_analysis", {}) if isinstance(lineage_data, dict) else {}
    if dag_data:
        dag_block = json.dumps(dag_data, indent=2)
    else:
        dag_block = (
            "(Pre-computed DAG analysis not available — "
            "map dependency chains directly from the lineage edges above.)"
        )

    # ── Pre-computed freshness metrics (P2 Issue 6) ───────────────────────────
    freshness_data = lineage_data.get("precomputed_freshness", {}) if isinstance(lineage_data, dict) else {}
    if freshness_data:
        freshness_block = json.dumps(freshness_data, indent=2)
    else:
        freshness_block = (
            "(Pre-computed freshness metrics not available — "
            "use the modified timestamps in lineage_tables_metadata for relative freshness ordering, "
            "but do NOT generate absolute time differences or timestamps.)"
        )

    context_block = domain_context.strip() if domain_context.strip() else "No additional domain context provided."

    # ── Diagnostics ───────────────────────────────────────────────────────────
    ltm = lineage_data.get("lineage_tables_metadata", {}) if isinstance(lineage_data, dict) else {}
    ltm_count = len(ltm)
    ltm_with_data = sum(1 for v in ltm.values() if isinstance(v, dict) and "metadata" in v)

    log.info(
        "build_prompt: %d valid nodes, lineage_tables_metadata=%d tables (%d with full metadata), "
        "dag_enrichment=%s, freshness_enrichment=%s, prompt_chars~=%d (before substitution).",
        len(valid_nodes),
        ltm_count,
        ltm_with_data,
        "yes" if dag_data else "no",
        "yes" if freshness_data else "no",
        len(lineage_str),
    )

    if ltm_count == 0:
        log.warning(
            "build_prompt: lineage_tables_metadata is EMPTY in lineage_data. "
            "The LLM will not receive per-table metadata and may report metadata as missing. "
            "This is the root cause of P1-ISSUE-1 — verify preprocessing_agent is fixed."
        )

    prompt = (
        prompt_template
        .replace("<<<DOMAIN_CONTEXT>>>",          context_block)
        .replace("<<<LINEAGE_DATA>>>",             lineage_str)
        .replace("<<<VALID_NODES>>>",              nodes_block)
        .replace("<<<PRECOMPUTED_DAG>>>",          dag_block)
        .replace("<<<PRECOMPUTED_FRESHNESS>>>",    freshness_block)
    )

    log.info(
        "Prompt built: %d chars total, domain_context=%d chars.",
        len(prompt), len(context_block),
    )

    return prompt
 
 
# ===========================================================================

# 3. call_vertex_ai  — Vertex AI REST using GCP ADC credentials

# ===========================================================================
 
def call_vertex_ai(prompt, *, project_id, location="us-central1",

                   model_name="gemini-2.5-pro", max_output_tokens=32768,

                   temperature=0.0):

    """

    Call Gemini on Vertex AI using GCP Application Default Credentials (ADC).

    Ensure credentials are configured via: gcloud auth application-default login

    max_output_tokens: raised from 8192 → 32768 (FIX: previous 8192 default caused
    JSON truncation — a 9-table lineage analysis needs ~25K chars ≈ 10K tokens at
    Gemini's ~2.5 chars/token JSON tokenization rate).  Gemini 2.5 Pro supports up
    to 65 536 output tokens; 32 768 gives ample headroom without being excessive.
    """

    import requests as http_requests

    import google.auth.transport.requests as google_requests

    from google.auth import default as gauth_default

    credentials, _ = gauth_default(scopes=["https://www.googleapis.com/auth/cloud-platform"])

    credentials.refresh(google_requests.Request())

    url = (

        f"https://{location}-aiplatform.googleapis.com/v1/"

        f"projects/{project_id}/locations/{location}/"

        f"publishers/google/models/{model_name}:generateContent"

    )

    payload = {

        "contents": [{"role": "user", "parts": [{"text": prompt}]}],

        "generationConfig": {

            "temperature": temperature,

            "maxOutputTokens": max_output_tokens,

        },

    }

    headers = {

        "Authorization": f"Bearer {credentials.token}",

        "Content-Type": "application/json",

    }

    log.info(
        "Calling Vertex AI REST API (model=%s, max_output_tokens=%d) ...",
        model_name, max_output_tokens,
    )

    resp = http_requests.post(url, headers=headers, json=payload, timeout=120)

    if resp.status_code != 200:

        raise RuntimeError(

            f"Vertex AI API returned {resp.status_code}: {resp.text[:500]}\n\n"

            "TIP: Ensure GCP ADC is configured — run: gcloud auth application-default login"

        )

    body = resp.json()

    # ── Log finish reason and token usage (critical for diagnosing truncation) ──
    candidate = body.get("candidates", [{}])[0]
    finish_reason = candidate.get("finishReason", "UNKNOWN")
    usage = body.get("usageMetadata", {})
    prompt_tokens = usage.get("promptTokenCount", 0)
    output_tokens = usage.get("candidatesTokenCount", 0)
    total_tokens = usage.get("totalTokenCount", 0)

    log.info(
        "Vertex AI response: finishReason=%s, promptTokens=%d, outputTokens=%d, totalTokens=%d.",
        finish_reason, prompt_tokens, output_tokens, total_tokens,
    )

    if finish_reason == "MAX_TOKENS":
        log.warning(
            "LLM response was TRUNCATED: model hit MAX_TOKENS limit "
            "(max_output_tokens=%d, actual_output_tokens=%d). "
            "The JSON response is likely incomplete. "
            "MITIGATION: increase max_output_tokens in LineageWorkflowRequest "
            "or reduce prompt size. Gemini 2.5 Pro supports up to 65536 output tokens.",
            max_output_tokens, output_tokens,
        )

    try:

        raw_text = body["candidates"][0]["content"]["parts"][0]["text"]

    except (KeyError, IndexError) as exc:

        raise RuntimeError(f"Unexpected Vertex AI response structure: {exc}\n{body}") from exc

    if not raw_text.strip():

        raise RuntimeError("Vertex AI returned an empty response.")

    log.info("Response received (%d chars).", len(raw_text))

    return raw_text
 
 
# ===========================================================================

# 4. parse_response

# ===========================================================================
 
def parse_response(raw_text):

    """Strip markdown fences, parse JSON, validate required keys."""

    text = raw_text.strip()

    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)

    text = re.sub(r"\s*```$", "", text).strip()
 
    try:

        data = json.loads(text)

    except json.JSONDecodeError as exc:

        log.error("JSON parse error at pos %d: %s", exc.pos, exc.msg)

        log.debug("First 500 chars:\n%s", raw_text[:500])

        raise ValueError(f"Model response is not valid JSON: {exc}") from exc
 
    if not isinstance(data, dict):

        raise ValueError(f"Expected JSON object, got {type(data).__name__}.")
 
    missing = [k for k in REQUIRED_KEYS if k not in data]

    if missing:

        raise ValueError(f"Model response missing required keys: {missing}")
 
    log.info("Response validated (%d top-level keys).", len(data))

    return data
 
 
# ===========================================================================

# 5. generate_markdown

# ===========================================================================
 
def _sev_icon(s):

    return {"high": "[HIGH]", "medium": "[MEDIUM]", "low": "[LOW]"}.get(str(s).lower(), "")
 
def _pri_icon(p):

    return {"p1": "[P1]", "p2": "[P2]", "p3": "[P3]"}.get(str(p).lower(), "")
 
def _health_icon(h):

    return {"healthy": "[HEALTHY]", "at risk": "[AT RISK]", "critical": "[CRITICAL]"}.get(str(h).lower(), "")
 
 
def generate_markdown(data, lineage_raw=None, report_template: str = "audit_attestation"):

    """Convert validated analysis dict into a templated Attestation Pack markdown document."""

    from shared.tools.report_templates import get_report_template

    template = get_report_template(report_template)
    sections = set(template["sections"])

    meta        = data.get("metadata", {})

    ts_raw      = meta.get("analysis_timestamp", datetime.now(timezone.utc).isoformat())

    try:

        ts = datetime.fromisoformat(ts_raw.replace("Z", "+00:00")).strftime("%B %d, %Y %H:%M UTC")

    except Exception:

        ts = ts_raw

    source_tool = meta.get("lineage_tool_source", "GCP Data Lineage + BigQuery")

    goals       = "; ".join(meta.get("analysis_goals", [])) or "General analysis"

    s       = data.get("summary", {})

    health  = s.get("overall_health", "Unknown")

    section_titles = {
        "summary": "Summary",
        "key_components": "Key Components",
        "dependency_analysis": "Dependency Analysis",
        "risk_assessment": "Risk Assessment",
        "optimization_opportunities": "Optimization Opportunities",
        "anomalies": "Anomalies / Issues",
        "impact_analysis": "Impact Analysis",
        "recommendations": "Recommendations",
    }
    section_numbers = {
        section_id: idx + 1 for idx, section_id in enumerate(template["sections"])
    }

    def _anchor(number: int, title: str) -> str:
        return f"{number}-{title.lower().replace(' / ', '--').replace(' ', '-')}"

    def _section_heading(section_id: str) -> list[str]:
        number = section_numbers[section_id]
        return [f"## {number}. {section_titles[section_id]}", ""]

    lines   = []

    # ── Cover ────────────────────────────────────────────────────────────────

    lines += [

        f"# {template['label']}",

        "",

        f"> {template['subtitle']}",

        "",

        f"| Field | Value |",

        f"|---|---|",

        f"| Generated | {ts} |",

        f"| Source Tool | {source_tool} |",

        f"| Target Audience | {template['audience']} |",

        f"| Report Template | {template['label']} |",

        f"| Analysis Goals | {goals} |",

        "",

        "---",

        "",

        "## Table of Contents",

        "",

    ]

    for section_id in template["sections"]:
        number = section_numbers[section_id]
        title = section_titles[section_id]
        lines.append(f"{number}. [{title}](#{_anchor(number, title)})")

    if template.get("include_raw_lineage") and lineage_raw:
        lines.append(f"{len(template['sections']) + 1}. [Appendix — Raw Lineage Data](#appendix--raw-lineage-data)")

    lines += ["", "---", ""]

    # ── Summary ──────────────────────────────────────────────────────────────

    if "summary" in sections:
        lines += _section_heading("summary")

        lines += [

            f"| Nodes | Edges | Pipeline Stages | Overall Health |",

            f"|---|---|---|---|",

            f"| {s.get('total_nodes','—')} | {s.get('total_edges','—')} "

            f"| {s.get('pipeline_stages','—')} | {_health_icon(health)} {health} |",

            "",

            "**Top Observations**",

            "",

        ]

        for obs in s.get("top_observations", []):

            lines.append(f"- {obs}")

        lines.append("")

    # ── Key Components ───────────────────────────────────────────────────────

    if "key_components" in sections:
        kc = data.get("key_components", {})

        lines += _section_heading("key_components")

        lines.append("### Source Systems")

        lines.append("")

        src = kc.get("source_systems", [])

        if src:

            lines.append("| Name | Type | Description |")

            lines.append("|---|---|---|")

            for item in src:

                lines.append(f"| `{item.get('name','')}` | {item.get('type','')} | {item.get('description','')} |")

        else:

            lines.append("_None identified._")

        lines.append("")

        lines.append("### Transformation Layers")

        lines.append("")

        tl = kc.get("transformation_layers", [])

        if tl:

            lines.append("| Name | Type | Logic Summary |")

            lines.append("|---|---|---|")

            for item in tl:

                lines.append(f"| `{item.get('name','')}` | {item.get('type','')} | {item.get('logic_summary','')} |")

        else:

            lines.append("_None identified._")

        lines.append("")

        lines.append("### Output / Serving Layers")

        lines.append("")

        ol = kc.get("output_layers", [])

        if ol:

            lines.append("| Name | Type | Description |")

            lines.append("|---|---|---|")

            for item in ol:

                lines.append(f"| `{item.get('name','')}` | {item.get('type','—')} | {item.get('description','')} |")

        else:

            lines.append("_None identified._")

        lines.append("")

    # ── Dependency Analysis ──────────────────────────────────────────────────

    if "dependency_analysis" in sections:
        dep = data.get("dependency_analysis", {})

        lines += _section_heading("dependency_analysis")

        lines.append("### Critical Chains")

        lines.append("")

        for c in dep.get("critical_chains", []):

            flow = " → ".join(c.get("nodes", []))

            lines.append(f"**{c.get('chain_id','')}**: `{flow}`")

            lines.append(f"> {c.get('description','')}")

            if c.get("business_impact"):

                lines.append(f"- **Business Impact**: {c['business_impact']}")

            if c.get("risk_if_broken"):

                lines.append(f"- **Risk if Broken**: {c['risk_if_broken']}")

            lines.append("")

        lines.append("### Highest Fan-out Nodes")

        lines.append("")

        fo = dep.get("highest_fanout_nodes", [])

        if fo:

            lines.append("| Node | Downstream Count | Dependents |")

            lines.append("|---|---|---|")

            for n in fo:

                lines.append(f"| `{n.get('node','')}` | {n.get('downstream_count',0)} | {', '.join(n.get('dependents',[]))} |")

        else:

            lines.append("_None._")

        lines.append("")

        lines.append("### Highest Fan-in Nodes")

        lines.append("")

        fi = dep.get("highest_fanin_nodes", [])

        if fi:

            lines.append("| Node | Upstream Count | Sources |")

            lines.append("|---|---|---|")

            for n in fi:

                lines.append(f"| `{n.get('node','')}` | {n.get('upstream_count',0)} | {', '.join(n.get('sources',[]))} |")

        else:

            lines.append("_None._")

        lines.append("")

    # ── Risk Assessment ──────────────────────────────────────────────────────

    if "risk_assessment" in sections:
        risks = data.get("risk_assessment", [])

        lines += _section_heading("risk_assessment")

        if risks:

            lines.append("| ID | Risk Type | Affected Nodes | Severity | Rationale | Mitigation |")

            lines.append("|---|---|---|---|---|---|")

            for r in risks:

                sev = r.get("severity", "Low")

                nodes = ", ".join(r.get("affected_nodes", []))

                lines.append(

                    f"| `{r.get('risk_id','')}` | {r.get('risk_type','')} | {nodes} "

                    f"| {_sev_icon(sev)} {sev} | {r.get('rationale','')} | {r.get('mitigation','')} |"

                )

        else:

            lines.append("_No risks identified._")

        lines.append("")

    # ── Optimization Opportunities ───────────────────────────────────────────

    if "optimization_opportunities" in sections:
        opps = data.get("optimization_opportunities", [])

        lines += _section_heading("optimization_opportunities")

        for o in opps:

            nodes = ", ".join(o.get("affected_nodes", []))

            lines += [

                f"### `{o.get('opportunity_id','')}` — {o.get('type','')}",

                "",

                f"- **Affected Nodes**: {nodes or '—'}",

                f"- **Issue**: {o.get('description','')}",

                f"- **Action**: {o.get('suggested_action','')}",

                f"- **Expected Benefit**: {o.get('expected_benefit','')}",

                "",

            ]

        if not opps:

            lines.append("_None identified._\n")

    # ── Anomalies ────────────────────────────────────────────────────────────

    if "anomalies" in sections:
        anomalies = data.get("anomalies", [])

        lines += _section_heading("anomalies")

        for a in anomalies:

            lines += [

                f"### `{a.get('anomaly_id','')}` — {a.get('type','')}",

                "",

                f"- **Location**: `{a.get('location','')}`",

                f"- **Description**: {a.get('description','')}",

                f"- **Resolution**: {a.get('resolution','')}",

                "",

            ]

        if not anomalies:

            lines.append("_No anomalies detected._\n")

    # ── Impact Analysis ──────────────────────────────────────────────────────

    if "impact_analysis" in sections:
        impacts = data.get("impact_analysis", [])

        lines += _section_heading("impact_analysis")

        for i in impacts:

            crit = i.get("criticality", "Low")

            deps = ", ".join(i.get("downstream_dependents", []))

            lines += [

                f"### `{i.get('node','')}` — {_sev_icon(crit)} {crit} Criticality",

                "",

                f"- **Downstream Dependents**: {deps or '—'}",

                f"- **Blast Radius**: {i.get('blast_radius','')}",

                f"- **Mitigation**: {i.get('mitigation','')}",

                "",

            ]

        if not impacts:

            lines.append("_No impact analysis available._\n")

    # ── Recommendations ──────────────────────────────────────────────────────

    if "recommendations" in sections:
        recs = data.get("recommendations", [])

        lines += _section_heading("recommendations")

        for r in sorted(recs, key=lambda x: x.get("priority", "P3")):

            pri    = r.get("priority", "P3")

            risks_linked = ", ".join(r.get("linked_risks", [])) or "None"

            opps_linked  = ", ".join(r.get("linked_opportunities", [])) or "None"

            lines += [

                f"### {_pri_icon(pri)} [{pri}] {r.get('title','')}",

                "",

                f"{r.get('description','')}",

                "",

                f"| Effort | Impact | Linked Risks | Linked Opportunities |",

                f"|---|---|---|---|",

                f"| {r.get('effort','—')} | {r.get('impact','—')} | {risks_linked} | {opps_linked} |",

                "",

            ]

        if not recs:

            lines.append("_None._\n")

    # ── Raw Lineage (appended if provided and requested) ─────────────────────

    if template.get("include_raw_lineage") and lineage_raw:
        lineage_only = {
            "table": lineage_raw.get("table", ""),
            "lineage": lineage_raw.get("lineage", []),
        }
        lines += [

            "---",

            "",

            "## Appendix — Raw Lineage Data",

            "",

            "```json",

            json.dumps(lineage_only, indent=2),

            "```",

            "",

        ]

    lines += ["---", "", f"_{template['label']} — Confidential_", ""]

    return "\n".join(lines)


 
 
# ===========================================================================

# 6. generate_pdf  (optional — uses md2pdf if installed, else skips)

# ===========================================================================
 
def generate_pdf(md_path, output_path=OUTPUT_PDF):

    """Convert markdown to PDF via md2pdf. Install with: pip install md2pdf"""

    try:

        from md2pdf.core import md2pdf as _md2pdf

    except ImportError:

        log.warning("md2pdf not installed — skipping PDF generation. "

                    "Run: pip install md2pdf  to enable PDF output.")

        return None
 
    log.info("Converting markdown to PDF ...")

    _md2pdf(output_path, md_file_path=md_path)

    abs_path = str(Path(output_path).resolve())

    kb = Path(output_path).stat().st_size // 1024

    log.info("PDF saved -> %s  (%d KB)", abs_path, kb)

    return abs_path
 
 
# ===========================================================================

# Orchestrators

# ===========================================================================
 
def run_pipeline(*, project_id, dataset, table, location="us-central1",

                 model_name="gemini-2.5-pro", output_md=OUTPUT_MD,

                 output_pdf=OUTPUT_PDF, make_pdf=False, save_lineage=None,

                 report_template="audit_attestation"):

    """Full pipeline: fetch live GCP data -> Vertex AI -> Markdown (+ optional PDF)."""

    log.info("=== Attestation Pack pipeline started ===")
 
    lineage_data = fetch_lineage_data(project_id, location, dataset, table)
 
    if save_lineage:

        Path(save_lineage).write_text(json.dumps(lineage_data, indent=2), encoding="utf-8")

        log.info("Lineage JSON saved -> %s", Path(save_lineage).resolve())
 
    prompt       = build_prompt(lineage_data)

    raw_response = call_vertex_ai(prompt, project_id=project_id, location=location,

                                  model_name=model_name)

    analysis     = parse_response(raw_response)

    md_content   = generate_markdown(analysis, lineage_raw=lineage_data, report_template=report_template)
 
    Path(output_md).write_text(md_content, encoding="utf-8")

    log.info("Markdown saved -> %s", Path(output_md).resolve())
 
    pdf_path = generate_pdf(output_md, output_pdf) if make_pdf else None

    log.info("=== Pipeline complete ===")

    return str(Path(output_md).resolve()), pdf_path
 
 
def run_from_file(lineage_file, *, project_id, location="us-central1",

                  model_name="gemini-2.5-pro", output_md=OUTPUT_MD,

                  output_pdf=OUTPUT_PDF, make_pdf=False,

                  report_template="audit_attestation"):

    """Run pipeline from a pre-saved lineage JSON file."""

    log.info("Loading lineage from file: %s", lineage_file)

    with open(lineage_file) as fh:

        lineage_data = json.load(fh)
 
    prompt       = build_prompt(lineage_data)

    raw_response = call_vertex_ai(prompt, project_id=project_id, location=location,

                                  model_name=model_name)

    analysis     = parse_response(raw_response)

    md_content   = generate_markdown(analysis, lineage_raw=lineage_data, report_template=report_template)
 
    Path(output_md).write_text(md_content, encoding="utf-8")

    log.info("Markdown saved -> %s", Path(output_md).resolve())
 
    pdf_path = generate_pdf(output_md, output_pdf) if make_pdf else None

    return str(Path(output_md).resolve()), pdf_path
 
 
# ===========================================================================

# CLI

# ===========================================================================
 
if __name__ == "__main__":

    import argparse
 
    DEFAULT_PROJECT  = "anz-cloud-migration"

    DEFAULT_LOCATION = "us-central1"

    DEFAULT_DATASET  = "gold_layer"

    DEFAULT_TABLE    = "revenue"
 
    parser = argparse.ArgumentParser(

        description="Generate an Attestation Pack from GCP data lineage via Vertex AI."

    )

    parser.add_argument("--project-id",   default=os.environ.get("VERTEX_PROJECT_ID", DEFAULT_PROJECT))

    parser.add_argument("--location",     default=DEFAULT_LOCATION)

    parser.add_argument("--dataset",      default=DEFAULT_DATASET)

    parser.add_argument("--table",        default=DEFAULT_TABLE)

    parser.add_argument("--model",        default="gemini-2.5-pro")

    parser.add_argument("--output-md",    default=OUTPUT_MD)

    parser.add_argument("--output-pdf",   default=OUTPUT_PDF)

    parser.add_argument("--pdf",          action="store_true",

                        help="Also generate PDF (requires: pip install md2pdf)")

    parser.add_argument("--lineage-file", default=None,

                        help="Use a pre-saved lineage JSON instead of live GCP fetch.")

    parser.add_argument("--save-lineage", default=None,

                        help="Save fetched lineage JSON to this path (e.g. lineage.json).")

    parser.add_argument("--report-template", default="audit_attestation",

                        help="Report template: executive_summary, technical_lineage, risk_compliance, audit_attestation, or change_impact.")

    args = parser.parse_args()
 
    if not args.project_id:

        sys.exit("Error: --project-id required (or set VERTEX_PROJECT_ID env var).")
 
    if args.lineage_file:

        md, pdf = run_from_file(

            args.lineage_file,

            project_id = args.project_id,

            location   = args.location,

            model_name = args.model,

            output_md  = args.output_md,

            output_pdf = args.output_pdf,

            make_pdf   = args.pdf,

            report_template = args.report_template,

        )

    else:

        md, pdf = run_pipeline(

            project_id   = args.project_id,

            dataset      = args.dataset,

            table        = args.table,

            location     = args.location,

            model_name   = args.model,

            output_md    = args.output_md,

            output_pdf   = args.output_pdf,

            make_pdf     = args.pdf,

            save_lineage = args.save_lineage,

            report_template = args.report_template,

        )
 
    print(f"\nAttestation Pack (Markdown): {md}")

    if pdf:

        print(f"Attestation Pack (PDF):      {pdf}")
 

