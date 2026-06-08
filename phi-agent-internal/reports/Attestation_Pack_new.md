# Attestation Pack

> Data Engineering — Lineage Intelligence

| Field | Value |
|---|---|
| Generated | May 14, 2026 06:22 UTC |
| Source Tool | Internal Analysis from Provided Metadata |
| Analysis Goals | Data lineage review; Pipeline risk assessment; Architectural optimisation |

---

## Table of Contents

1. [Summary](#1-summary)
2. [Key Components](#2-key-components)
3. [Dependency Analysis](#3-dependency-analysis)
4. [Risk Assessment](#4-risk-assessment)
5. [Optimization Opportunities](#5-optimization-opportunities)
6. [Anomalies / Issues](#6-anomalies--issues)
7. [Impact Analysis](#7-impact-analysis)
8. [Recommendations](#8-recommendations)

---

## 1. Summary

| Nodes | Edges | Pipeline Stages | Overall Health |
|---|---|---|---|
| 9 | 8 | 3 | [AT RISK] At Risk |

**Top Observations**

- The final analytics table 'claims_summary' has an anomalously low row count (6 rows), suggesting a severe data filtering error or that it is not a production asset.
- The 'policies_trusted' table is a critical single point of failure, feeding three separate analytics outputs.
- Inconsistent and potentially inaccurate data types (INTEGER, FLOAT) are used for financial values instead of a fixed-precision type like NUMERIC.
- The pipeline follows a logical 3-stage (landing, trusted, analytics) medallion architecture.

## 2. Key Components

### Source Systems

| Name | Type | Description |
|---|---|---|
| `bigquery:anz-cloud-migration.landing_layer.claims_raw` | raw_ingestion | Represents the initial ingestion point for raw claims records. Metadata such as row count and modification time is not available, but it is the ultimate source for all claim-specific data in the pipeline. |
| `bigquery:anz-cloud-migration.landing_layer.policies_raw` | raw_ingestion | Represents the initial ingestion point for raw insurance policy records. Metadata such as row count and modification time is not available, but it is the source for policy details. |
| `bigquery:anz-cloud-migration.landing_layer.policyholders_raw` | raw_ingestion | Represents the initial ingestion point for raw policyholder (customer) records. Metadata such as row count and modification time is not available, but it is the source for customer details. |

### Transformation Layers

| Name | Type | Logic Summary |
|---|---|---|
| `bigquery:anz-cloud-migration.trusted_layer.policyholders_trusted` | cleanse_validate | This layer processes data from 'policyholders_raw'. The logic likely involves cleansing, standardizing, and deduplicating raw policyholder records to create a conformed master list of policyholders. |
| `bigquery:anz-cloud-migration.trusted_layer.policies_trusted` | enrich_join | This layer joins data from 'policies_raw' and 'policyholders_trusted'. The logic enriches policy information with cleansed policyholder details, likely joining on a policyholder ID, to create a comprehensive and trusted view of policies. |
| `bigquery:anz-cloud-migration.trusted_layer.claims_trusted` | enrich_join | This layer joins data from 'claims_raw' and the enriched 'policies_trusted' table. The logic enriches raw claim data with detailed policy and policyholder information, likely joining on a policy ID, to create a trusted, denormalized claims dataset for downstream analysis. |

### Output / Serving Layers

| Name | Type | Description |
|---|---|---|
| `bigquery:anz-cloud-migration.analytics_layer.claims_summary` | analytical_mart | This table provides aggregated insurance claim information, as stated in its description: 'summarized information about insurance claims'. It answers questions about claim volumes and financial impacts by policy type and status, using columns like 'total_claims' and 'total_claim_amount'. |
| `bigquery:anz-cloud-migration.analytics_layer.policy_performance_dashboard` | dashboard_feed | Inferred from its name and source ('policies_trusted'), this table likely feeds a dashboard analyzing policy performance metrics. It serves business questions related to the effectiveness and profitability of different policies. |
| `bigquery:anz-cloud-migration.analytics_layer.customer_risk_dashboard` | dashboard_feed | Inferred from its name and source ('policies_trusted'), this table likely feeds a dashboard for assessing customer risk profiles. It supports business decisions related to underwriting and risk management. |

## 3. Dependency Analysis

### Critical Chains

**CC-01**: `bigquery:anz-cloud-migration.landing_layer.policyholders_raw → bigquery:anz-cloud-migration.trusted_layer.policyholders_trusted → bigquery:anz-cloud-migration.landing_layer.policies_raw → bigquery:anz-cloud-migration.trusted_layer.policies_trusted → bigquery:anz-cloud-migration.landing_layer.claims_raw → bigquery:anz-cloud-migration.trusted_layer.claims_trusted → bigquery:anz-cloud-migration.analytics_layer.claims_summary`
> This end-to-end chain processes raw policyholder, policy, and claim data into a final summary report. Data is ingested in the landing layer, then progressively cleaned and joined in the trusted layer, where claims are enriched with policy and policyholder details. Finally, the trusted claims data is aggregated into the 'claims_summary' table to provide high-level financial and operational metrics.
- **Business Impact**: This chain directly supports high-level operational and financial reporting on insurance claims, as described in the target table's metadata. It is essential for understanding claim volumes, financial liability, and processing outcomes.
- **Risk if Broken**: A failure in this chain would prevent the 'claims_summary' table from updating, leading to stale or unavailable data for financial and operational reports. This could delay financial reconciliation and obscure emerging trends in claim activity.

### Highest Fan-out Nodes

| Node | Downstream Count | Dependents |
|---|---|---|
| `bigquery:anz-cloud-migration.trusted_layer.policies_trusted` | 3 | bigquery:anz-cloud-migration.trusted_layer.claims_trusted, bigquery:anz-cloud-migration.analytics_layer.policy_performance_dashboard, bigquery:anz-cloud-migration.analytics_layer.customer_risk_dashboard |

### Highest Fan-in Nodes

| Node | Upstream Count | Sources |
|---|---|---|
| `bigquery:anz-cloud-migration.trusted_layer.claims_trusted` | 2 | bigquery:anz-cloud-migration.landing_layer.claims_raw, bigquery:anz-cloud-migration.trusted_layer.policies_trusted |
| `bigquery:anz-cloud-migration.trusted_layer.policies_trusted` | 2 | bigquery:anz-cloud-migration.landing_layer.policies_raw, bigquery:anz-cloud-migration.trusted_layer.policyholders_trusted |

## 4. Risk Assessment

| ID | Risk Type | Affected Nodes | Severity | Rationale | Mitigation |
|---|---|---|---|---|---|
| `R-01` | Single Point of Failure | bigquery:anz-cloud-migration.trusted_layer.policies_trusted, bigquery:anz-cloud-migration.trusted_layer.claims_trusted, bigquery:anz-cloud-migration.analytics_layer.policy_performance_dashboard, bigquery:anz-cloud-migration.analytics_layer.customer_risk_dashboard | [HIGH] High | The 'policies_trusted' table is a critical dependency for three separate analytics outputs. A failure or data quality issue in this single table will simultaneously break the claims summary, policy performance, and customer risk data flows, causing widespread reporting impact. | Implement enhanced monitoring, alerting, and data quality checks specifically for 'policies_trusted'. Ensure comprehensive regression testing is performed before any changes are deployed to its upstream logic. Formalize an SLA for this table. |
| `R-02` | Data Quality Issue | bigquery:anz-cloud-migration.analytics_layer.claims_summary | [HIGH] High | The target table 'claims_summary' has only 6 rows. For a table described as supporting 'high-level operational and financial reporting', this number is exceptionally low and strongly indicates a pipeline error, an incorrect filter, or that the table is not suitable for production use. | Immediately investigate the aggregation query that populates 'claims_summary' from 'claims_trusted'. Validate the logic against business requirements and compare row counts at each stage to identify where data is being dropped. Confirm if this is a test table or intended for production. |
| `R-03` | Inaccurate Financial Data Type | bigquery:anz-cloud-migration.analytics_layer.claims_summary | [MEDIUM] Medium | The table uses INTEGER for 'total_claim_amount' and FLOAT for 'avg_claim_amount'. Using floating-point numbers for financial calculations can lead to precision errors. Using an integer type for a total amount prevents representation of cents or fractional currency, which can cause silent rounding errors in aggregations. | Refactor the table schema to use a fixed-precision data type like NUMERIC or BIGNUMERIC for all columns representing monetary values ('total_claim_amount', 'avg_claim_amount'). |

## 5. Optimization Opportunities

### `O-01` — Redundant Calculation

- **Affected Nodes**: bigquery:anz-cloud-migration.analytics_layer.claims_summary
- **Issue**: The column 'avg_claim_amount' is directly derivable from 'total_claim_amount' and 'total_claims'. Storing this pre-calculated value adds minor complexity to the ETL and consumes storage. It can be calculated on-the-fly at query time.
- **Action**: Remove the 'avg_claim_amount' column from the physical table. Replace it with a calculation in a logical view built on top of 'claims_summary' or compute it directly in downstream BI tools. This ensures the average is always consistent with the total and count.
- **Expected Benefit**: Simplified ETL pipeline, reduced storage footprint, and guaranteed consistency of the average value.

### `O-02` — Architectural Simplification

- **Affected Nodes**: bigquery:anz-cloud-migration.trusted_layer.policies_trusted, bigquery:anz-cloud-migration.trusted_layer.claims_trusted
- **Issue**: The trusted layer involves a sequential join: policyholders are joined to policies, and then policies are joined to claims. If performance is not a concern, this could be simplified. However, the current structure creates a useful, reusable 'policies_trusted' asset.
- **Action**: No immediate action. However, if the 'policies_trusted' table becomes a bottleneck, consider if the downstream processes could join all three raw tables directly. For now, focus on optimizing and monitoring the existing 'policies_trusted' node.
- **Expected Benefit**: Potential for future performance tuning if the current fan-out node becomes a bottleneck.

## 6. Anomalies / Issues

### `A-01` — Anomalous Row Count

- **Location**: `bigquery:anz-cloud-migration.analytics_layer.claims_summary`
- **Description**: The table 'claims_summary' contains only 6 rows, which is inconsistent with its stated purpose for 'high-level operational and financial reporting'. Production summary tables are expected to have significantly more data unless the grouping criteria are extremely narrow.
- **Resolution**: Validate the aggregation logic that creates this table. Confirm with business stakeholders if a 6-row summary is expected. Check for unintentional 'LIMIT' clauses or incorrect 'WHERE' filters in the upstream transformation.

### `A-02` — Missing Metadata

- **Location**: `bigquery:anz-cloud-migration.landing_layer.claims_raw`
- **Description**: No metadata (row counts, descriptions, timestamps, column details) is available for any of the source 'landing_layer' or intermediate 'trusted_layer' tables. This lack of documentation creates operational risk and hinders debugging and analysis.
- **Resolution**: Implement a data governance practice to systematically document all data assets in the pipeline. At a minimum, add table descriptions and ensure column descriptions are populated for all tables.

## 7. Impact Analysis

### `bigquery:anz-cloud-migration.trusted_layer.policies_trusted` — [HIGH] High Criticality

- **Downstream Dependents**: bigquery:anz-cloud-migration.trusted_layer.claims_trusted, bigquery:anz-cloud-migration.analytics_layer.policy_performance_dashboard, bigquery:anz-cloud-migration.analytics_layer.customer_risk_dashboard
- **Blast Radius**: A failure or data corruption in this table will have a wide blast radius, affecting three distinct analytical outputs. It would simultaneously corrupt or disable reporting for claims analysis, policy performance monitoring, and customer risk assessment, impacting multiple business functions.
- **Mitigation**: Due to its high criticality, this table should have the highest level of monitoring, data quality validation, and change control. Consider creating read-only access for most users and tightly controlling write permissions. An explicit owner should be assigned.

## 8. Recommendations

### [P1] [P1] Investigate Anomalous Row Count in Claims Summary

The most critical finding is the 6-row count in 'claims_summary'. This must be investigated immediately to determine if it's a critical pipeline failure or if the table is a non-production asset. This impacts the trustworthiness of the entire pipeline.

| Effort | Impact | Linked Risks | Linked Opportunities |
|---|---|---|---|
| Medium | High | R-02 | None |

### [P2] [P2] Mitigate Single Point of Failure at 'policies_trusted'

Address the high risk posed by the 'policies_trusted' table, which feeds three downstream analytics products. Implement enhanced monitoring, data quality checks, and formalize an SLA to reduce the risk of widespread outages.

| Effort | Impact | Linked Risks | Linked Opportunities |
|---|---|---|---|
| Medium | High | R-01 | None |

### [P2] [P2] Standardize Financial Data Types

Correct the use of INTEGER and FLOAT for monetary values in 'claims_summary'. Refactor the schema to use the NUMERIC data type for 'total_claim_amount' and 'avg_claim_amount' to ensure financial accuracy.

| Effort | Impact | Linked Risks | Linked Opportunities |
|---|---|---|---|
| Low | Medium | R-03 | None |

### [P3] [P3] Enrich Pipeline Metadata

Systematically add metadata (descriptions, column details) to all tables in the landing and trusted layers. This foundational work improves maintainability, reduces debugging time, and enables better data governance.

| Effort | Impact | Linked Risks | Linked Opportunities |
|---|---|---|---|
| Medium | Medium | None | None |

### [P3] [P3] Optimize Derived Column Calculation

Consider removing the pre-calculated 'avg_claim_amount' from the 'claims_summary' table and computing it on-the-fly in a view or BI tool to simplify the ETL and ensure consistency.

| Effort | Impact | Linked Risks | Linked Opportunities |
|---|---|---|---|
| Low | Low | None | O-01 |

---

## Appendix — Raw Lineage Data

```json
{
  "table": "bigquery:anz-cloud-migration.analytics_layer.claims_summary",
  "lineage": [
    {
      "source": "bigquery:anz-cloud-migration.trusted_layer.claims_trusted",
      "target": "bigquery:anz-cloud-migration.analytics_layer.claims_summary"
    },
    {
      "source": "bigquery:anz-cloud-migration.trusted_layer.policies_trusted",
      "target": "bigquery:anz-cloud-migration.trusted_layer.claims_trusted"
    },
    {
      "source": "bigquery:anz-cloud-migration.landing_layer.claims_raw",
      "target": "bigquery:anz-cloud-migration.trusted_layer.claims_trusted"
    },
    {
      "source": "bigquery:anz-cloud-migration.landing_layer.policies_raw",
      "target": "bigquery:anz-cloud-migration.trusted_layer.policies_trusted"
    },
    {
      "source": "bigquery:anz-cloud-migration.trusted_layer.policyholders_trusted",
      "target": "bigquery:anz-cloud-migration.trusted_layer.policies_trusted"
    },
    {
      "source": "bigquery:anz-cloud-migration.trusted_layer.policies_trusted",
      "target": "bigquery:anz-cloud-migration.analytics_layer.policy_performance_dashboard"
    },
    {
      "source": "bigquery:anz-cloud-migration.trusted_layer.policies_trusted",
      "target": "bigquery:anz-cloud-migration.analytics_layer.customer_risk_dashboard"
    },
    {
      "source": "bigquery:anz-cloud-migration.landing_layer.policyholders_raw",
      "target": "bigquery:anz-cloud-migration.trusted_layer.policyholders_trusted"
    }
  ]
}
```

---

_Attestation Pack — Confidential_
