// src/screens/AgentDetail.jsx

function AgentDetail({ agentId, statuses, onNavHITL, hitlItems, onNavBack }) {
  const agent = AGENT_BY_ID[agentId];
  const status = statuses[agentId];
  const state = AGENT_STATE[agentId];
  const steps = AGENT_STEPS[agentId];
  const logs = AGENT_LOGS[agentId];
  const [logOpen, setLogOpen] = React.useState(true);

  if (!agent) return <div className="empty">Agent not found</div>;

  return (
    <div data-screen-label={`Agent ${agent.num} ${agent.short}`}>
      <div className="flex ai-c gap-8 mb-12" style={{ fontSize: 12.5, color: 'var(--text-2)' }}>
        <span style={{ cursor: 'pointer' }} onClick={onNavBack}>← Back to Agents</span>
      </div>

      <div className="flex ai-c jc-sb mb-24" style={{ gap: 20 }}>
        <div className="flex ai-c gap-16" style={{ minWidth: 0 }}>
          <div style={{
            width: 56, height: 56, borderRadius: 12,
            background: 'var(--accent-bg)', color: 'var(--accent-fg)',
            display: 'grid', placeItems: 'center', flexShrink: 0,
          }}>
            <Icon name={agent.icon} size={26} strokeWidth={1.5} />
          </div>
          <div className="fcol gap-4" style={{ minWidth: 0 }}>
            <div className="flex ai-c gap-12">
              <span className="mono text-3" style={{ fontSize: 11, fontWeight: 600, letterSpacing: 0.1 }}>
                AGENT {String(agent.num).padStart(2, '0')}
              </span>
              <Chip status={status} />
            </div>
            <h1 className="page-title" style={{ margin: 0 }}>{agent.name}</h1>
            <div className="text-2" style={{ fontSize: 12.5 }}>
              {agent.long}
            </div>
          </div>
        </div>
        <div className="flex ai-c gap-8" style={{ flexShrink: 0 }}>
          <button className="btn btn-ghost btn-sm"><Icon name="more" size={14} /></button>
          <button className="btn btn-sm"><Icon name="external" size={14} /> Logs</button>
          {status === 'FAILED'
            ? <button className="btn btn-danger"><Icon name="refresh" size={14} /> Retry From This Step</button>
            : <button className="btn btn-primary"><Icon name="play" size={14} /> Run This Agent</button>}
        </div>
      </div>

      {/* Run header strip */}
      <div className="card mb-20" style={{ display: 'grid', gridTemplateColumns: 'repeat(5, 1fr)', gap: 0, padding: 0 }}>
        <RunStat label="Latest Run ID" value={<CopyId id={state.runId} />} />
        <RunStat label="Started" value={<RelTime iso={state.lastRun} />} />
        <RunStat label="Duration" value={<span className="mono tnum">{state.duration}</span>} />
        <RunStat label="Steps" value={<span className="mono tnum">{stepsSummary(steps)}</span>} />
        <RunStat label="Triggered by" value={<span className="flex ai-c gap-6"><Icon name="user" size={13} /> @priya.rao</span>} last />
      </div>

      {/* HITL inline */}
      {agent.hitl && hitlItems[agentId]?.length > 0 && (
        <HitlInline items={hitlItems[agentId]} onReview={onNavHITL} />
      )}

      {/* Two-column */}
      <div className="agent-detail-grid">
        {/* LEFT: progress + logs */}
        <div className="fcol gap-20">
          <div className="card">
            <div className="card-head">
              <h3>Pipeline Steps</h3>
              <span className="head-meta">{stepsSummary(steps)} · {totalDuration(steps)}</span>
            </div>
            <ol className="steps">
              {steps.map((s, i) => (
                <li key={i} className="step" data-status={s.status}>
                  <div className="step-icon">
                    {s.status === 'passed' ? <Icon name="check" size={11} strokeWidth={2.5} /> :
                     s.status === 'failed' ? <Icon name="x" size={11} strokeWidth={2.5} /> :
                     s.status === 'running' ? <span style={{ animation: 'pulse-dot 1.2s ease-in-out infinite' }}>●</span> :
                     i + 1}
                  </div>
                  <div className="fcol gap-4">
                    <span className="step-name">{s.name}</span>
                    {s.status === 'running' && <span className="step-sub">in progress…</span>}
                    {s.status === 'failed' && <span className="step-sub" style={{ color: 'var(--st-red-fg)' }}>Failed: schema mismatch</span>}
                  </div>
                  <span className="step-dur">{s.dur}</span>
                </li>
              ))}
            </ol>
          </div>

          <div className="card">
            <div className="card-head">
              <h3 className="flex ai-c gap-8">
                <span>Live Log Stream</span>
                <Chip status={status === 'AWAITING_REVIEW' ? 'AWAITING_REVIEW' : status === 'RUNNING' ? 'RUNNING' : 'IDLE'} />
              </h3>
              <div className="flex ai-c gap-8">
                <button className="btn btn-ghost btn-xs" onClick={() => setLogOpen(!logOpen)}>
                  <Icon name={logOpen ? 'chevU' : 'chevD'} size={11} /> {logOpen ? 'Collapse' : 'Expand'}
                </button>
                <button className="btn btn-ghost btn-xs"><Icon name="download" size={11} /> Export</button>
              </div>
            </div>
            {logOpen && (
              <div className="log-stream">
                {logs.map((l, i) => (
                  <div key={i} className="log-line">
                    <span className="log-time">[{l.t}]</span>
                    <span className={'log-' + l.l}>{l.l.toUpperCase().padEnd(4)}</span>
                    {' '}{l.m}
                  </div>
                ))}
                {status === 'RUNNING' && (
                  <div className="log-line" style={{ opacity: 0.7 }}>
                    <span className="log-time">[…]</span>
                    <span className="log-info">INFO</span> <span style={{ animation: 'pulse-dot 1s ease-in-out infinite' }}>▌</span>
                  </div>
                )}
              </div>
            )}
          </div>

          <div className="card">
            <div className="card-head">
              <h3>Run History</h3>
              <span className="head-meta">Last 10 runs</span>
            </div>
            <table className="tbl" style={{ marginLeft: -20, marginRight: -20, width: 'calc(100% + 40px)' }}>
              <thead>
                <tr>
                  <th>Run</th>
                  <th>Started</th>
                  <th>Status</th>
                  <th>Duration</th>
                </tr>
              </thead>
              <tbody>
                {RECENT_RUNS.slice(0, 6).map(r => (
                  <tr key={r.runId}>
                    <td><CopyId id={r.runId} /></td>
                    <td><RelTime iso={r.startedAt} /></td>
                    <td><Chip status={r.status === 'AWAITING_REVIEW' ? 'COMPLETED' : r.status} /></td>
                    <td className="mono tnum">{r.duration}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* RIGHT: metrics + artifacts */}
        <div className="fcol gap-20">
          {agent.id === 'ingestion' && <IngestionPanel />}
          {agent.id === 'smsca' && <SmscaPanel />}
          {agent.id === 'dq' && <DqPanel />}
          {agent.id === 'lineage' && <LineagePanel />}
        </div>
      </div>
    </div>
  );
}

function RunStat({ label, value, last }) {
  return (
    <div style={{
      padding: '14px 18px',
      borderRight: last ? 'none' : '1px solid var(--border-0)',
    }}>
      <div className="kpi-label" style={{ marginBottom: 6 }}>{label}</div>
      <div style={{ fontSize: 14, color: 'var(--text-0)', fontWeight: 500 }}>{value}</div>
    </div>
  );
}

function HitlInline({ items, onReview }) {
  return (
    <div className="hitl-card mb-20">
      <div className="hitl-card-head">
        <div style={{
          width: 32, height: 32, borderRadius: 8,
          background: 'var(--st-amber-bd)', color: 'var(--bg-0)',
          display: 'grid', placeItems: 'center', flexShrink: 0,
        }}>
          <Icon name="alert" size={16} strokeWidth={2} />
        </div>
        <div className="fcol" style={{ flex: 1 }}>
          <h4>Pending Human Review · {items.length} item{items.length !== 1 ? 's' : ''}</h4>
          <span style={{ fontSize: 12, color: 'var(--st-amber-fg)', opacity: 0.85 }}>
            Pipeline cannot proceed until each item is APPROVED, REJECTED or ESCALATED.
          </span>
        </div>
        <button className="btn btn-warn btn-sm" onClick={onReview}>Open Review Center →</button>
      </div>
      <div className="fcol gap-8">
        {items.map(it => (
          <div key={it.id} style={{
            background: 'var(--bg-1)', border: '1px solid var(--border-0)',
            borderRadius: 8, padding: '12px 14px',
            display: 'grid', gridTemplateColumns: '1fr auto', gap: 16, alignItems: 'center',
          }}>
            <div className="fcol gap-4">
              <div className="flex ai-c gap-8">
                <span style={{ fontSize: 13, fontWeight: 600, color: 'var(--text-0)' }}>{it.checkpoint}</span>
                <Chip status={it.severity === 'HIGH' ? 'FAILED' : it.severity === 'MEDIUM' ? 'WARNING' : 'PENDING'}>
                  {it.severity}
                </Chip>
              </div>
              <span style={{ fontSize: 12, color: 'var(--text-2)' }}>{it.summary}</span>
              <span className="mono" style={{ fontSize: 11, color: 'var(--text-3)' }}>
                Created <RelTime iso={it.createdAt} /> · SLA expires <RelTime iso={it.slaDeadline} />
              </span>
            </div>
            <div className="flex gap-6">
              <button className="btn btn-success btn-sm"><Icon name="check" size={13} /> Approve</button>
              <button className="btn btn-danger btn-sm"><Icon name="x" size={13} /> Reject</button>
              <button className="btn btn-ghost btn-sm"><Icon name="flag" size={13} /> Escalate</button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function stepsSummary(steps) {
  const passed = steps.filter(s => s.status === 'passed').length;
  return `${passed}/${steps.length}`;
}
function totalDuration(steps) {
  // Just return a fake summed display
  const t = steps.filter(s => s.status === 'passed').reduce((a, s) => a + parseDur(s.dur), 0);
  if (t < 60) return `${t.toFixed(0)}s`;
  if (t < 3600) return `${Math.floor(t/60)}m ${Math.round(t%60)}s`;
  return `${Math.floor(t/3600)}h ${Math.floor((t%3600)/60)}m`;
}
function parseDur(s) {
  if (!s || s === '—') return 0;
  let total = 0;
  const m = s.matchAll(/(\d+(?:\.\d+)?)\s*(h|m|s)/g);
  for (const [, n, u] of m) {
    if (u === 'h') total += +n * 3600;
    else if (u === 'm') total += +n * 60;
    else total += +n;
  }
  return total;
}

// ── Per-agent metrics panels ───────────────────────────────────────────────

function IngestionPanel() {
  return (
    <>
      <div className="card">
        <div className="card-head"><h3>Ingestion Metrics</h3><span className="head-meta mono">phi_raw.claims_bronze</span></div>
        <div className="kv-grid">
          <Kv label="Rows Loaded" value="18,492" />
          <Kv label="File Size" value="142.8" unit="MB" />
          <Kv label="Throughput" value="318" unit="rows/sec" />
          <Kv label="Schema Version" value={<span className="mono" style={{ fontSize: 14 }}>v2026.05.1</span>} />
        </div>
      </div>
      <div className="card">
        <div className="card-head"><h3>Source</h3></div>
        <div className="fcol gap-12">
          <KvRow label="Source URI" value={INGEST_METRICS.source_file} mono />
          <KvRow label="Format" value="parquet · snappy compressed" />
          <KvRow label="Target Table" value={INGEST_METRICS.target_table} mono />
          <KvRow label="Ingest Timestamp" value="2026-05-20 08:14:22 IST" mono />
          <KvRow label="Partition" value="DATE(_PARTITIONTIME) = 2026-05-20" mono />
        </div>
      </div>
      <div className="card">
        <div className="card-head"><h3>Output Artifacts</h3></div>
        <Artifact icon="database" name="phi_raw.claims_bronze@2026-05-20" meta="BigQuery table · 18,492 rows · 142.8 MB" />
        <Artifact icon="file" name="ingest_manifest_5d9e2b1f.json" meta="Provenance metadata · 2.4 KB" />
      </div>
    </>
  );
}

function SmscaPanel() {
  const conf = SMSCA_METRICS;
  const total = conf.confidence.HIGH + conf.confidence.MEDIUM + conf.confidence.LOW;
  return (
    <>
      <div className="card">
        <div className="card-head"><h3>Mapping Metrics</h3><span className="head-meta">Gemini Pro + Flash</span></div>
        <div className="kv-grid">
          <Kv label="Conformance Score" value={(conf.conformance_score * 100).toFixed(1)} unit="/100" sub="FHIR R4 + ACORD" color="var(--st-green)" gauge gaugeValue={conf.conformance_score * 100} />
          <Kv label="Fields Mapped" value="142" unit={`/ ${total + conf.fields_unmapped + conf.fields_new}`} sub={`${conf.fields_unmapped} unmapped · ${conf.fields_new} new`} />
        </div>
        <div className="mt-16">
          <div className="flex jc-sb" style={{ fontSize: 11.5, color: 'var(--text-3)', marginBottom: 6 }}>
            <span>Confidence distribution</span>
            <span className="mono tnum">{total} fields</span>
          </div>
          <div className="bar" style={{ height: 10 }}>
            <i style={{ width: `${conf.confidence.HIGH / total * 100}%`, background: 'var(--st-green)' }} title={`HIGH ${conf.confidence.HIGH}`} />
            <i style={{ width: `${conf.confidence.MEDIUM / total * 100}%`, background: 'var(--st-amber)' }} title={`MEDIUM ${conf.confidence.MEDIUM}`} />
            <i style={{ width: `${conf.confidence.LOW / total * 100}%`, background: 'var(--st-red)' }} title={`LOW ${conf.confidence.LOW}`} />
          </div>
          <div className="flex gap-16 mt-12" style={{ fontSize: 11.5 }}>
            <LegendDot color="var(--st-green)" label="HIGH" value={conf.confidence.HIGH} />
            <LegendDot color="var(--st-amber)" label="MEDIUM" value={conf.confidence.MEDIUM} />
            <LegendDot color="var(--st-red)" label="LOW" value={conf.confidence.LOW} />
          </div>
        </div>
      </div>

      <div className="card">
        <div className="card-head"><h3>Output Artifacts</h3><span className="head-meta">5 files</span></div>
        <Artifact icon="file" name="mapping_doc.json" meta="142 field mappings · 88.2 KB" />
        <Artifact icon="file" name="confidence_doc.json" meta="HIGH/MEDIUM/LOW breakdown · 6.4 KB" />
        <Artifact icon="file" name="conformance_doc.json" meta="FHIR + ACORD compliance · 3.2 KB" />
        <Artifact icon="file" name="visual_diff.json" meta="MAPPED / UNMAPPED / NEW · 18.9 KB" />
        <Artifact icon="code" name="bronze_to_silver_transform.sql" meta="Production BigQuery SQL · 4.1 KB" />
      </div>

      <div className="card">
        <div className="card-head"><h3>HITL Status</h3></div>
        <div className="flex ai-c gap-12">
          <Chip status="PASSED">APPROVED</Chip>
          <span style={{ fontSize: 12.5, color: 'var(--text-2)' }}>
            by <span style={{ color: 'var(--text-0)' }}>@priya.rao</span> at <span className="mono">09:05:21 IST</span>
          </span>
        </div>
      </div>
    </>
  );
}

function DqPanel() {
  return (
    <>
      <div className="card">
        <div className="card-head"><h3>Data Quality</h3><span className="head-meta">37 rules · Dataplex + Gemini</span></div>
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16, alignItems: 'center' }}>
          <div style={{ textAlign: 'center' }}>
            <Gauge value={DQ_METRICS.dataplex_score} color="var(--st-green)" />
            <div className="kpi-label" style={{ marginTop: 8, marginBottom: 0 }}>Dataplex Score</div>
          </div>
          <div className="fcol gap-12">
            <KvRow label="Overall Health" value={<Chip status="HEALTHY" />} />
            <KvRow label="Compliance" value={<Chip status="PASS" />} />
            <KvRow label="Gate" value={<Chip status="AWAITING_REVIEW" />} />
            <KvRow label="Pass Rate" value="94.2%" mono />
          </div>
        </div>
      </div>

      <div className="card">
        <div className="card-head"><h3>Record Flow</h3></div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 12 }}>
          <Kv label="Total Input" value="18,492" sub="from Bronze" />
          <Kv label="Clean → Silver" value="17,417" sub="94.2%" color="var(--st-green)" />
          <Kv label="Failed → Quarantine" value="1,075" sub="5.8%" color="var(--st-red)" />
        </div>
        <div className="bar mt-16" style={{ height: 8 }}>
          <i style={{ width: '94.2%', background: 'var(--st-green)' }} />
          <i style={{ width: '5.8%', background: 'var(--st-red)' }} />
        </div>
      </div>

      <div className="card">
        <div className="card-head"><h3>Auto-fix &amp; Rules</h3></div>
        <div className="kv-grid">
          <Kv label="Corrections Made" value="312" sub="across 7 fixer types" />
          <Kv label="New Rules" value="2" sub="Gemini-proposed" color="var(--accent)" />
          <Kv label="HITL Records" value="14" sub="awaiting decision" color="var(--st-amber)" />
          <Kv label="Quarantined" value="1,075" sub="phi_quarantine.failed_records" />
        </div>
      </div>

      <div className="card">
        <div className="card-head"><h3>Output Artifacts</h3></div>
        <Artifact icon="database" name="phi_data_products.clean_claims" meta="Silver · 17,417 rows" />
        <Artifact icon="database" name="phi_quarantine.failed_records" meta="1,075 rows · 7 failure types" />
        <Artifact icon="file" name="source_health_scorecard.json" meta="12.7 KB" />
      </div>
    </>
  );
}

function LineagePanel() {
  return (
    <>
      <div className="card">
        <div className="card-head"><h3>Lineage Metrics</h3><span className="head-meta">Not yet run for current cycle</span></div>
        <div className="kv-grid">
          <Kv label="Lineage Nodes" value="24" sub="6 upstream · 11 downstream" />
          <Kv label="Warnings" value="2" color="var(--st-amber)" sub="last run" />
        </div>
      </div>

      <div className="card">
        <div className="card-head"><h3>Risk Profile</h3><span className="head-meta">P1 / P2 / P3</span></div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 12 }}>
          <Kv label="P1 Critical" value="1" color="var(--st-red)" sub="blocks release" />
          <Kv label="P2 High" value="3" color="var(--st-orange)" sub="this week" />
          <Kv label="P3 Advisory" value="7" color="var(--st-amber)" sub="informational" />
        </div>
      </div>

      <div className="card">
        <div className="card-head"><h3>HITL Checkpoints</h3><span className="head-meta">2 stages</span></div>
        <div className="fcol gap-8">
          <div style={{ padding: '10px 12px', border: '1px solid var(--border-0)', borderRadius: 8, background: 'var(--bg-1)' }}>
            <div className="flex ai-c jc-sb">
              <span style={{ fontWeight: 500 }}>Checkpoint A · Post-ingestion review</span>
              <Chip status="PENDING" />
            </div>
            <div className="text-3" style={{ fontSize: 11.5, marginTop: 4 }}>Will activate after lineage graph is pulled</div>
          </div>
          <div style={{ padding: '10px 12px', border: '1px solid var(--border-0)', borderRadius: 8, background: 'var(--bg-1)' }}>
            <div className="flex ai-c jc-sb">
              <span style={{ fontWeight: 500 }}>Checkpoint B · Post-analysis review</span>
              <Chip status="PENDING" />
            </div>
            <div className="text-3" style={{ fontSize: 11.5, marginTop: 4 }}>Will activate before PDF render</div>
          </div>
        </div>
      </div>

      <div className="card">
        <div className="card-head"><h3>Last Attestation Pack</h3></div>
        <Artifact icon="file" name="attestation_2026-05-19.md" meta="24.1 KB · 7 sections" />
        <Artifact icon="pdf" name="attestation_2026-05-19.pdf" meta="380.4 KB · 14 pages" />
      </div>
    </>
  );
}

// Tiny helpers
function Kv({ label, value, unit, sub, color, gauge, gaugeValue }) {
  return (
    <div className="kv">
      <div className="kv-label">{label}</div>
      {gauge ? (
        <>
          <div className="kv-value" style={{ color: color }}>{value}<span className="unit">{unit}</span></div>
        </>
      ) : (
        <div className="kv-value" style={{ color: color }}>{value}{unit && <span className="unit">{unit}</span>}</div>
      )}
      {sub && <div className="kv-sub">{sub}</div>}
    </div>
  );
}

function KvRow({ label, value, mono }) {
  return (
    <div className="flex jc-sb ai-c" style={{ fontSize: 13 }}>
      <span style={{ color: 'var(--text-3)' }}>{label}</span>
      <span className={mono ? 'mono' : ''} style={{ color: 'var(--text-0)', textAlign: 'right', maxWidth: '60%', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
        {value}
      </span>
    </div>
  );
}

function LegendDot({ color, label, value }) {
  return (
    <span className="flex ai-c gap-6">
      <span style={{ width: 8, height: 8, borderRadius: 2, background: color }} />
      <span style={{ color: 'var(--text-2)' }}>{label}</span>
      <span className="mono tnum" style={{ color: 'var(--text-0)' }}>{value}</span>
    </span>
  );
}

function Artifact({ icon, name, meta }) {
  return (
    <div className="artifact">
      <div className="artifact-icon"><Icon name={icon} size={16} /></div>
      <div className="artifact-body">
        <div className="artifact-name">{name}</div>
        <div className="artifact-meta">{meta}</div>
      </div>
      <div className="flex gap-6">
        <button className="btn btn-ghost btn-xs"><Icon name="eye" size={11} /></button>
        <button className="btn btn-ghost btn-xs"><Icon name="download" size={11} /></button>
      </div>
    </div>
  );
}

Object.assign(window, { AgentDetail, Artifact, Kv, KvRow });
