// src/data.jsx — Mock data for PHI Agentic Data Platform

const AGENTS = [
  {
    id: 'ingestion',
    num: 1,
    name: 'Ingestion Agent',
    short: 'Ingestion',
    desc: 'Loads raw claims into Bronze BigQuery (phi_raw.claims_bronze)',
    long: 'Reads raw insurance claim files (CSV / Excel / JSON / Parquet) from GCS or uploads, stages them in BigQuery as the Bronze layer with full provenance metadata.',
    icon: 'upload',
    hitl: false,
  },
  {
    id: 'smsca',
    num: 2,
    name: 'Schema Mapping & Standards Conformance',
    short: 'SMSCA',
    desc: 'Maps Bronze schema → FHIR R4 + ACORD with confidence scoring',
    long: '9-step Gemini Pro + Flash pipeline producing field-level source-to-target mappings, FHIR/ACORD conformance score, visual diff, and production BigQuery transform SQL. HITL approval gate with 48h SLA.',
    icon: 'shuffle',
    hitl: true,
  },
  {
    id: 'dq',
    num: 3,
    name: 'Data Quality Agent',
    short: 'Data Quality',
    desc: '37 IRDAI / HIPAA / GDPR rules with auto-fix + PII triage',
    long: 'Dataplex + Vertex AI Gemini evaluates 37 regulatory data-quality rules, auto-corrects 7 issue classes, quarantines failed records, and routes PII-flagged rows to human reviewers.',
    icon: 'shield',
    hitl: true,
  },
  {
    id: 'lineage',
    num: 4,
    name: 'Lineage & Metadata Agent',
    short: 'Lineage',
    desc: 'GCP lineage + Gemini-authored Attestation Pack (MD + PDF)',
    long: 'Walks the GCP Data Lineage graph for the Silver table, enriches it with BigQuery metadata and DQ context, then generates a P1/P2/P3 Attestation Pack covering topology, risk, blast radius, and remediation.',
    icon: 'graph',
    hitl: true,
  },
];

const AGENT_BY_ID = Object.fromEntries(AGENTS.map(a => [a.id, a]));

// Current agent statuses
const AGENT_STATE = {
  ingestion:  { status: 'COMPLETED',       lastRun: '2026-05-20T08:14:22Z', duration: '1m 12s', runId: '7a8f3c92-de14-4f0a-b88e-0431f5b22a1c' },
  smsca:      { status: 'COMPLETED',       lastRun: '2026-05-20T08:18:09Z', duration: '4m 47s', runId: '5d9e2b1f-cc04-4e21-9f0d-a832b71e2c8a' },
  dq:         { status: 'AWAITING_REVIEW', lastRun: '2026-05-20T08:29:31Z', duration: '8m 22s', runId: '3f1a8b27-3e98-4f50-8c1d-bf94e8d23a4c' },
  lineage:    { status: 'IDLE',            lastRun: '2026-05-19T22:11:55Z', duration: '6m 03s', runId: '92c1ef4a-77f2-4ad8-a3b5-1e9d6cb7f0d2' },
};

// Recent runs (dashboard table)
const RECENT_RUNS = [
  { runId: '7a8f3c92-de14-4f0a-b88e-0431f5b22a1c', startedAt: '2026-05-20T08:14:22Z', status: 'AWAITING_REVIEW', duration: '14m 21s', steps: '3/4', user: 'priya.rao' },
  { runId: 'a1b9d4c0-ee18-49f2-9c8b-1f7203c0e8b6', startedAt: '2026-05-20T03:00:00Z', status: 'COMPLETED',       duration: '19m 04s', steps: '4/4', user: 'scheduled' },
  { runId: 'fe21b80d-09c4-4b7e-9a32-7c5e3a1d4f9b', startedAt: '2026-05-19T15:42:11Z', status: 'COMPLETED',       duration: '17m 51s', steps: '4/4', user: 'priya.rao' },
  { runId: '4b73c218-aa2e-43d1-9b1c-0e8a47df6921', startedAt: '2026-05-19T11:08:33Z', status: 'FAILED',          duration: '6m 09s',  steps: '2/4', user: 'arjun.s' },
  { runId: '88f1e02d-3b87-4cd2-bb98-2a90e34b7c08', startedAt: '2026-05-19T03:00:00Z', status: 'COMPLETED',       duration: '18m 33s', steps: '4/4', user: 'scheduled' },
  { runId: '1e7c4f8b-d602-47e5-9128-3b5c8a01e4d7', startedAt: '2026-05-18T16:51:09Z', status: 'COMPLETED',       duration: '20m 18s', steps: '4/4', user: 'priya.rao' },
  { runId: '6d2a93f0-7e15-4a8b-bc40-09e1d27c3f5a', startedAt: '2026-05-18T09:22:44Z', status: 'COMPLETED',       duration: '17m 02s', steps: '4/4', user: 'arjun.s' },
];

// SMSCA-specific metrics & artifacts
const SMSCA_METRICS = {
  conformance_score: 0.94,
  fields_mapped: 142,
  fields_unmapped: 9,
  fields_new: 4,
  confidence: { HIGH: 117, MEDIUM: 25, LOW: 9 },
  hitl_status: 'APPROVED',
  target_standards: ['FHIR R4', 'ACORD'],
  ai_models: 'Gemini 1.5 Pro + Flash',
};

const DQ_METRICS = {
  dataplex_score: 96.4,
  pass_rate: 94.2,
  total_input: 18_492,
  clean_count: 17_417,
  failed_count: 1_075,
  overall_health: 'HEALTHY',
  compliance_status: 'PASS',
  gate_status: 'AWAITING_REVIEW',
  corrections_made: 312,
  new_rules_generated: 2,
  hitl_records_pending: 14,
};

const INGEST_METRICS = {
  rows_loaded: 18_492,
  source_file: 'gs://phi-uploads/2026-05-20/claims_batch_05.parquet',
  source_size: '142.8 MB',
  ingest_ts: '2026-05-20T08:14:22Z',
  target_table: 'phi_raw.claims_bronze',
  schema_version: 'v2026.05.1',
};

const LINEAGE_METRICS = {
  node_count: 24,
  risk_count_p1: 1,
  risk_count_p2: 3,
  risk_count_p3: 7,
  run_state: 'IDLE',
  warnings: 2,
  upstream_tables: 6,
  downstream_consumers: 11,
};

// HITL Items
const HITL_ITEMS = {
  smsca: [
    {
      id: 'hit-7c2a',
      runId: '5d9e2b1f',
      agent: 'smsca',
      checkpoint: 'Post-mapping review',
      createdAt: '2026-05-20T08:18:09Z',
      slaDeadline: '2026-05-22T08:18:09Z',
      summary: '9 unmapped fields, 4 new fields detected',
      severity: 'MEDIUM',
      details: {
        unmapped: [
          { src: 'claim_subtype_code', confidence: 0.42, suggestion: 'Coverage.type.coding[0].code (FHIR)' },
          { src: 'provider_npi_check', confidence: 0.38, suggestion: 'Practitioner.identifier (FHIR)' },
        ],
        new: [
          { src: 'wellness_program_id', note: 'No FHIR/ACORD analog — propose extension' },
          { src: 'aadhaar_masked', note: 'India-specific PII identifier — needs guardrail' },
        ],
      },
    },
  ],
  dq: [
    {
      id: 'hit-4a18',
      runId: '3f1a8b27',
      agent: 'dq',
      checkpoint: 'PII review — Aadhaar exposure',
      createdAt: '2026-05-20T08:29:31Z',
      slaDeadline: '2026-05-22T08:29:31Z',
      summary: '14 records flagged: unmasked Aadhaar in claimant_notes',
      severity: 'HIGH',
      details: {
        rule: 'PII-IRDAI-022',
        sample: [
          { claim_id: 'CL-2026-A4-2811', issue: 'Aadhaar pattern detected in free-text', auto_fix: 'mask_aadhaar()' },
          { claim_id: 'CL-2026-A4-2814', issue: 'Aadhaar pattern detected in free-text', auto_fix: 'mask_aadhaar()' },
          { claim_id: 'CL-2026-A4-2832', issue: 'Aadhaar pattern detected in free-text', auto_fix: 'mask_aadhaar()' },
        ],
      },
    },
    {
      id: 'hit-5b22',
      runId: '3f1a8b27',
      agent: 'dq',
      checkpoint: 'Outlier — claim amount',
      createdAt: '2026-05-20T08:30:01Z',
      slaDeadline: '2026-05-22T08:30:01Z',
      summary: '3 records: claim_amount > ₹50L (3.4σ from mean)',
      severity: 'MEDIUM',
      details: {
        rule: 'OUTLIER-DQ-031',
        sample: [
          { claim_id: 'CL-2026-A4-1003', amount: '₹78,40,000', median: '₹1,24,500' },
          { claim_id: 'CL-2026-A4-2419', amount: '₹62,10,000', median: '₹1,24,500' },
          { claim_id: 'CL-2026-A4-3072', amount: '₹55,00,000', median: '₹1,24,500' },
        ],
      },
    },
  ],
  lineage: [],
};

// Pipeline run timeline (steps for each agent)
const AGENT_STEPS = {
  ingestion: [
    { name: 'Validate source manifest',   status: 'passed', dur: '0.4s' },
    { name: 'Sniff schema + format',      status: 'passed', dur: '2.1s' },
    { name: 'Stream into Bronze',         status: 'passed', dur: '58s' },
    { name: 'Write provenance metadata',  status: 'passed', dur: '1.2s' },
    { name: 'Emit ingest event',          status: 'passed', dur: '0.3s' },
  ],
  smsca: [
    { name: 'Load Bronze schema',                status: 'passed', dur: '0.8s' },
    { name: 'Tokenize field semantics (Flash)',  status: 'passed', dur: '12s' },
    { name: 'Candidate mapping (Pro)',           status: 'passed', dur: '54s' },
    { name: 'Confidence scoring',                status: 'passed', dur: '18s' },
    { name: 'FHIR R4 conformance check',         status: 'passed', dur: '22s' },
    { name: 'ACORD conformance check',           status: 'passed', dur: '19s' },
    { name: 'Visual diff generation',            status: 'passed', dur: '8s' },
    { name: 'Generate BigQuery transform SQL',   status: 'passed', dur: '14s' },
    { name: 'HITL gate',                         status: 'passed', dur: '47m 12s' },
  ],
  dq: [
    { name: 'Snapshot Bronze partition',          status: 'passed',  dur: '3s' },
    { name: 'Run 37 Dataplex rules',              status: 'passed',  dur: '2m 41s' },
    { name: 'Gemini rule triage',                 status: 'passed',  dur: '54s' },
    { name: 'Auto-fix engine (7 fixers)',         status: 'passed',  dur: '1m 12s' },
    { name: 'PII detection sweep',                status: 'passed',  dur: '38s' },
    { name: 'Quarantine failed records',          status: 'passed',  dur: '22s' },
    { name: 'Materialize Silver layer',           status: 'passed',  dur: '1m 51s' },
    { name: 'Write health scorecard',             status: 'passed',  dur: '11s' },
    { name: 'HITL gate',                          status: 'running', dur: '4m 02s' },
  ],
  lineage: [
    { name: 'Pull GCP Data Lineage graph', status: 'pending', dur: '—' },
    { name: 'Enrich with BQ INFORMATION_SCHEMA', status: 'pending', dur: '—' },
    { name: 'Fan-in / fan-out analysis',   status: 'pending', dur: '—' },
    { name: 'Risk + blast-radius scoring', status: 'pending', dur: '—' },
    { name: 'HITL checkpoint A',           status: 'pending', dur: '—' },
    { name: 'Gemini attestation drafting', status: 'pending', dur: '—' },
    { name: 'HITL checkpoint B',           status: 'pending', dur: '—' },
    { name: 'Render Markdown + PDF',       status: 'pending', dur: '—' },
  ],
};

const AGENT_LOGS = {
  ingestion: [
    { t: '08:14:22.014', l: 'info', m: 'Starting ingestion run 7a8f3c92…' },
    { t: '08:14:22.221', l: 'info', m: 'Source manifest validated: 1 file, 18,492 rows expected' },
    { t: '08:14:24.402', l: 'info', m: 'Detected format=parquet, schema_version=v2026.05.1' },
    { t: '08:14:24.998', l: 'info', m: 'Streaming → bigquery.phi_raw.claims_bronze@2026-05-20' },
    { t: '08:15:23.116', l: 'ok',   m: '18,492 rows loaded (142.8 MB) in 58.1s — 318 rows/sec' },
    { t: '08:15:24.331', l: 'info', m: 'Provenance metadata written to lineage edge' },
    { t: '08:15:24.640', l: 'ok',   m: 'Run COMPLETED in 1m 12s' },
  ],
  smsca: [
    { t: '08:15:25.002', l: 'info', m: 'SMSCA run 5d9e2b1f starting — target=FHIR R4 + ACORD' },
    { t: '08:15:25.812', l: 'info', m: 'Loaded 155-column Bronze schema' },
    { t: '08:15:37.221', l: 'info', m: 'Gemini Flash: 155 fields tokenized (avg 0.082s/field)' },
    { t: '08:16:31.118', l: 'info', m: 'Gemini Pro: candidate mapping pass complete' },
    { t: '08:17:23.991', l: 'ok',   m: 'Mapped 142 fields · Unmapped 9 · New 4' },
    { t: '08:17:48.103', l: 'ok',   m: 'FHIR R4 conformance = 0.94' },
    { t: '08:18:09.218', l: 'warn', m: 'HITL gate opened — 9 unmapped + 4 new fields' },
    { t: '08:18:09.882', l: 'info', m: 'Awaiting reviewer @priya.rao (SLA 48h)' },
    { t: '09:05:21.554', l: 'ok',   m: 'Review APPROVED by @priya.rao — gate released' },
  ],
  dq: [
    { t: '08:20:33.014', l: 'info', m: 'DQ run 3f1a8b27 starting — table=phi_raw.claims_bronze' },
    { t: '08:20:36.221', l: 'info', m: 'Snapshot created — partition 2026-05-20' },
    { t: '08:23:17.402', l: 'info', m: '37/37 Dataplex rules executed' },
    { t: '08:24:11.998', l: 'info', m: 'Gemini triage: 1,075 failed, 312 auto-fixable' },
    { t: '08:25:23.116', l: 'ok',   m: 'Auto-fixer corrected 312 records (age:184, pii_flag:88, claim_status:40)' },
    { t: '08:26:01.331', l: 'warn', m: 'PII sweep: 14 records flagged — Aadhaar pattern in claimant_notes' },
    { t: '08:27:53.640', l: 'ok',   m: 'Silver materialized → phi_data_products.clean_claims (17,417 rows)' },
    { t: '08:28:04.012', l: 'info', m: 'Scorecard written → phi_raw.source_health_scorecard' },
    { t: '08:28:15.554', l: 'warn', m: 'HITL gate — 14 PII records + 3 outliers pending review' },
  ],
  lineage: [
    { t: '—', l: 'info', m: 'Agent idle. Will activate on DQ completion.' },
  ],
};

// Mapping doc preview (SMSCA preview)
const MAPPING_PREVIEW = [
  { src: 'claim_id',               tgt: 'Claim.identifier[0].value',        std: 'FHIR R4', conf: 0.99, tx: 'direct' },
  { src: 'policy_no',              tgt: 'Coverage.identifier[0].value',     std: 'FHIR R4', conf: 0.98, tx: 'direct' },
  { src: 'claim_amount_inr',       tgt: 'Claim.total.value',                std: 'FHIR R4', conf: 0.95, tx: 'cast → decimal' },
  { src: 'patient_dob',            tgt: 'Patient.birthDate',                std: 'FHIR R4', conf: 0.97, tx: 'iso_date()' },
  { src: 'diagnosis_icd10',        tgt: 'Claim.diagnosis.diagnosisCodeableConcept', std: 'FHIR R4', conf: 0.94, tx: 'icd10_normalize()' },
  { src: 'admission_dt',           tgt: 'Claim.billablePeriod.start',       std: 'FHIR R4', conf: 0.91, tx: 'iso_datetime()' },
  { src: 'discharge_dt',           tgt: 'Claim.billablePeriod.end',         std: 'FHIR R4', conf: 0.91, tx: 'iso_datetime()' },
  { src: 'tpa_code',               tgt: 'Producer.code',                    std: 'ACORD',   conf: 0.83, tx: 'lookup_tpa()' },
  { src: 'sum_insured',            tgt: 'Coverage.limit.value',             std: 'FHIR R4', conf: 0.89, tx: 'cast → decimal' },
  { src: 'claim_subtype_code',     tgt: '— unmapped —',                     std: '—',       conf: 0.42, tx: '— review' },
  { src: 'provider_npi_check',     tgt: '— unmapped —',                     std: '—',       conf: 0.38, tx: '— review' },
  { src: 'wellness_program_id',    tgt: '— new field —',                    std: '—',       conf: null, tx: '— new' },
];

// Reports / artifacts
const ARTIFACTS = [
  { id: 'art-001', agent: 'lineage', type: 'Attestation Pack', name: 'attestation_2026-05-19.md',  runId: '92c1ef4a', generatedAt: '2026-05-19T22:11:55Z', size: '24.1 KB', fmt: 'md' },
  { id: 'art-002', agent: 'lineage', type: 'Attestation Pack', name: 'attestation_2026-05-19.pdf', runId: '92c1ef4a', generatedAt: '2026-05-19T22:11:58Z', size: '380.4 KB', fmt: 'pdf' },
  { id: 'art-003', agent: 'dq',      type: 'Scorecard',        name: 'source_health_scorecard_2026-05-20.json', runId: '3f1a8b27', generatedAt: '2026-05-20T08:28:04Z', size: '12.7 KB', fmt: 'scorecard' },
  { id: 'art-004', agent: 'smsca',   type: 'Mapping Doc',      name: 'mapping_doc_2026-05-20.json', runId: '5d9e2b1f', generatedAt: '2026-05-20T08:17:48Z', size: '88.2 KB', fmt: 'mapping' },
  { id: 'art-005', agent: 'smsca',   type: 'Confidence Doc',   name: 'confidence_doc_2026-05-20.json', runId: '5d9e2b1f', generatedAt: '2026-05-20T08:17:48Z', size: '6.4 KB', fmt: 'mapping' },
  { id: 'art-006', agent: 'smsca',   type: 'BigQuery SQL',     name: 'bronze_to_silver_transform.sql', runId: '5d9e2b1f', generatedAt: '2026-05-20T08:17:50Z', size: '4.1 KB', fmt: 'sql' },
  { id: 'art-007', agent: 'smsca',   type: 'Visual Diff',      name: 'visual_diff_2026-05-20.json', runId: '5d9e2b1f', generatedAt: '2026-05-20T08:17:48Z', size: '18.9 KB', fmt: 'mapping' },
  { id: 'art-008', agent: 'smsca',   type: 'Conformance Doc',  name: 'conformance_doc_2026-05-20.json', runId: '5d9e2b1f', generatedAt: '2026-05-20T08:17:50Z', size: '3.2 KB', fmt: 'mapping' },
  { id: 'art-009', agent: 'lineage', type: 'Attestation Pack', name: 'attestation_2026-05-18.md',  runId: '6d2a93f0', generatedAt: '2026-05-18T09:23:11Z', size: '23.8 KB', fmt: 'md' },
  { id: 'art-010', agent: 'dq',      type: 'Scorecard',        name: 'source_health_scorecard_2026-05-19.json', runId: 'fe21b80d', generatedAt: '2026-05-19T15:59:33Z', size: '12.4 KB', fmt: 'scorecard' },
  { id: 'art-011', agent: 'lineage', type: 'Attestation Pack', name: 'attestation_2026-05-17.pdf', runId: 'aa1b9d4c', generatedAt: '2026-05-17T18:02:12Z', size: '362.1 KB', fmt: 'pdf' },
];

const ATTESTATION_MD = `# Attestation Pack — Silver Layer
**Run** \`92c1ef4a-77f2-4ad8-a3b5-1e9d6cb7f0d2\` · **Generated** 2026-05-19 22:11 IST
**Target** \`anz-cloud-migration.phi_data_products.clean_claims\`

## Summary
The Silver layer for *claims_2026-05-19* is **HEALTHY**. 17,417 / 18,492 input rows passed all 37 regulatory checks (pass rate **94.2%**), with 312 records auto-corrected and 1,075 quarantined.

> All HIPAA, IRDAI, and GDPR gates **PASSED**. One P1 finding requires attention before next ingestion cycle.

## Pipeline Topology
- **Upstream:** 6 tables (3 GCS, 1 Cloud SQL, 2 BigQuery external)
- **Bronze → Silver transform:** \`bronze_to_silver_transform.sql\` (4.1 KB)
- **Downstream consumers:** 11 (Looker × 4, Vertex AI features × 5, ad-hoc × 2)

## Risk Assessment

### P1 — Critical (1)
- **fan-in.aadhaar_join** — \`claimant_notes\` free-text join introduces unmasked Aadhaar in 0.08% of records. Mitigation: enforce \`mask_aadhaar()\` guardrail in DQ layer.

### P2 — High (3)
- TPA code dictionary drift detected (2 new codes since v2026.04.2)
- Outlier claim amounts > ₹50L in 3 records (3.4σ)
- Discharge-before-admission for 11 records (auto-corrected, monitor)

### P3 — Advisory (7)
See attached \`risk_doc.json\` for full list.

## Impact Analysis
Blast radius for the Silver table is **HIGH** — 11 downstream consumers including the underwriting feature store. Any schema-breaking change requires 48h advance notice per platform policy.

## Optimization Opportunities
- Partition pruning saves ~38% scan cost vs. unpartitioned reads
- Materialize \`claim_diagnosis_norm\` as a clustered view to remove repeated \`icd10_normalize()\` work

## Prioritized Recommendations
1. **Approve & deploy guardrail** \`PII-IRDAI-022\` to block unmasked Aadhaar at ingest
2. Refresh TPA code dictionary; schedule monthly sync
3. Add an outlier-detection alert to the DQ scorecard with a ₹50L threshold
4. Schedule attestation regeneration weekly (currently on-demand)
`;

const SQL_PREVIEW = `-- Generated by SMSCA v2026.05.1 · run 5d9e2b1f
-- Transforms phi_raw.claims_bronze → phi_data_products.clean_claims
-- Target standards: FHIR R4 · ACORD · IRDAI

CREATE OR REPLACE TABLE \`anz-cloud-migration.phi_data_products.clean_claims\`
PARTITION BY DATE(_PARTITIONTIME)
CLUSTER BY policy_no, claim_id AS

SELECT
  claim_id                                              AS claim_identifier,
  policy_no                                             AS coverage_identifier,
  CAST(claim_amount_inr AS NUMERIC)                     AS claim_total_value,
  DATE(patient_dob)                                     AS patient_birth_date,
  icd10_normalize(diagnosis_icd10)                      AS diagnosis_code,
  DATETIME(admission_dt)                                AS billable_period_start,
  DATETIME(discharge_dt)                                AS billable_period_end,
  lookup_tpa(tpa_code)                                  AS producer_code,
  CAST(sum_insured AS NUMERIC)                          AS coverage_limit_value,
  mask_aadhaar(claimant_notes)                          AS claimant_notes_safe,
  -- guardrail: only emit rows passing all 37 DQ checks
  CURRENT_TIMESTAMP()                                   AS _silver_ts
FROM \`anz-cloud-migration.phi_raw.claims_bronze\`
WHERE _PARTITIONTIME = TIMESTAMP("2026-05-20")
  AND dq_pass = TRUE;`;

const GUARDRAILS = [
  { id: 'GR-001', name: 'PII-IRDAI-022', cond: 'regex_aadhaar(claimant_notes) IS NOT NULL', action: 'REQUIRE_APPROVAL', severity: 'HIGH', enabled: true },
  { id: 'GR-002', name: 'OUTLIER-DQ-031', cond: 'claim_amount_inr > 5000000', action: 'WARN', severity: 'MEDIUM', enabled: true },
  { id: 'GR-003', name: 'DOB-FUTURE-002', cond: 'patient_dob > CURRENT_DATE()', action: 'BLOCK', severity: 'CRITICAL', enabled: true },
  { id: 'GR-004', name: 'TPA-UNKNOWN-018', cond: 'lookup_tpa(tpa_code) IS NULL', action: 'WARN', severity: 'LOW', enabled: true },
  { id: 'GR-005', name: 'AGE-NEGATIVE-009', cond: 'DATE_DIFF(CURRENT_DATE(), patient_dob, YEAR) < 0', action: 'BLOCK', severity: 'CRITICAL', enabled: true },
  { id: 'GR-006', name: 'DISCHARGE-BEFORE-ADMISSION', cond: 'discharge_dt < admission_dt', action: 'WARN', severity: 'MEDIUM', enabled: false },
];

// Make everything globally available
Object.assign(window, {
  AGENTS, AGENT_BY_ID, AGENT_STATE, RECENT_RUNS,
  SMSCA_METRICS, DQ_METRICS, INGEST_METRICS, LINEAGE_METRICS,
  HITL_ITEMS, AGENT_STEPS, AGENT_LOGS,
  MAPPING_PREVIEW, ARTIFACTS, ATTESTATION_MD, SQL_PREVIEW,
  GUARDRAILS,
});
