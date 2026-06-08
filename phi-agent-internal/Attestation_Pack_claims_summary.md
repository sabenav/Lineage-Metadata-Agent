# Audit Attestation

> Full evidence-backed attestation pack with lineage, controls, risks, and appendices.

| Field | Value |
|---|---|
| Generated | June 06, 2026 11:20 UTC |
| Source Tool |  |
| Target Audience | Auditors, governance councils, and control owners |
| Report Template | Audit Attestation |
| Analysis Goals | data lineage review; pipeline risk assessment; architectural optimisation |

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
9. [Appendix — Raw Lineage Data](#appendix--raw-lineage-data)

---

## 1. Summary

| Nodes | Edges | Pipeline Stages | Overall Health |
|---|---|---|---|
| 9 | 8 | 3 | [CRITICAL] Critical |

**Top Observations**

- Critical data staleness issue: All 9 tables in the pipeline are stale, with the final analytics tables being over 24 days out of date, indicating a complete pipeline failure.
- A single transformation table, `trusted_layer.policies_trusted`, acts as a critical fan-out node, creating a bottleneck and single point of failure for three downstream processes, including two dashboard feeds.
- The pipeline follows a standard 3-layer medallion architecture (Landing, Trusted, Analytics), but its operational effectiveness is compromised by the lack of data freshness.
- The longest dependency chain consists of 5 tables (4 hops), increasing latency and the risk of failure propagation from the `landing_layer` to the `analytics_layer`.

## 2. Key Components

### Source Systems

| Name | Type | Description |
|---|---|---|
| `bigquery:anz-cloud-migration.landing_layer.claims_raw` | raw_ingestion | Contains raw, unprocessed insurance claim data ingested from source systems. Each of the 10 rows represents a single, unique claim at submission. Key columns include `claim_id`, `policy_id`, and `claim_amount`. |
| `bigquery:anz-cloud-migration.landing_layer.policies_raw` | raw_ingestion | Initial landing area for raw insurance policy data from policy administration systems. Contains 10 rows, each representing a unique policy. Key columns include `policy_id`, `customer_id`, and `policy_type`. |
| `bigquery:anz-cloud-migration.landing_layer.policyholders_raw` | raw_ingestion | Contains raw, unprocessed data for 10 individual insurance policyholders. Serves as the initial staging area for customer information. Key columns include `customer_id`, `customer_name`, and `age`. |

### Transformation Layers

| Name | Type | Logic Summary |
|---|---|---|
| `bigquery:anz-cloud-migration.trusted_layer.policyholders_trusted` | cleanse_validate | Cleanses and validates raw data from `landing_layer.policyholders_raw`. Standardizes fields like `customer_name` and `status`, and enriches the data by adding a `risk_category` based on internal models. |
| `bigquery:anz-cloud-migration.trusted_layer.policies_trusted` | enrich_join | Enriches policy data from `landing_layer.policies_raw` by joining with `trusted_layer.policyholders_trusted` on `customer_id`. This join adds customer-level details like `customer_name` and `risk_category`. It also calculates new fields like `policy_duration_days`. |
| `bigquery:anz-cloud-migration.trusted_layer.claims_trusted` | enrich_join | Consolidates claim information by joining `landing_layer.claims_raw` with `trusted_layer.policies_trusted` on the `policy_id` key. This process enriches raw claims with policy and customer details such as `policy_type`, `policy_tier`, and `customer_name`. It also applies business logic to derive fields like `claim_severity` and `settlement_flag`. |

### Output / Serving Layers

| Name | Type | Description |
|---|---|---|
| `bigquery:anz-cloud-migration.analytics_layer.claims_summary` | analytical_mart | Provides a high-level summary of insurance claims, aggregated by `policy_type` and `claim_status`. It is designed for operational and financial reporting on claim volumes and values. The table contains metrics like `total_claims`, `total_claim_amount`, and `approved_claims`. |
| `bigquery:anz-cloud-migration.analytics_layer.customer_risk_dashboard` | dashboard_feed | A daily snapshot of key risk indicators per customer, designed to power the main Customer Risk Dashboard. It aggregates data from various sources to provide a summarized view for risk analysts and compliance officers. The grain is one row per customer risk category. |
| `bigquery:anz-cloud-migration.analytics_layer.policy_performance_dashboard` | dashboard_feed | A summarized view of insurance policy performance, used for high-level dashboards. It is aggregated by `policy_type` and `policy_tier` to allow business analysts and product managers to monitor KPIs like `total_policies` and `total_premium`. |

## 3. Dependency Analysis

### Critical Chains

**CC-01**: `bigquery:anz-cloud-migration.landing_layer.policyholders_raw → bigquery:anz-cloud-migration.trusted_layer.policyholders_trusted → bigquery:anz-cloud-migration.trusted_layer.policies_trusted → bigquery:anz-cloud-migration.trusted_layer.claims_trusted → bigquery:anz-cloud-migration.analytics_layer.claims_summary`
> This is the longest data path in the pipeline, representing the full end-to-end flow from raw policyholder data to the final aggregated claims summary. It involves cleansing customer data, joining it with policies, joining that with claims, and finally summarizing the results.
- **Business Impact**: This chain is essential for producing the `claims_summary` table, which supports high-level operational and financial reporting on claim volumes and financial impacts.
- **Risk if Broken**: A failure at any point in this 5-table chain will prevent the `claims_summary` report from updating, leading to stale financial and operational metrics for business leadership.

**CC-02**: `bigquery:anz-cloud-migration.landing_layer.policies_raw → bigquery:anz-cloud-migration.trusted_layer.policies_trusted → bigquery:anz-cloud-migration.trusted_layer.claims_trusted → bigquery:anz-cloud-migration.analytics_layer.claims_summary`
> This chain traces the flow of raw policy data through enrichment and integration with claims data, ultimately feeding into the claims summary.
- **Business Impact**: Crucial for ensuring that claims are correctly categorized by policy attributes (e.g., `policy_type`) in the final summary report.
- **Risk if Broken**: The `claims_summary` table would lack accurate policy context, potentially leading to miscategorized claim aggregates and flawed analysis.

**CC-03**: `bigquery:anz-cloud-migration.landing_layer.policyholders_raw → bigquery:anz-cloud-migration.trusted_layer.policyholders_trusted → bigquery:anz-cloud-migration.trusted_layer.policies_trusted → bigquery:anz-cloud-migration.analytics_layer.policy_performance_dashboard`
> This path links raw customer data to the policy performance dashboard, enabling performance analysis segmented by customer attributes.
- **Business Impact**: This chain powers the `policy_performance_dashboard`, which is used by product managers and leadership to monitor policy KPIs across different customer risk segments.
- **Risk if Broken**: The policy performance dashboard would not update, preventing analysis of policy profitability and retention by customer tier.

### Highest Fan-out Nodes

| Node | Downstream Count | Dependents |
|---|---|---|
| `bigquery:anz-cloud-migration.trusted_layer.policies_trusted` | 3 | bigquery:anz-cloud-migration.analytics_layer.customer_risk_dashboard, bigquery:anz-cloud-migration.analytics_layer.policy_performance_dashboard, bigquery:anz-cloud-migration.trusted_layer.claims_trusted |

### Highest Fan-in Nodes

| Node | Upstream Count | Sources |
|---|---|---|
| `bigquery:anz-cloud-migration.trusted_layer.claims_trusted` | 2 | bigquery:anz-cloud-migration.landing_layer.claims_raw, bigquery:anz-cloud-migration.trusted_layer.policies_trusted |
| `bigquery:anz-cloud-migration.trusted_layer.policies_trusted` | 2 | bigquery:anz-cloud-migration.landing_layer.policies_raw, bigquery:anz-cloud-migration.trusted_layer.policyholders_trusted |

## 4. Risk Assessment

| ID | Risk Type | Affected Nodes | Severity | Rationale | Mitigation |
|---|---|---|---|---|---|
| `R-01` | Data Staleness | bigquery:anz-cloud-migration.analytics_layer.claims_summary, bigquery:anz-cloud-migration.analytics_layer.customer_risk_dashboard, bigquery:anz-cloud-migration.analytics_layer.policy_performance_dashboard, bigquery:anz-cloud-migration.landing_layer.claims_raw, bigquery:anz-cloud-migration.landing_layer.policies_raw, bigquery:anz-cloud-migration.landing_layer.policyholders_raw, bigquery:anz-cloud-migration.trusted_layer.claims_trusted, bigquery:anz-cloud-migration.trusted_layer.policies_trusted, bigquery:anz-cloud-migration.trusted_layer.policyholders_trusted | [HIGH] High | All 9 tables in the lineage are stale, with the target table `claims_summary` not having been updated for over 625 hours (26 days). This indicates a complete failure of the data ingestion and transformation pipeline, rendering all downstream analytics and dashboards unreliable for business decisions. | Immediately investigate the root cause of the ETL/ELT job failures. Restart the pipeline from the landing layer. Implement comprehensive monitoring and alerting on data freshness SLAs for all layers to enable proactive detection of future failures. |
| `R-02` | Single Point of Failure | bigquery:anz-cloud-migration.trusted_layer.policies_trusted | [MEDIUM] Medium | The `trusted_layer.policies_trusted` table is a fan-out node that serves as the single source for three critical downstream tables, including `claims_trusted` and two analytics dashboards. An issue with this table's generation will halt updates for a significant portion of the analytics ecosystem. | Implement enhanced, specific monitoring and data quality checks for the job that creates `policies_trusted`. Document its critical role and establish a clear escalation path for any failures. Consider creating separate, tailored data marts if the downstream use cases diverge significantly. |
| `R-03` | Data Type Ambiguity | bigquery:anz-cloud-migration.analytics_layer.claims_summary, bigquery:anz-cloud-migration.trusted_layer.claims_trusted, bigquery:anz-cloud-migration.landing_layer.claims_raw | [LOW] Low | Multiple financial columns such as `claim_amount` and `total_claim_amount` are defined as INTEGER. This is ambiguous and can lead to misinterpretation (e.g., representing cents vs. base currency) or precision loss during calculations. The `avg_claim_amount` is a FLOAT, which can introduce floating-point inaccuracies. | Standardize all monetary columns across the pipeline to use a fixed-precision data type like BigQuery's NUMERIC or BIGNUMERIC. This ensures accuracy and consistency in all financial calculations and reporting. |

## 5. Optimization Opportunities

### `O-01` — Schema Refinement

- **Affected Nodes**: bigquery:anz-cloud-migration.trusted_layer.policies_trusted, bigquery:anz-cloud-migration.trusted_layer.claims_trusted
- **Issue**: The `customer_name` column is propagated from `policyholders_trusted` into both `policies_trusted` and `claims_trusted`. While this denormalization can simplify queries, it increases storage and complicates the update logic, as a change to a customer's name needs to be cascaded.
- **Action**: For the `trusted_layer`, consider removing the `customer_name` column from `policies_trusted` and `claims_trusted`. This data can be joined from the `policyholders_trusted` source of truth when building the final `analytics_layer` tables or through views, enforcing normalization in the trusted zone.
- **Expected Benefit**: Reduced data redundancy, lower storage costs, and simplified pipeline logic by ensuring customer name is updated in only one location (`policyholders_trusted`).

### `O-02` — Query-Time Computation

- **Affected Nodes**: bigquery:anz-cloud-migration.analytics_layer.claims_summary
- **Issue**: The `avg_claim_amount` column is pre-calculated and stored in the `claims_summary` table. Given the table's low cardinality (6 rows), this calculation is trivial and can be performed at query time without performance impact.
- **Action**: Remove the `avg_claim_amount` column from the table and the ETL process. Replace the table with a view or instruct users to calculate the average on-the-fly using `SAFE_DIVIDE(total_claim_amount, total_claims)`. This simplifies the pipeline and ensures the average is always consistent with the totals.
- **Expected Benefit**: Simplified ETL logic, reduced storage, and guaranteed consistency between total and average amounts.

## 6. Anomalies / Issues

### `A-01` — Low Row Count

- **Location**: `bigquery:anz-cloud-migration.analytics_layer.claims_summary`
- **Description**: The table `claims_summary` has only 6 rows. As this table's description states it 'aggregates claim data based on specific characteristics' and its schema includes grouping columns `policy_type` and `claim_status`, this low row count is not an error. It correctly reflects a low cardinality of distinct policy type/status combinations in the source data.
- **Resolution**: No action required. This is an expected outcome of the aggregation.

### `A-02` — Inferred Data Integrity Rule

- **Location**: `bigquery:anz-cloud-migration.analytics_layer.claims_summary`
- **Description**: The table contains `approved_claims` and `total_claims`. Logically, the number of approved claims should never exceed the total number of claims for any given group.
- **Resolution**: Implement a data quality check in the pipeline or a post-load validation test to ensure `approved_claims <= total_claims` for all rows.

### `A-03` — Inferred Data Integrity Rule

- **Location**: `bigquery:anz-cloud-migration.analytics_layer.claims_summary`
- **Description**: The columns `total_claims`, `total_claim_amount`, `avg_claim_amount`, and `approved_claims` represent counts and financial amounts that should not be negative.
- **Resolution**: Implement data quality checks to ensure these columns have values greater than or equal to zero.

## 7. Impact Analysis

### `bigquery:anz-cloud-migration.landing_layer.policyholders_raw` — [HIGH] High Criticality

- **Downstream Dependents**: bigquery:anz-cloud-migration.analytics_layer.claims_summary, bigquery:anz-cloud-migration.analytics_layer.customer_risk_dashboard, bigquery:anz-cloud-migration.analytics_layer.policy_performance_dashboard, bigquery:anz-cloud-migration.trusted_layer.claims_trusted, bigquery:anz-cloud-migration.trusted_layer.policies_trusted, bigquery:anz-cloud-migration.trusted_layer.policyholders_trusted
- **Blast Radius**: A failure or data quality issue in this root table will propagate through the entire pipeline, affecting all trusted and analytics tables. It impacts claims, policy, and customer risk reporting.
- **Mitigation**: Implement strict data quality checks and schema validation upon ingestion. Monitor for load failures and delays.

### `bigquery:anz-cloud-migration.landing_layer.policies_raw` — [HIGH] High Criticality

- **Downstream Dependents**: bigquery:anz-cloud-migration.analytics_layer.claims_summary, bigquery:anz-cloud-migration.analytics_layer.customer_risk_dashboard, bigquery:anz-cloud-migration.analytics_layer.policy_performance_dashboard, bigquery:anz-cloud-migration.trusted_layer.claims_trusted, bigquery:anz-cloud-migration.trusted_layer.policies_trusted
- **Blast Radius**: As a root node, issues here impact all downstream policy, claim, and customer analytics. It is critical for contextualizing claims and analyzing policy performance.
- **Mitigation**: Enforce schema validation and data quality checks at ingestion. Monitor source system availability and data delivery timeliness.

### `bigquery:anz-cloud-migration.landing_layer.claims_raw` — [HIGH] High Criticality

- **Downstream Dependents**: bigquery:anz-cloud-migration.analytics_layer.claims_summary, bigquery:anz-cloud-migration.trusted_layer.claims_trusted
- **Blast Radius**: Directly impacts the core claims processing lineage, affecting both the detailed trusted claims table and the final claims summary report.
- **Mitigation**: Implement ingestion monitoring and validation for key fields like `claim_id` and `claim_amount`.

### `bigquery:anz-cloud-migration.trusted_layer.policyholders_trusted` — [MEDIUM] Medium Criticality

- **Downstream Dependents**: bigquery:anz-cloud-migration.analytics_layer.claims_summary, bigquery:anz-cloud-migration.analytics_layer.customer_risk_dashboard, bigquery:anz-cloud-migration.analytics_layer.policy_performance_dashboard, bigquery:anz-cloud-migration.trusted_layer.claims_trusted, bigquery:anz-cloud-migration.trusted_layer.policies_trusted
- **Blast Radius**: Impacts all downstream tables that require enriched customer information, including all three analytics layer tables.
- **Mitigation**: Ensure robust cleansing and validation logic. Monitor for nulls in critical columns like `customer_id` and `risk_category`.

### `bigquery:anz-cloud-migration.trusted_layer.policies_trusted` — [HIGH] High Criticality

- **Downstream Dependents**: bigquery:anz-cloud-migration.analytics_layer.claims_summary, bigquery:anz-cloud-migration.analytics_layer.customer_risk_dashboard, bigquery:anz-cloud-migration.analytics_layer.policy_performance_dashboard, bigquery:anz-cloud-migration.trusted_layer.claims_trusted
- **Blast Radius**: This is a critical fan-out node. A failure here breaks the claims enrichment process and halts updates to both the customer risk and policy performance dashboards.
- **Mitigation**: Prioritize monitoring and testing for the job creating this table. Validate join integrity with upstream sources.

### `bigquery:anz-cloud-migration.trusted_layer.claims_trusted` — [MEDIUM] Medium Criticality

- **Downstream Dependents**: bigquery:anz-cloud-migration.analytics_layer.claims_summary
- **Blast Radius**: Serves as the direct source for the `claims_summary` table. Any issues will directly impact high-level claims reporting.
- **Mitigation**: Implement data quality checks on key metrics and status fields before they are aggregated into the analytics layer.

### `bigquery:anz-cloud-migration.analytics_layer.claims_summary` — [HIGH] High Criticality

- **Downstream Dependents**: —
- **Blast Radius**: Terminal node. As a key reporting table, its unavailability or staleness directly impacts business users in operations and finance.
- **Mitigation**: Ensure upstream data freshness and implement checks on the final aggregated values to catch anomalies.

### `bigquery:anz-cloud-migration.analytics_layer.customer_risk_dashboard` — [HIGH] High Criticality

- **Downstream Dependents**: —
- **Blast Radius**: Terminal node. This is a dashboard feed for risk analysts and compliance. Failures directly impact the ability to monitor customer risk.
- **Mitigation**: Monitor the freshness of this table against its SLA. Validate that key metrics like `total_customers` are reasonable.

### `bigquery:anz-cloud-migration.analytics_layer.policy_performance_dashboard` — [HIGH] High Criticality

- **Downstream Dependents**: —
- **Blast Radius**: Terminal node. This table feeds a dashboard for business analysts and leadership. Failures prevent monitoring of policy performance KPIs.
- **Mitigation**: Monitor table freshness. Implement checks to ensure totals like `total_premium` align with expectations.

## 8. Recommendations

### [P1] [P1] Investigate and Resolve End-to-End Pipeline Staleness

All tables in the lineage are over 24 days stale, indicating a systemic failure in the data pipeline's execution. This is a critical issue that invalidates all downstream analytics. An immediate investigation into the ETL/ELT orchestration, starting from the landing zone, is required to identify and fix the root cause.

| Effort | Impact | Linked Risks | Linked Opportunities |
|---|---|---|---|
| Medium | High | R-01 | None |

### [P2] [P2] Establish Proactive Data Quality Monitoring and Alerting

Several potential data quality issues were identified, including ambiguous integer-based financial columns and missing integrity checks (e.g., `approved_claims <= total_claims`). A data quality framework with automated tests and alerts should be implemented across all layers to catch these issues before they impact reporting.

| Effort | Impact | Linked Risks | Linked Opportunities |
|---|---|---|---|
| Medium | High | R-03 | None |

### [P3] [P3] Harden and Monitor Critical Path Nodes

The `trusted_layer.policies_trusted` table is a single point of failure for three downstream assets. This node, along with other critical path tables, should have enhanced, targeted monitoring and more stringent quality gates to reduce the risk of widespread outages.

| Effort | Impact | Linked Risks | Linked Opportunities |
|---|---|---|---|
| Low | Medium | R-02 | O-01 |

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

_Audit Attestation — Confidential_
