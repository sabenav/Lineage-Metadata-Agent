// src/screens/Settings.jsx

function Settings() {
  const [section, setSection] = React.useState('pipeline');
  return (
    <div data-screen-label="Settings">
      <div className="flex ai-c jc-sb mb-20">
        <div>
          <h1 className="page-title">Configuration</h1>
          <p className="page-sub">Pipeline settings, per-agent config and guardrail management</p>
        </div>
        <div className="flex gap-8">
          <button className="btn btn-ghost btn-sm">Discard changes</button>
          <button className="btn btn-primary btn-sm"><Icon name="check" size={13} /> Save Configuration</button>
        </div>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '220px 1fr', gap: 28 }}>
        {/* Side nav */}
        <nav className="fcol gap-4" style={{ position: 'sticky', top: 80, alignSelf: 'flex-start' }}>
          <SettingsNav id="pipeline" current={section} onClick={setSection} label="Pipeline" />
          <div className="nav-section-label" style={{ padding: '12px 12px 4px' }}>Per-agent</div>
          {AGENTS.map(a => (
            <SettingsNav key={a.id} id={a.id} current={section} onClick={setSection} label={`${a.num}. ${a.short}`} />
          ))}
          <div className="nav-section-label" style={{ padding: '12px 12px 4px' }}>Governance</div>
          <SettingsNav id="guardrails" current={section} onClick={setSection} label="Guardrails" />
          <SettingsNav id="access" current={section} onClick={setSection} label="Access &amp; Audit" />
        </nav>

        <div>
          {section === 'pipeline'   && <PipelineSection />}
          {section === 'ingestion'  && <IngestionSection />}
          {section === 'smsca'      && <SmscaSection />}
          {section === 'dq'         && <DqSection />}
          {section === 'lineage'    && <LineageSection />}
          {section === 'guardrails' && <GuardrailsSection />}
          {section === 'access'     && <AccessSection />}
        </div>
      </div>
    </div>
  );
}

function SettingsNav({ id, current, onClick, label }) {
  return (
    <div className="nav-item" data-active={current === id ? '1' : '0'} onClick={() => onClick(id)}>
      <span style={{ marginLeft: 6 }}>{label}</span>
    </div>
  );
}

function SectionHead({ title, sub }) {
  return (
    <div className="mb-20">
      <h2 style={{ fontSize: 18, fontWeight: 600, margin: 0, letterSpacing: '-0.01em' }}>{title}</h2>
      {sub && <p className="text-2" style={{ fontSize: 13, marginTop: 4 }}>{sub}</p>}
    </div>
  );
}

function Field({ label, help, children }) {
  return (
    <div className="field-row">
      <div className="field-row-label">
        <label className="field-label">{label}</label>
        {help && <div className="field-help">{help}</div>}
      </div>
      <div>{children}</div>
    </div>
  );
}

function PipelineSection() {
  return (
    <div className="card">
      <SectionHead title="Pipeline Settings" sub="GCP project & global execution defaults" />
      <Field label="GCP Project ID" help="Project hosting BigQuery, Dataplex, and Vertex AI.">
        <input className="input mono" defaultValue="anz-cloud-migration" />
      </Field>
      <Field label="GCP Region" help="Region for BigQuery datasets.">
        <select className="select" defaultValue="asia-south1">
          <option>asia-south1 (Mumbai)</option>
          <option>asia-south2 (Delhi)</option>
          <option>us-central1 (Iowa)</option>
          <option>europe-west1 (Belgium)</option>
        </select>
      </Field>
      <Field label="Vertex AI Region" help="Region for Gemini model invocations.">
        <select className="select" defaultValue="asia-south1">
          <option>asia-south1 (Mumbai)</option>
          <option>us-central1</option>
        </select>
      </Field>
      <Field label="Agent Mode" help="Batch processes a partition at a time; streaming follows ingestion in real-time.">
        <SegRadio options={['Batch', 'Streaming']} defaultValue="Batch" />
      </Field>
      <Field label="Default schedule" help="Cron in IST. Leave blank to run only on demand.">
        <input className="input mono" defaultValue="0 3 * * *" />
      </Field>
      <Field label="Retention" help="How long to keep run artifacts in GCS.">
        <select className="select" defaultValue="365">
          <option value="30">30 days</option>
          <option value="90">90 days</option>
          <option value="365">365 days (recommended)</option>
          <option value="-1">Indefinite</option>
        </select>
      </Field>
    </div>
  );
}

function IngestionSection() {
  return (
    <div className="card">
      <SectionHead title="Agent 1 · Ingestion" sub="Raw claim file → Bronze BigQuery" />
      <Field label="Source file path" help="GCS URI or upload. Wildcards allowed.">
        <input className="input mono" defaultValue="gs://phi-uploads/2026-05-20/*.parquet" />
      </Field>
      <Field label="Target BigQuery table">
        <input className="input mono" defaultValue="anz-cloud-migration.phi_raw.claims_bronze" />
      </Field>
      <Field label="File format" help="Auto-detected if 'Auto'.">
        <SegRadio options={['Auto', 'CSV', 'JSON', 'Parquet', 'Excel']} defaultValue="Auto" />
      </Field>
      <Field label="Max file size" help="Files larger than this are streamed in chunks.">
        <div className="flex ai-c gap-8">
          <input className="input mono" defaultValue="500" style={{ width: 100 }} />
          <span className="text-2" style={{ fontSize: 13 }}>MB</span>
        </div>
      </Field>
      <Field label="Skip header validation" help="Useful when ingesting partially-formed files for triage.">
        <Toggle label="" defaultOn={false} />
      </Field>
    </div>
  );
}

function SmscaSection() {
  const [threshold, setThreshold] = React.useState(75);
  return (
    <div className="card">
      <SectionHead title="Agent 2 · Schema Mapping & Standards Conformance" sub="Gemini-powered FHIR R4 + ACORD mapping" />
      <Field label="Schema file upload" help="DDL / SQL / JSON / CSV / Parquet / Excel · max 50MB. Auto-detected from Bronze if omitted.">
        <div style={{
          border: '2px dashed var(--border-1)', borderRadius: 8, padding: '24px 20px',
          textAlign: 'center', background: 'var(--bg-1)',
        }}>
          <Icon name="upload" size={20} style={{ color: 'var(--text-3)' }} />
          <div style={{ fontSize: 13, marginTop: 8 }}>Drop schema file or <a style={{ color: 'var(--accent)', cursor: 'pointer' }}>browse</a></div>
          <div className="text-3" style={{ fontSize: 11.5, marginTop: 4 }}>Currently using auto-detected schema (155 columns)</div>
        </div>
      </Field>
      <Field label="Target standards" help="At least one standard must be enabled.">
        <div className="flex gap-12">
          <CheckChip label="FHIR R4" defaultOn />
          <CheckChip label="ACORD" defaultOn />
          <CheckChip label="HL7 v2" />
          <CheckChip label="OMOP" />
        </div>
      </Field>
      <Field label="Mapping confidence threshold" help={`Fields below this score are flagged for HITL review. Currently: ${threshold}%`}>
        <div className="flex ai-c gap-12">
          <input type="range" min="50" max="99" value={threshold} onChange={e => setThreshold(+e.target.value)}
                 className="input" style={{ padding: 0, accentColor: 'var(--accent)' }} />
          <span className="mono tnum" style={{ width: 50, textAlign: 'right' }}>{threshold}%</span>
        </div>
      </Field>
      <Field label="HITL required" help="When off, mappings auto-approve regardless of confidence.">
        <Toggle label="" defaultOn />
      </Field>
      <Field label="Gemini model · candidate mapping">
        <select className="select" defaultValue="gemini-1.5-pro">
          <option>gemini-1.5-pro</option>
          <option>gemini-1.5-flash</option>
          <option>gemini-2.0-pro</option>
        </select>
      </Field>
    </div>
  );
}

function DqSection() {
  return (
    <div className="card">
      <SectionHead title="Agent 3 · Data Quality" sub="37 IRDAI / HIPAA / GDPR rules with auto-fix" />
      <Field label="BigQuery source table">
        <input className="input mono" defaultValue="anz-cloud-migration.phi_raw.claims_bronze" />
      </Field>
      <Field label="DQ rules file path">
        <input className="input mono" defaultValue="gs://phi-config/dq_rules/v2026.05.yaml" />
      </Field>
      <Field label="Dataplex scan name">
        <input className="input mono" defaultValue="phi-claims-bronze-scan" />
      </Field>
      <Field label="Auto-fix enabled" help="When on, 7 issue classes are corrected without HITL: age, PII flag, claim status, discharge date, currency, country code, gender.">
        <Toggle label="" defaultOn />
      </Field>
      <Field label="Pass-rate threshold override" help="Pipeline blocks if pass rate drops below this. Default 90%.">
        <div className="flex ai-c gap-8">
          <input className="input mono" defaultValue="90" style={{ width: 100 }} />
          <span className="text-2" style={{ fontSize: 13 }}>%</span>
        </div>
      </Field>
      <Field label="PII auto-route to HITL" help="Routes flagged PII rows to HITL Review Center instead of quarantine.">
        <Toggle label="" defaultOn />
      </Field>
    </div>
  );
}

function LineageSection() {
  return (
    <div className="card">
      <SectionHead title="Agent 4 · Lineage & Metadata" sub="GCP Data Lineage + Gemini attestation" />
      <Field label="Target dataset" help="Auto-filled from DQ Agent output.">
        <input className="input mono" defaultValue="phi_data_products" />
      </Field>
      <Field label="Target table">
        <input className="input mono" defaultValue="clean_claims" />
      </Field>
      <Field label="Gemini model · attestation drafting">
        <select className="select" defaultValue="gemini-1.5-pro">
          <option>gemini-1.5-pro</option>
          <option>gemini-2.0-pro</option>
        </select>
      </Field>
      <Field label="HITL checkpoints" help="Pause for human review at two stages: post-ingestion & post-analysis.">
        <Toggle label="" defaultOn />
      </Field>
      <Field label="PDF generation" help="In addition to Markdown, render a polished PDF attestation pack.">
        <Toggle label="" defaultOn />
      </Field>
      <Field label="Include in pack" help="Sections to include in the generated report.">
        <div className="flex gap-8" style={{ flexWrap: 'wrap' }}>
          <CheckChip label="Summary" defaultOn />
          <CheckChip label="Topology" defaultOn />
          <CheckChip label="Risk" defaultOn />
          <CheckChip label="Impact" defaultOn />
          <CheckChip label="Optimization" defaultOn />
          <CheckChip label="Recommendations" defaultOn />
        </div>
      </Field>
    </div>
  );
}

function GuardrailsSection() {
  const [rules, setRules] = React.useState(GUARDRAILS);
  const toggle = (id) => setRules(rules.map(r => r.id === id ? { ...r, enabled: !r.enabled } : r));
  const [adding, setAdding] = React.useState(false);

  return (
    <div className="card" style={{ padding: 0 }}>
      <div style={{ padding: '20px 24px 0' }}>
        <div className="flex ai-c jc-sb">
          <div>
            <h2 style={{ fontSize: 18, fontWeight: 600, margin: 0, letterSpacing: '-0.01em' }}>Guardrails</h2>
            <p className="text-2" style={{ fontSize: 13, marginTop: 4, marginBottom: 0 }}>
              Rules enforced by the DQ Agent at runtime. Each rule maps to an action: WARN, REQUIRE_APPROVAL, or BLOCK.
            </p>
          </div>
          <button className="btn btn-primary btn-sm" onClick={() => setAdding(!adding)}>
            <Icon name="plus" size={13} /> Add Rule
          </button>
        </div>
      </div>

      {adding && (
        <div style={{ margin: '20px 24px 0', padding: 16, background: 'var(--bg-1)', border: '1px solid var(--border-1)', borderRadius: 8 }}>
          <div className="kpi-label" style={{ marginBottom: 12 }}>New guardrail</div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: 12 }}>
            <input className="input" placeholder="Rule name (e.g. PII-IRDAI-099)" />
            <select className="select"><option>HIGH</option><option>MEDIUM</option><option>LOW</option></select>
            <input className="input mono" style={{ gridColumn: '1 / 3' }} placeholder="Condition expression (BigQuery SQL)" />
            <select className="select" style={{ gridColumn: '1 / 3' }}>
              <option>WARN</option><option>REQUIRE_APPROVAL</option><option>BLOCK</option>
            </select>
          </div>
          <div className="flex jc-fe gap-8" style={{ marginTop: 12 }}>
            <button className="btn btn-ghost btn-sm" onClick={() => setAdding(false)}>Cancel</button>
            <button className="btn btn-primary btn-sm" onClick={() => setAdding(false)}>Save rule</button>
          </div>
        </div>
      )}

      <table className="tbl" style={{ marginTop: 16 }}>
        <thead>
          <tr>
            <th>ID</th>
            <th>Name</th>
            <th>Condition</th>
            <th>Severity</th>
            <th>Action</th>
            <th>Enabled</th>
            <th className="col-action"></th>
          </tr>
        </thead>
        <tbody>
          {rules.map(r => (
            <tr key={r.id}>
              <td className="mono" style={{ color: 'var(--text-3)', fontSize: 11.5 }}>{r.id}</td>
              <td><span style={{ fontWeight: 500 }}>{r.name}</span></td>
              <td className="mono" style={{ fontSize: 11.5, color: 'var(--text-2)' }}>{r.cond}</td>
              <td><Chip status={r.severity === 'CRITICAL' || r.severity === 'HIGH' ? 'FAILED' : r.severity === 'MEDIUM' ? 'WARNING' : 'PENDING'}>{r.severity}</Chip></td>
              <td>
                <span className="mono" style={{ fontSize: 11, padding: '2px 8px', borderRadius: 4,
                  background: r.action === 'BLOCK' ? 'var(--st-red-bg)' : r.action === 'REQUIRE_APPROVAL' ? 'var(--st-amber-bg)' : 'var(--st-blue-bg)',
                  color: r.action === 'BLOCK' ? 'var(--st-red-fg)' : r.action === 'REQUIRE_APPROVAL' ? 'var(--st-amber-fg)' : 'var(--st-blue-fg)',
                  border: '1px solid', borderColor: r.action === 'BLOCK' ? 'var(--st-red-bd)' : r.action === 'REQUIRE_APPROVAL' ? 'var(--st-amber-bd)' : 'var(--st-blue-bd)',
                }}>{r.action}</span>
              </td>
              <td>
                <div className="tswitch" data-on={r.enabled ? '1' : '0'} onClick={() => toggle(r.id)} />
              </td>
              <td className="col-action">
                <div className="flex jc-fe gap-6">
                  <button className="btn btn-ghost btn-xs"><Icon name="edit" size={11} /></button>
                  <button className="btn btn-ghost btn-xs"><Icon name="trash" size={11} /></button>
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function AccessSection() {
  return (
    <div className="card">
      <SectionHead title="Access & Audit" sub="IAM roles, audit log retention, encryption" />
      <Field label="Service account" help="Identity that runs all 4 agents on GCP.">
        <input className="input mono" defaultValue="phi-platform-runner@anz-cloud-migration.iam.gserviceaccount.com" />
      </Field>
      <Field label="HITL reviewer group" help="Members of this group can approve/reject items in the HITL Review Center.">
        <input className="input mono" defaultValue="phi-reviewers@anz.com" />
      </Field>
      <Field label="Encryption" help="CMEK encryption is enforced for all PHI datasets.">
        <SegRadio options={['Google-managed', 'CMEK']} defaultValue="CMEK" />
      </Field>
      <Field label="Audit log retention" help="Hot retention in BigQuery; older logs archive to GCS.">
        <select className="select" defaultValue="2y">
          <option value="6m">6 months</option>
          <option value="1y">1 year</option>
          <option value="2y">2 years (recommended)</option>
          <option value="7y">7 years (HIPAA)</option>
        </select>
      </Field>
    </div>
  );
}

function SegRadio({ options, defaultValue }) {
  const [val, setVal] = React.useState(defaultValue);
  return (
    <div style={{
      display: 'inline-flex', padding: 3, background: 'var(--bg-1)',
      border: '1px solid var(--border-0)', borderRadius: 8, gap: 0,
    }}>
      {options.map(o => (
        <button key={o} className="btn btn-ghost btn-sm" onClick={() => setVal(o)}
          style={{
            background: val === o ? 'var(--bg-3)' : 'transparent',
            color: val === o ? 'var(--text-0)' : 'var(--text-2)',
            border: '1px solid ' + (val === o ? 'var(--border-1)' : 'transparent'),
            padding: '5px 12px',
          }}>
          {o}
        </button>
      ))}
    </div>
  );
}

function CheckChip({ label, defaultOn }) {
  const [on, setOn] = React.useState(!!defaultOn);
  return (
    <button className="btn btn-sm" onClick={() => setOn(!on)} style={{
      background: on ? 'var(--accent-bg)' : 'var(--bg-2)',
      borderColor: on ? 'var(--accent)' : 'var(--border-1)',
      color: on ? 'var(--accent-fg)' : 'var(--text-1)',
    }}>
      {on && <Icon name="check" size={12} strokeWidth={2.5} />}
      {label}
    </button>
  );
}

Object.assign(window, { Settings });
