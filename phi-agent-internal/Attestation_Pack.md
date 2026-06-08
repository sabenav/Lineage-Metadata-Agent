# Audit Attestation

> Full evidence-backed attestation pack with lineage, controls, risks, and appendices.

| Field | Value |
|---|---|
| Generated | June 08, 2026 09:46 UTC |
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

- Both tables in the pipeline are critically stale, with the source not updated for over 157 hours.
- The transformation from Bronze to Silver severely obfuscates the data model, replacing clear business terms with generic, repetitive, and undocumented column names.
- The target Silver table contains numerous redundant columns (e.g., Claim_total_1, Claim_total_2), indicating a flawed data modeling or transformation process.
- All tables and columns lack descriptive metadata, hindering data discovery and usability.
- Data integrity is weakened in the Silver layer, as all columns are nullable, whereas the source has many required fields.

## 2. Key Components

### Source Systems

| Name | Type | Description |
|---|---|---|
| `bigquery:anz-cloud-migration.phi_bronze_insurance.claims_data_primary_raw_raw` | raw_ingestion | Raw ingestion of primary insurance claims data, containing 8000 rows. This table captures detailed information about each claim, including identifiers like 'claim_id' and 'policy_id', financial details like 'total_claim_amount', and customer information like 'customer_name' and 'age'. The schema is well-defined with many required fields, suggesting it's a direct capture from a transactional system. |

### Transformation Layers

| Name | Type | Logic Summary |
|---|---|---|
| `bigquery:anz-cloud-migration.phi_silver_raw_us.both_claims_data_primary_raw_raw` | conform | This table is the result of a 1:1 transformation from the source 'bigquery:anz-cloud-migration.phi_bronze_insurance.claims_data_primary_raw_raw'. The logic attempts to conform the source schema to a generic, possibly FHIR-inspired, model. This involves renaming columns (e.g., 'claim_id' to 'Claim_identifier', 'customer_id' to 'Claim_payee_id'). However, the process is flawed, creating multiple redundant columns for single concepts (e.g., 'Claim_total', 'Claim_total_1', 'Claim_total_2') and making all columns nullable, which degrades data integrity. |

### Output / Serving Layers

_None identified._

## 3. Dependency Analysis

### Critical Chains

**CC-01**: `bigquery:anz-cloud-migration.phi_bronze_insurance.claims_data_primary_raw_raw → bigquery:anz-cloud-migration.phi_silver_raw_us.both_claims_data_primary_raw_raw`
> This critical chain represents the primary flow of insurance claims data from raw ingestion in the Bronze layer to a conformed, but problematic, state in the Silver layer. It is the sole data path in this lineage.
- **Business Impact**: This chain is foundational for any analytics or reporting on insurance claims. Its health directly impacts the ability to analyze claim costs, customer behavior, and operational efficiency.
- **Risk if Broken**: If this chain fails, all downstream processes that rely on conformed claims data will halt or use severely outdated information. This could impact financial reporting, fraud detection, and policy analysis.

### Highest Fan-out Nodes

_None._

### Highest Fan-in Nodes

_None._

## 4. Risk Assessment

| ID | Risk Type | Affected Nodes | Severity | Rationale | Mitigation |
|---|---|---|---|---|---|
| `R-01` | Stale Data | bigquery:anz-cloud-migration.phi_bronze_insurance.claims_data_primary_raw_raw, bigquery:anz-cloud-migration.phi_silver_raw_us.both_claims_data_primary_raw_raw | [HIGH] High | Both the source and target tables are severely stale, with the source not being updated for 157.94 hours and the target for 143.13 hours, far exceeding the 48-hour staleness threshold. This indicates a broken or paused ETL process, rendering the data unreliable for any timely analysis. | Immediately investigate the upstream data loading process for the source table. Check ETL logs, job schedulers (e.g., Airflow, Cloud Composer), and source system availability. Establish monitoring and alerting on data freshness for critical path tables. |
| `R-02` | Data Obfuscation / Poor Schema Design | bigquery:anz-cloud-migration.phi_silver_raw_us.both_claims_data_primary_raw_raw | [HIGH] High | The transformation from Bronze to Silver results in a schema that is difficult to understand and use. Clear business columns like 'total_claim_amount' and 'length_of_stay' are mapped to generic and redundant columns like 'Claim_total', 'Claim_total_1', and 'Encounter_length', 'Encounter_length_1'. This obfuscation increases the risk of incorrect analysis and creates a high maintenance burden. | Refactor the transformation logic to produce a clean, well-defined Silver schema. Use clear, non-repetitive column names. Create a data dictionary to map source fields to the new conformed model. |
| `R-03` | Missing Metadata | bigquery:anz-cloud-migration.phi_bronze_insurance.claims_data_primary_raw_raw, bigquery:anz-cloud-migration.phi_silver_raw_us.both_claims_data_primary_raw_raw | [MEDIUM] Medium | Both tables and all 42 columns in the Silver table lack descriptions. This forces users to guess the meaning of fields, increasing the likelihood of misinterpretation and error. For example, the purpose of 'Observation_derivedFrom' or the difference between 'Claim_status' and 'Claim_status_1' is unknown. | Implement a policy requiring metadata enrichment for all new and modified tables. Retroactively document existing critical tables, starting with this pipeline. Use tools to propagate descriptions from source to target where applicable. |
| `R-04` | Data Integrity Degradation | bigquery:anz-cloud-migration.phi_silver_raw_us.both_claims_data_primary_raw_raw | [MEDIUM] Medium | The source table 'claims_data_primary_raw_raw' has numerous 'REQUIRED' fields, enforcing data integrity at the source. The target table 'both_claims_data_primary_raw_raw' has all columns set to 'NULLABLE'. This change removes data integrity constraints and could allow for or hide data quality issues introduced during transformation. | Review the transformation logic to understand why nulls are being introduced or constraints are being dropped. The Silver table schema should enforce non-null constraints on columns that are business-critical and should never be empty, such as 'Claim_identifier'. |

## 5. Optimization Opportunities

### `O-01` — Schema Refactoring

- **Affected Nodes**: bigquery:anz-cloud-migration.phi_silver_raw_us.both_claims_data_primary_raw_raw
- **Issue**: The schema of the Silver table is poorly designed, with redundant columns (e.g., 'Claim_total_1', 'Claim_total_2') and confusing names. This suggests a flawed data modeling approach, possibly an incorrect unnesting or pivoting operation.
- **Action**: Redesign the Silver table to use a proper relational or dimensional model. Instead of creating new columns with suffixes, related data should be stored in separate, normalized tables or as repeated fields within a struct if the data is hierarchical. For example, multiple cost components should be in a 'claim_line_items' table or a repeated struct, not as 'Claim_total_x' columns.
- **Expected Benefit**: Improved data quality, reduced storage costs, simplified queries, and significantly enhanced usability and maintainability for downstream consumers.

### `O-02` — Metadata Management

- **Affected Nodes**: bigquery:anz-cloud-migration.phi_bronze_insurance.claims_data_primary_raw_raw, bigquery:anz-cloud-migration.phi_silver_raw_us.both_claims_data_primary_raw_raw
- **Issue**: The complete absence of table and column descriptions across the pipeline makes the data assets a 'black box', increasing onboarding time for analysts and raising the risk of misuse.
- **Action**: Initiate a metadata enrichment project. Use the well-named columns in the Bronze table to infer and document the business meaning of the obfuscated Silver table columns. Automate the propagation of descriptions where possible.
- **Expected Benefit**: Improved data discovery, trust, and governance. Reduced time-to-insight for analysts and data scientists.

## 6. Anomalies / Issues

### `A-01` — Naming Convention Violation

- **Location**: `bigquery:anz-cloud-migration.phi_silver_raw_us.both_claims_data_primary_raw_raw`
- **Description**: The table is located in a 'phi_silver_raw_us' dataset, but its name includes '_raw_raw', which typically signifies a Bronze or landing zone table. This naming inconsistency is confusing and misrepresents the table's intended stage in the data lifecycle.
- **Resolution**: Rename the table to align with Silver layer conventions, for example, 'claims_conformed' or similar, removing the '_raw_raw' suffix.

### `A-02` — Schema Anomaly

- **Location**: `bigquery:anz-cloud-migration.phi_silver_raw_us.both_claims_data_primary_raw_raw`
- **Description**: The table contains multiple columns that appear to be duplicates or variants of a single concept, such as 'Claim_total', 'Claim_total_1', 'Claim_total_2', 'Claim_total_3' and 'Claim_accident_date', 'Claim_accident_date_1'. This indicates a severe data modeling error in the transformation logic.
- **Resolution**: Investigate the ETL/ELT script that generates this table. The logic likely contains a faulty join or pivot operation that needs to be corrected to produce a single, authoritative column for each attribute.

### `A-03` — Data Stagnation

- **Location**: `bigquery:anz-cloud-migration.phi_bronze_insurance.claims_data_primary_raw_raw`
- **Description**: The source and target tables have an identical row count of 8000 and have not been modified for over 6 days. This suggests that the pipeline is either processing a static historical file or has completely stalled.
- **Resolution**: Verify if the pipeline is intended to be static or if the data loading process has failed. Check source system data volumes and ETL execution logs.

## 7. Impact Analysis

### `bigquery:anz-cloud-migration.phi_bronze_insurance.claims_data_primary_raw_raw` — [HIGH] High Criticality

- **Downstream Dependents**: bigquery:anz-cloud-migration.phi_silver_raw_us.both_claims_data_primary_raw_raw
- **Blast Radius**: A failure or corruption of this table will immediately impact the entire claims data pipeline, causing the downstream 'both_claims_data_primary_raw_raw' table to become stale or incorrect.
- **Mitigation**: Implement robust source data validation, schema drift detection, and freshness monitoring. Ensure backup and recovery procedures are in place.

### `bigquery:anz-cloud-migration.phi_silver_raw_us.both_claims_data_primary_raw_raw` — [MEDIUM] Medium Criticality

- **Downstream Dependents**: —
- **Blast Radius**: This is a leaf node, so a failure here does not impact other data assets directly. However, any business process, report, or user relying on this table for conformed claims data will be impacted. Its current poor quality and staleness already limit its usefulness.
- **Mitigation**: Since this is a leaf node, mitigation focuses on fixing the upstream issues. Once the schema and data are corrected, it should be clearly documented and published for consumption.

## 8. Recommendations

### [P1] [P1] Repair and Monitor the Data Pipeline

The entire pipeline is stale, which is a critical operational failure. Investigate the ingestion process for the Bronze table immediately to restore data flow, and implement freshness alerts for all tables in this critical chain.

| Effort | Impact | Linked Risks | Linked Opportunities |
|---|---|---|---|
| Medium | High | R-01 | None |

### [P1] [P1] Refactor the Bronze-to-Silver Transformation

The current transformation logic is fundamentally flawed, creating an obfuscated and unusable data model in the Silver layer. This logic must be rewritten to produce a clean, documented, and non-redundant schema that is fit for analytical use.

| Effort | Impact | Linked Risks | Linked Opportunities |
|---|---|---|---|
| High | High | R-02, R-04 | O-01 |

### [P2] [P2] Enrich Table and Column Metadata

Populate the 'description' fields for both tables and all their columns. This foundational data governance practice is essential for data discovery, user trust, and preventing misuse of the data.

| Effort | Impact | Linked Risks | Linked Opportunities |
|---|---|---|---|
| Medium | Medium | R-03 | O-02 |

### [P3] [P3] Standardize Naming Conventions

Address the inconsistent naming of the Silver table ('..._raw_raw'). A consistent naming convention across data layers is crucial for maintainability and clarity of the data architecture.

| Effort | Impact | Linked Risks | Linked Opportunities |
|---|---|---|---|
| Low | Low | None | None |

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
