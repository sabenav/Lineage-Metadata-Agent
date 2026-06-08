"""
Canonical fixture data derived from the confirmed execution log:
  workflow_debug_b2c2e291f79042dc8332871c8c492769.jsonl
  run_start: 2026-05-14T06:22:44+00:00

All tests use this shared fixture to ensure consistent test data and to
make root-cause evidence traceable back to the original log.
"""

from __future__ import annotations

# ── Execution context ────────────────────────────────────────────────────────
RUN_START_UTC = "2026-05-14T06:22:44+00:00"
PROJECT_ID    = "anz-cloud-migration"

# ── Lineage edges (8 edges, 9 nodes) ────────────────────────────────────────
LINEAGE_EDGES = [
    {
        "source": "bigquery:anz-cloud-migration.landing_layer.claims_raw",
        "target": "bigquery:anz-cloud-migration.trusted_layer.claims_trusted",
    },
    {
        "source": "bigquery:anz-cloud-migration.landing_layer.policies_raw",
        "target": "bigquery:anz-cloud-migration.trusted_layer.policies_trusted",
    },
    {
        "source": "bigquery:anz-cloud-migration.landing_layer.policyholders_raw",
        "target": "bigquery:anz-cloud-migration.trusted_layer.policyholders_trusted",
    },
    {
        "source": "bigquery:anz-cloud-migration.trusted_layer.claims_trusted",
        "target": "bigquery:anz-cloud-migration.analytics_layer.claims_summary",
    },
    {
        "source": "bigquery:anz-cloud-migration.trusted_layer.policies_trusted",
        "target": "bigquery:anz-cloud-migration.analytics_layer.claims_summary",
    },
    {
        "source": "bigquery:anz-cloud-migration.trusted_layer.policyholders_trusted",
        "target": "bigquery:anz-cloud-migration.analytics_layer.claims_summary",
    },
    {
        "source": "bigquery:anz-cloud-migration.analytics_layer.claims_summary",
        "target": "bigquery:anz-cloud-migration.analytics_layer.policy_performance_dashboard",
    },
    {
        "source": "bigquery:anz-cloud-migration.analytics_layer.claims_summary",
        "target": "bigquery:anz-cloud-migration.analytics_layer.customer_risk_dashboard",
    },
]

# ── Per-table metadata (9 tables) ────────────────────────────────────────────
LINEAGE_TABLES_METADATA = {
    "anz-cloud-migration.analytics_layer.claims_summary": {
        "metadata": {
            "table_name": "claims_summary",
            "dataset": "analytics_layer",
            "project": "anz-cloud-migration",
            "num_rows": 6,
            "created": "2026-05-07 12:06:57.452000+00:00",
            "modified": "2026-05-11 09:49:52.937000+00:00",
            "description": "This table provides summarized information about insurance claims "
                           "grouped by policy type and claim status.",
        },
        "columns": [
            {"name": "policy_type",         "type": "STRING",  "mode": "NULLABLE",
             "description": "Type of insurance policy (e.g., Auto, Home, Life)."},
            {"name": "claim_status",        "type": "STRING",  "mode": "NULLABLE",
             "description": "Current status of the claim (e.g., Pending, Approved, Rejected)."},
            {"name": "total_claims",        "type": "INTEGER", "mode": "NULLABLE",
             "description": "Total number of claims for the group."},
            {"name": "total_claim_amount",  "type": "FLOAT",   "mode": "NULLABLE",
             "description": "Sum of all claim amounts for the group."},
            {"name": "avg_claim_amount",    "type": "FLOAT",   "mode": "NULLABLE",
             "description": "Average claim amount for the group."},
            {"name": "approved_claims",     "type": "INTEGER", "mode": "NULLABLE",
             "description": "Number of approved claims for the group."},
        ],
    },
    "anz-cloud-migration.landing_layer.claims_raw": {
        "metadata": {
            "table_name": "claims_raw",
            "dataset": "landing_layer",
            "project": "anz-cloud-migration",
            "num_rows": 1240,
            "created": "2026-05-01 08:00:00.000000+00:00",
            "modified": "2026-05-13 22:10:00.000000+00:00",
            "description": "Raw insurance claims submitted by customers, ingested from CRM.",
        },
        "columns": [
            {"name": "claim_id",      "type": "STRING",  "mode": "REQUIRED", "description": "Unique claim identifier."},
            {"name": "policy_id",     "type": "STRING",  "mode": "NULLABLE", "description": "Linked policy identifier."},
            {"name": "claim_amount",  "type": "FLOAT",   "mode": "NULLABLE", "description": "Claimed dollar amount."},
            {"name": "claim_status",  "type": "STRING",  "mode": "NULLABLE", "description": "Status of the claim."},
            {"name": "submitted_at",  "type": "TIMESTAMP", "mode": "NULLABLE", "description": "Submission timestamp."},
        ],
    },
    "anz-cloud-migration.landing_layer.policies_raw": {
        "metadata": {
            "table_name": "policies_raw",
            "dataset": "landing_layer",
            "project": "anz-cloud-migration",
            "num_rows": 3850,
            "created": "2026-05-01 08:00:00.000000+00:00",
            "modified": "2026-05-13 22:15:00.000000+00:00",
            "description": "Raw insurance policy records from the policy management system.",
        },
        "columns": [
            {"name": "policy_id",    "type": "STRING",  "mode": "REQUIRED", "description": "Unique policy identifier."},
            {"name": "holder_id",    "type": "STRING",  "mode": "NULLABLE", "description": "Linked policyholder ID."},
            {"name": "policy_type",  "type": "STRING",  "mode": "NULLABLE", "description": "Type of policy."},
            {"name": "premium",      "type": "FLOAT",   "mode": "NULLABLE", "description": "Monthly premium amount."},
            {"name": "start_date",   "type": "DATE",    "mode": "NULLABLE", "description": "Policy effective date."},
        ],
    },
    "anz-cloud-migration.landing_layer.policyholders_raw": {
        "metadata": {
            "table_name": "policyholders_raw",
            "dataset": "landing_layer",
            "project": "anz-cloud-migration",
            "num_rows": 2100,
            "created": "2026-05-01 08:00:00.000000+00:00",
            "modified": "2026-05-13 22:12:00.000000+00:00",
            "description": "Raw policyholder demographic data submitted by the CRM system.",
        },
        "columns": [
            {"name": "holder_id",  "type": "STRING", "mode": "REQUIRED", "description": "Unique holder identifier."},
            {"name": "full_name",  "type": "STRING", "mode": "NULLABLE", "description": "Customer full name."},
            {"name": "email",      "type": "STRING", "mode": "NULLABLE", "description": "Customer email address."},
            {"name": "risk_score", "type": "FLOAT",  "mode": "NULLABLE", "description": "Actuarial risk score."},
        ],
    },
    "anz-cloud-migration.trusted_layer.claims_trusted": {
        "metadata": {
            "table_name": "claims_trusted",
            "dataset": "trusted_layer",
            "project": "anz-cloud-migration",
            "num_rows": 1198,
            "created": "2026-05-01 09:00:00.000000+00:00",
            "modified": "2026-05-14 00:05:00.000000+00:00",
            "description": "Validated and cleansed insurance claims.",
        },
        "columns": [
            {"name": "claim_id",     "type": "STRING",  "mode": "REQUIRED", "description": "Unique claim identifier."},
            {"name": "policy_id",    "type": "STRING",  "mode": "NULLABLE", "description": "Linked policy identifier."},
            {"name": "claim_amount", "type": "FLOAT",   "mode": "NULLABLE", "description": "Validated claim amount."},
            {"name": "claim_status", "type": "STRING",  "mode": "NULLABLE", "description": "Validated claim status."},
        ],
    },
    "anz-cloud-migration.trusted_layer.policies_trusted": {
        "metadata": {
            "table_name": "policies_trusted",
            "dataset": "trusted_layer",
            "project": "anz-cloud-migration",
            "num_rows": 3821,
            "created": "2026-05-01 09:00:00.000000+00:00",
            "modified": "2026-05-14 00:08:00.000000+00:00",
            "description": "Validated and enriched policy records.",
        },
        "columns": [
            {"name": "policy_id",   "type": "STRING", "mode": "REQUIRED", "description": "Unique policy identifier."},
            {"name": "holder_id",   "type": "STRING", "mode": "NULLABLE", "description": "Linked policyholder ID."},
            {"name": "policy_type", "type": "STRING", "mode": "NULLABLE", "description": "Policy type."},
            {"name": "premium",     "type": "FLOAT",  "mode": "NULLABLE", "description": "Validated premium."},
        ],
    },
    "anz-cloud-migration.trusted_layer.policyholders_trusted": {
        "metadata": {
            "table_name": "policyholders_trusted",
            "dataset": "trusted_layer",
            "project": "anz-cloud-migration",
            "num_rows": 2088,
            "created": "2026-05-01 09:00:00.000000+00:00",
            "modified": "2026-05-14 00:03:00.000000+00:00",
            "description": "Validated and deduplicated policyholder records.",
        },
        "columns": [
            {"name": "holder_id",  "type": "STRING", "mode": "REQUIRED", "description": "Unique holder identifier."},
            {"name": "full_name",  "type": "STRING", "mode": "NULLABLE", "description": "Holder full name."},
            {"name": "risk_score", "type": "FLOAT",  "mode": "NULLABLE", "description": "Validated risk score."},
        ],
    },
    "anz-cloud-migration.analytics_layer.policy_performance_dashboard": {
        "metadata": {
            "table_name": "policy_performance_dashboard",
            "dataset": "analytics_layer",
            "project": "anz-cloud-migration",
            "num_rows": 18,
            "created": "2026-05-08 06:00:00.000000+00:00",
            "modified": "2026-05-11 10:00:00.000000+00:00",
            "description": "Policy performance metrics for executive dashboard reporting.",
        },
        "columns": [
            {"name": "policy_type",   "type": "STRING",  "mode": "NULLABLE", "description": "Policy category."},
            {"name": "total_premium", "type": "FLOAT",   "mode": "NULLABLE", "description": "Total premium collected."},
            {"name": "claim_ratio",   "type": "FLOAT",   "mode": "NULLABLE", "description": "Claims to premium ratio."},
        ],
    },
    "anz-cloud-migration.analytics_layer.customer_risk_dashboard": {
        "metadata": {
            "table_name": "customer_risk_dashboard",
            "dataset": "analytics_layer",
            "project": "anz-cloud-migration",
            "num_rows": 2088,
            "created": "2026-05-08 06:00:00.000000+00:00",
            "modified": "2026-05-11 10:05:00.000000+00:00",
            "description": "Customer risk profile dashboard for underwriting team.",
        },
        "columns": [
            {"name": "holder_id",  "type": "STRING", "mode": "NULLABLE", "description": "Policyholder identifier."},
            {"name": "risk_score", "type": "FLOAT",  "mode": "NULLABLE", "description": "Aggregated risk score."},
            {"name": "risk_band",  "type": "STRING", "mode": "NULLABLE", "description": "Risk category band."},
        ],
    },
}

# ── Primary table metadata ────────────────────────────────────────────────────
PRIMARY_TABLE_FQN = "bigquery:anz-cloud-migration.analytics_layer.claims_summary"
PRIMARY_METADATA = LINEAGE_TABLES_METADATA[
    "anz-cloud-migration.analytics_layer.claims_summary"
]["metadata"]
PRIMARY_COLUMNS = LINEAGE_TABLES_METADATA[
    "anz-cloud-migration.analytics_layer.claims_summary"
]["columns"]

# ── Full lineage data dict (as returned by ingest_lineage) ────────────────────
LINEAGE_DATA: dict = {
    "table":    PRIMARY_TABLE_FQN,
    "lineage":  LINEAGE_EDGES,
    "metadata": PRIMARY_METADATA,
    "columns":  PRIMARY_COLUMNS,
    "lineage_tables_metadata": LINEAGE_TABLES_METADATA,
}

# ── All 9 expected FQNs ───────────────────────────────────────────────────────
ALL_NODE_FQNS = sorted({
    "bigquery:" + k for k in LINEAGE_TABLES_METADATA
})

# ── Minimal valid LLM analysis response (for integration tests) ───────────────
MINIMAL_VALID_ANALYSIS_JSON = """{
  "summary": {
    "total_nodes": 9,
    "total_edges": 8,
    "pipeline_stages": 3,
    "overall_health": "Healthy",
    "top_observations": ["Three-branch fan-in to claims_summary from trusted layer."]
  },
  "key_components": {
    "source_systems": [
      {"name": "bigquery:anz-cloud-migration.landing_layer.claims_raw",
       "description": "Raw insurance claims from CRM with 1240 rows.",
       "type": "raw_ingestion"}
    ],
    "transformation_layers": [
      {"name": "bigquery:anz-cloud-migration.trusted_layer.claims_trusted",
       "logic_summary": "Cleansed and validated claims from claims_raw. 42 rows removed.",
       "type": "cleanse_validate"}
    ],
    "output_layers": [
      {"name": "bigquery:anz-cloud-migration.analytics_layer.claims_summary",
       "description": "Summary aggregation of claims by policy_type and claim_status.",
       "type": "analytical_mart",
       "consumers": ["bigquery:anz-cloud-migration.analytics_layer.policy_performance_dashboard"]}
    ]
  },
  "dependency_analysis": {
    "critical_chains": [
      {"chain_id": "CC-01",
       "nodes": [
         "bigquery:anz-cloud-migration.landing_layer.claims_raw",
         "bigquery:anz-cloud-migration.trusted_layer.claims_trusted",
         "bigquery:anz-cloud-migration.analytics_layer.claims_summary"
       ],
       "description": "Claims raw to summary chain.",
       "business_impact": "Claims reporting.",
       "risk_if_broken": "Finance dashboard will not refresh."}
    ],
    "highest_fanout_nodes": [
      {"node": "bigquery:anz-cloud-migration.analytics_layer.claims_summary",
       "downstream_count": 2,
       "dependents": [
         "bigquery:anz-cloud-migration.analytics_layer.policy_performance_dashboard",
         "bigquery:anz-cloud-migration.analytics_layer.customer_risk_dashboard"
       ]}
    ],
    "highest_fanin_nodes": [
      {"node": "bigquery:anz-cloud-migration.analytics_layer.claims_summary",
       "upstream_count": 3,
       "sources": [
         "bigquery:anz-cloud-migration.trusted_layer.claims_trusted",
         "bigquery:anz-cloud-migration.trusted_layer.policies_trusted",
         "bigquery:anz-cloud-migration.trusted_layer.policyholders_trusted"
       ]}
    ]
  },
  "risk_assessment": [
    {"risk_id": "R-01", "risk_type": "Stale Data",
     "affected_nodes": ["bigquery:anz-cloud-migration.analytics_layer.claims_summary"],
     "severity": "Medium", "rationale": "Modified 3 days before run (inferred from timestamps).",
     "mitigation": "Schedule daily refresh.",
     "confidence": "Medium", "evidence_type": "inferred"}
  ],
  "optimization_opportunities": [
    {"opportunity_id": "O-01", "type": "Partitioning",
     "affected_nodes": ["bigquery:anz-cloud-migration.landing_layer.claims_raw"],
     "description": "Partition claims_raw by submitted_at.",
     "suggested_action": "Add partition by submitted_at date.",
     "expected_benefit": "Reduced scan costs."}
  ],
  "anomalies": [
    {"anomaly_id": "A-01", "type": "Missing Column Description",
     "location": "bigquery:anz-cloud-migration.landing_layer.claims_raw",
     "description": "Column submitted_at has no description.",
     "resolution": "Add column description in BigQuery schema.",
     "validation_rules": []}
  ],
  "impact_analysis": [
    {"node": "bigquery:anz-cloud-migration.analytics_layer.claims_summary",
     "criticality": "High",
     "upstream_count": 3,
     "downstream_count": 2,
     "downstream_dependents": [
       "bigquery:anz-cloud-migration.analytics_layer.policy_performance_dashboard",
       "bigquery:anz-cloud-migration.analytics_layer.customer_risk_dashboard"
     ],
     "blast_radius": "2 downstream tables affected.",
     "mitigation": "Monitor freshness daily."}
  ],
  "recommendations": [
    {"priority": "P1", "title": "Add freshness monitoring",
     "description": "Set up alerts when claims_summary is older than 48h.",
     "linked_risks": ["R-01"], "linked_opportunities": [],
     "effort": "Low", "impact": "High"}
  ],
  "metadata": {
    "analysis_timestamp": "SYSTEM_WILL_INJECT",
    "analysis_goals": ["Risk identification", "Freshness analysis"],
    "lineage_tool_source": "Google Cloud Data Lineage API"
  }
}"""


