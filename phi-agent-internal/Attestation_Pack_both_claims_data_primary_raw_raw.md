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
| 2 | 1 | 2 | [CRITICAL] Critical |

**Top Observations**

- Critical data staleness: All tables in the lineage are stale, with the source not updated for over 111 hours.
- Severe schema degradation: The transformation from bronze to silver layer results in obfuscated, duplicated, and poorly named columns, losing critical business context.
- Lack of documentation: No table or column descriptions are provided, increasing the risk of data misinterpretation.
- Potential for incorrect data transformation logic, indicated by a drastic, non-intuitive schema change with no change in row count.

## 2. Key Components

### Source Systems

| Name | Type | Description |
|---|---|---|
| `bigquery:anz-cloud-migration.phi_bronze_insurance.claims_data_primary_raw_raw` | raw_ingestion | Raw ingestion table for primary insurance claims data, containing 8000 rows. It captures detailed policy, customer, and claim event information from a source system. Key columns include 'customer_id', 'policy_id', 'claim_id', and 'total_claim_amount'. |

### Transformation Layers

| Name | Type | Logic Summary |
|---|---|---|
| `bigquery:anz-cloud-migration.phi_silver_raw_us.both_claims_data_primary_raw_raw` | conform | Transforms data from 'bigquery:anz-cloud-migration.phi_bronze_insurance.claims_data_primary_raw_raw' by reshaping and renaming columns into a generic, FHIR-like structure. The transformation appears to be 1:1 on rows (8000 in, 8000 out) but drastically changes the schema, obfuscating original column meanings (e.g., 'total_claim_amount' becomes one of several 'Claim_total_N' columns). No clear joins, aggregations, or filtering are evident. |

### Output / Serving Layers

| Name | Type | Description |
|---|---|---|
| `bigquery:anz-cloud-migration.phi_silver_raw_us.both_claims_data_primary_raw_raw` | operational_extract | This table serves as the endpoint of the current lineage path. It is intended to be a conformed silver-layer representation of claims data. However, due to its poor schema design with duplicated, undocumented, and generically named columns (e.g., 'Claim_total_1', 'Claim_total_2'), it is not suitable for direct analytical consumption and requires significant downstream processing. |

## 3. Dependency Analysis

### Critical Chains

**CC-01**: `bigquery:anz-cloud-migration.phi_bronze_insurance.claims_data_primary_raw_raw → bigquery:anz-cloud-migration.phi_silver_raw_us.both_claims_data_primary_raw_raw`
> This is the primary data flow for insurance claims, moving from raw ingestion in the bronze layer to a conformed, but poorly structured, state in the silver layer. It represents the complete journey of a claim record through this part of the data platform.
- **Business Impact**: This chain is the foundation for all subsequent processing of primary claims data. Any analysis, reporting, or downstream application relying on conformed claims data depends on this pipeline's successful and correct execution.
- **Risk if Broken**: Failure in this chain would halt the flow of all primary claims data, preventing any updates to downstream systems or analytics. Given the staleness and schema issues, the data is already unreliable, but a breakage would cause a complete data outage for consumers of this pipeline.

### Highest Fan-out Nodes

_None._

### Highest Fan-in Nodes

_None._

## 4. Risk Assessment

| ID | Risk Type | Affected Nodes | Severity | Rationale | Mitigation |
|---|---|---|---|---|---|
| `R-01` | Data Staleness | bigquery:anz-cloud-migration.phi_bronze_insurance.claims_data_primary_raw_raw, bigquery:anz-cloud-migration.phi_silver_raw_us.both_claims_data_primary_raw_raw | [HIGH] High | Both tables in the lineage are stale, exceeding the 48-hour threshold. The source table was last updated 111.5 hours ago, and the downstream silver table 96.69 hours ago. This indicates a failed or stalled ETL process, rendering any analysis based on this data outdated and unreliable. | Investigate the ETL job responsible for populating these tables. Check for execution errors, scheduling issues, or upstream data delays. Implement monitoring and alerting on job execution status and data freshness. |
| `R-02` | Schema Degradation | bigquery:anz-cloud-migration.phi_silver_raw_us.both_claims_data_primary_raw_raw | [HIGH] High | The transformation from the bronze to the silver table results in a severe loss of data clarity. Well-defined columns like 'total_claim_amount' and 'customer_id' are mapped to ambiguous, duplicated, and generic names like 'Claim_total', 'Claim_total_1', 'Claim_patient', and 'Observation_subject'. This obfuscation makes the data difficult to use and prone to misinterpretation. | Redesign the transformation logic and the silver table schema. The new schema should use clear, descriptive column names that preserve the business context from the source. Consolidate duplicated columns into a more logical structure (e.g., using arrays or a normalized format). |
| `R-03` | Missing Documentation | bigquery:anz-cloud-migration.phi_bronze_insurance.claims_data_primary_raw_raw, bigquery:anz-cloud-migration.phi_silver_raw_us.both_claims_data_primary_raw_raw | [MEDIUM] Medium | Neither table has a description in its metadata, and the vast majority of columns are also undocumented. This forces data consumers to guess the meaning and purpose of tables and fields, increasing development time and the risk of incorrect analysis. | Establish and enforce a policy requiring documentation for all data assets. Populate the 'description' field for all tables and columns in the BigQuery metadata, explaining their purpose, source, and business context. |
| `R-04` | Single Point of Failure | bigquery:anz-cloud-migration.phi_bronze_insurance.claims_data_primary_raw_raw | [MEDIUM] Medium | The entire pipeline depends on a single root table. Any corruption, delay, or failure in the ingestion process for 'phi_bronze_insurance.claims_data_primary_raw_raw' will halt the entire downstream flow, as there are no alternative data sources. | Implement robust monitoring, validation, and backup/recovery procedures for the source table. For critical use cases, consider establishing redundant data ingestion paths. |

## 5. Optimization Opportunities

### `O-01` — Schema Refactoring

- **Affected Nodes**: bigquery:anz-cloud-migration.phi_silver_raw_us.both_claims_data_primary_raw_raw
- **Issue**: The silver table schema is highly inefficient and confusing, with numerous duplicated columns for the same concept (e.g., 'Claim_total', 'Claim_total_1', 'Claim_total_2', 'Claim_total_3'). This indicates a flawed data modeling approach, likely a pivot that was incorrectly flattened.
- **Action**: Redesign the silver table. Consolidate the 'Claim_total_N' columns into a single, well-defined field, potentially using a different table structure if multiple values per claim are necessary (e.g., a related line-item table). Rename all columns to reflect their business meaning, referencing the source bronze table for clarity.
- **Expected Benefit**: Improved data usability, reduced risk of analytical errors, simplified query logic, and potentially reduced storage costs.

### `O-02` — Pipeline Logic Simplification

- **Affected Nodes**: bigquery:anz-cloud-migration.phi_silver_raw_us.both_claims_data_primary_raw_raw
- **Issue**: The transformation from bronze to silver appears to be an overly complex and destructive renaming exercise, as the row count remains identical. The value of this transformation is questionable given the resulting schema degradation.
- **Action**: Re-evaluate the business requirement for the FHIR-like schema in the silver layer. If it is not a hard requirement, create a new silver table that cleans and enriches the bronze data while preserving its clear structure. If the FHIR model is required, the mapping must be documented and corrected to be logical and non-destructive.
- **Expected Benefit**: A more maintainable, understandable, and reliable ETL pipeline. Faster onboarding for developers and analysts working with the data.

## 6. Anomalies / Issues

### `A-01` — Suspicious Column Duplication

- **Location**: `bigquery:anz-cloud-migration.phi_silver_raw_us.both_claims_data_primary_raw_raw`
- **Description**: The table contains multiple columns that appear to represent the same metric, such as 'Claim_total', 'Claim_total_1', 'Claim_total_2', 'Claim_total_3', and 'ExplanationOfBenefit_total_amount', 'ExplanationOfBenefit_total_amount_1'. This pattern is repeated for other concepts like dates, status, and location.
- **Resolution**: Investigate the source transformation logic. These columns should be consolidated into a single field or a structured/repeated field to represent the data accurately.

### `A-02` — Semantic Degradation

- **Location**: `bigquery:anz-cloud-migration.phi_silver_raw_us.both_claims_data_primary_raw_raw`
- **Description**: The transformation from the bronze table has replaced clear, business-friendly column names (e.g., 'customer_id', 'total_claim_amount', 'hospital_name') with generic, system-oriented names (e.g., 'Claim_patient', 'Claim_total', 'Encounter_serviceProvider'). This makes the data significantly harder to understand and use without referencing the original source.
- **Resolution**: The mapping should be revised to use descriptive aliases or a new silver table should be created that preserves the semantic meaning of the data.

### `A-03` — Identical Row Count Anomaly

- **Location**: `bigquery:anz-cloud-migration.phi_silver_raw_us.both_claims_data_primary_raw_raw`
- **Description**: The source table 'phi_bronze_insurance.claims_data_primary_raw_raw' and the target table 'phi_silver_raw_us.both_claims_data_primary_raw_raw' both have exactly 8000 rows. While possible for a 1:1 transformation, it is suspicious given the drastic change in schema, suggesting no filtering, joining, or aggregation is occurring. This calls into question the value and purpose of the transformation step.
- **Resolution**: Verify that the 1:1 row mapping is the intended behavior. If so, document the rationale for this transformation step which appears to only obfuscate the schema.

## 7. Impact Analysis

### `bigquery:anz-cloud-migration.phi_bronze_insurance.claims_data_primary_raw_raw` — [HIGH] High Criticality

- **Downstream Dependents**: bigquery:anz-cloud-migration.phi_silver_raw_us.both_claims_data_primary_raw_raw
- **Blast Radius**: A failure or data quality issue in this table directly impacts the 'phi_silver_raw_us' layer. As the root of the lineage, its failure halts all downstream processing of primary claims data.
- **Mitigation**: Implement strict data quality checks and validation at the point of ingestion. Ensure robust monitoring and alerting for job failures and data delays. Maintain clear documentation and ownership.

### `bigquery:anz-cloud-migration.phi_silver_raw_us.both_claims_data_primary_raw_raw` — [MEDIUM] Medium Criticality

- **Downstream Dependents**: —
- **Blast Radius**: As a leaf node in this lineage view, it has no direct downstream dependents. However, its poor quality and staleness pose a significant risk to any potential future consumer, who may unknowingly build analytics on this flawed and outdated data.
- **Mitigation**: Do not allow consumption of this table until the schema and data freshness issues are resolved. If it must be used, a data quality warning should be attached to its metadata, and a remediation plan should be in place.

## 8. Recommendations

### [P1] [P1] Remediate Critical Data Staleness

Investigate and fix the failed ETL pipeline that populates the claims data tables. The entire lineage is stale by several days, making the data untrustworthy for any business purpose. Implement freshness monitoring and alerting to prevent future occurrences.

| Effort | Impact | Linked Risks | Linked Opportunities |
|---|---|---|---|
| Medium | High | R-01 | None |

### [P1] [P1] Redesign Silver Layer Schema and Transformation

The current silver table schema is unusable due to obfuscated names and duplicated columns. The transformation logic must be rewritten to produce a clean, understandable, and well-documented table that preserves business context from the bronze layer. This is essential for enabling reliable analytics.

| Effort | Impact | Linked Risks | Linked Opportunities |
|---|---|---|---|
| High | High | R-02 | O-01, O-02 |

### [P2] [P2] Enforce Data Documentation Standards

Mandate and implement a process for documenting all data assets. Populate the table and column descriptions for both the bronze and the (redesigned) silver tables to improve data discoverability and reduce the risk of misinterpretation.

| Effort | Impact | Linked Risks | Linked Opportunities |
|---|---|---|---|
| Medium | Medium | R-03 | None |

---

## Appendix — Raw Lineage Data

```json
{
  "table": "bigquery:anz-cloud-migration.phi_silver_raw_us.both_claims_data_primary_raw_raw",
  "lineage": [
    {
      "source": "bigquery:anz-cloud-migration.phi_bronze_insurance.claims_data_primary_raw_raw",
      "target": "bigquery:anz-cloud-migration.phi_silver_raw_us.both_claims_data_primary_raw_raw"
    }
  ]
}
```

---

_Audit Attestation — Confidential_
