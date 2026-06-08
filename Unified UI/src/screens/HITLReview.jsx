// src/screens/HITLReview.jsx

function HITLReview({ hitlItems, onResolve }) {
  const [tab, setTab] = React.useState('dq');
  const [expanded, setExpanded] = React.useState(null);
  const [comment, setComment] = React.useState('');

  const tabs = [
    { id: 'smsca',    label: 'Schema Mapping',  items: hitlItems.smsca,   icon: 'shuffle' },
    { id: 'dq',       label: 'DQ Records',      items: hitlItems.dq,      icon: 'shield' },
    { id: 'lineage',  label: 'Lineage Checkpoints', items: hitlItems.lineage, icon: 'graph' },
    { id: 'done',     label: 'Completed',       items: COMPLETED_REVIEWS, icon: 'check' },
  ];
  const activeItems = tabs.find(t => t.id === tab)?.items || [];

  return (
    <div data-screen-label="HITL Review">
      <div className="flex ai-c jc-sb mb-20">
        <div>
          <h1 className="page-title">HITL Review Center</h1>
          <p className="page-sub">All pending human-in-the-loop decisions across the pipeline · SLA 48h</p>
        </div>
        <div className="flex ai-c gap-8">
          <button className="btn btn-ghost btn-sm"><Icon name="filter" size={13} /> Filters</button>
          <button className="btn btn-sm"><Icon name="download" size={13} /> Export decisions</button>
        </div>
      </div>

      {/* Summary strip */}
      <div className="kpi-grid" style={{ gridTemplateColumns: 'repeat(4, 1fr)', marginBottom: 24 }}>
        <SlaCard label="Pending Reviews" value={hitlItems.smsca.length + hitlItems.dq.length + hitlItems.lineage.length} accent="var(--st-amber)" />
        <SlaCard label="HIGH severity" value={hitlItems.dq.filter(i => i.severity === 'HIGH').length + hitlItems.smsca.filter(i => i.severity === 'HIGH').length} accent="var(--st-red)" />
        <SlaCard label="SLA breaching < 24h" value="0" accent="var(--st-green)" />
        <SlaCard label="Decisions this week" value="38" accent="var(--accent)" sub="34 approved · 3 rejected · 1 escalated" />
      </div>

      {/* Tabs */}
      <div className="tabs">
        {tabs.map(t => (
          <div key={t.id} className="tab" data-active={tab === t.id ? '1' : '0'} onClick={() => { setTab(t.id); setExpanded(null); }}>
            <Icon name={t.icon} size={14} />
            <span>{t.label}</span>
            <span className="count">{t.items.length}</span>
          </div>
        ))}
      </div>

      {/* Table */}
      <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
        {activeItems.length === 0 ? (
          <div className="empty">
            <div className="empty-icon"><Icon name="check" size={20} /></div>
            <div style={{ color: 'var(--text-1)', fontSize: 14, fontWeight: 500, marginBottom: 4 }}>All clear in this lane</div>
            <div style={{ fontSize: 12.5 }}>No pending {tabs.find(t => t.id === tab)?.label.toLowerCase()} reviews.</div>
          </div>
        ) : tab === 'done' ? (
          <table className="tbl">
            <thead>
              <tr>
                <th>Item</th>
                <th>Agent</th>
                <th>Decision</th>
                <th>Decided By</th>
                <th>When</th>
              </tr>
            </thead>
            <tbody>
              {COMPLETED_REVIEWS.map(r => (
                <tr key={r.id}>
                  <td>
                    <div className="fcol gap-4">
                      <span style={{ fontWeight: 500, color: 'var(--text-0)' }}>{r.checkpoint}</span>
                      <span className="mono" style={{ fontSize: 11, color: 'var(--text-3)' }}>{r.summary}</span>
                    </div>
                  </td>
                  <td className="mono text-2" style={{ fontSize: 11.5 }}>{r.agent}</td>
                  <td><Chip status={r.decision === 'APPROVE' ? 'PASSED' : r.decision === 'REJECT' ? 'FAILED' : 'WARNING'}>{r.decision}</Chip></td>
                  <td>@{r.user}</td>
                  <td><RelTime iso={r.at} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <table className="tbl">
            <thead>
              <tr>
                <th style={{ width: 32 }}></th>
                <th>Checkpoint</th>
                <th>Run</th>
                <th>Created</th>
                <th>SLA</th>
                <th>Severity</th>
                <th className="col-action">Actions</th>
              </tr>
            </thead>
            <tbody>
              {activeItems.map(it => (
                <React.Fragment key={it.id}>
                  <tr style={{ cursor: 'pointer' }} onClick={() => setExpanded(expanded === it.id ? null : it.id)}>
                    <td>
                      <Icon name={expanded === it.id ? 'chevD' : 'chevR'} size={12} style={{ color: 'var(--text-3)' }} />
                    </td>
                    <td>
                      <div className="fcol gap-4">
                        <span style={{ fontWeight: 500, color: 'var(--text-0)' }}>{it.checkpoint}</span>
                        <span style={{ fontSize: 11.5, color: 'var(--text-2)' }}>{it.summary}</span>
                      </div>
                    </td>
                    <td><CopyId id={it.runId} /></td>
                    <td><RelTime iso={it.createdAt} /></td>
                    <td>
                      <SlaCountdown deadline={it.slaDeadline} />
                    </td>
                    <td><Chip status={it.severity === 'HIGH' ? 'FAILED' : it.severity === 'MEDIUM' ? 'WARNING' : 'PENDING'}>{it.severity}</Chip></td>
                    <td className="col-action">
                      <div className="flex jc-fe gap-6" onClick={e => e.stopPropagation()}>
                        <button className="btn btn-success btn-sm" onClick={() => onResolve(it.id, 'APPROVE')}>
                          <Icon name="check" size={12} /> Approve
                        </button>
                        <button className="btn btn-danger btn-sm" onClick={() => onResolve(it.id, 'REJECT')}>
                          <Icon name="x" size={12} /> Reject
                        </button>
                        <button className="btn btn-ghost btn-sm"><Icon name="more" size={13} /></button>
                      </div>
                    </td>
                  </tr>
                  {expanded === it.id && (
                    <tr>
                      <td colSpan={7} style={{ padding: 0, background: 'var(--bg-1)' }}>
                        <ExpandedDetail item={it} comment={comment} setComment={setComment} onResolve={(d) => onResolve(it.id, d)} />
                      </td>
                    </tr>
                  )}
                </React.Fragment>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}

function SlaCard({ label, value, accent, sub }) {
  return (
    <div className="kpi" style={{ borderTop: `2px solid ${accent}` }}>
      <div className="kpi-label">{label}</div>
      <div className="kpi-value">{value}</div>
      {sub && <div className="kpi-delta" style={{ color: 'var(--text-3)' }}>{sub}</div>}
    </div>
  );
}

function SlaCountdown({ deadline }) {
  // Deterministic deadline relative to fixed NOW
  const NOW = new Date('2026-05-20T09:00:00Z').getTime();
  const diff = new Date(deadline).getTime() - NOW;
  const hours = Math.floor(diff / (1000 * 60 * 60));
  const breachSoon = hours < 12;
  return (
    <span className={'mono tnum'} style={{
      color: breachSoon ? 'var(--st-red-fg)' : hours < 24 ? 'var(--st-amber-fg)' : 'var(--text-1)',
      fontSize: 12,
    }}>
      {hours}h remaining
    </span>
  );
}

function ExpandedDetail({ item, comment, setComment, onResolve }) {
  return (
    <div style={{ padding: '20px 24px', borderTop: '1px solid var(--border-0)' }}>
      <div className="flex jc-sb mb-16" style={{ gap: 24 }}>
        <div className="fcol gap-4" style={{ minWidth: 0 }}>
          <span className="kpi-label">Context</span>
          <p style={{ fontSize: 13, margin: 0, color: 'var(--text-1)' }}>
            This checkpoint is gating <CopyId id={item.runId + '-full-uuid'} />.
            Pipeline cannot proceed until you resolve.
          </p>
        </div>
        <div className="fcol gap-4">
          <span className="kpi-label">Rule</span>
          <code style={{ fontSize: 12, background: 'var(--bg-3)', padding: '4px 8px', borderRadius: 4 }}>
            {item.details?.rule || 'SMSCA-mapping-gate'}
          </code>
        </div>
      </div>

      {/* Detail content varies per agent */}
      {item.agent === 'smsca' && item.details?.unmapped && (
        <div className="mb-16">
          <div className="kpi-label" style={{ marginBottom: 8 }}>Unmapped Fields ({item.details.unmapped.length})</div>
          <table className="tbl" style={{ background: 'var(--bg-2)', border: '1px solid var(--border-0)', borderRadius: 8, overflow: 'hidden' }}>
            <thead>
              <tr><th>Source Field</th><th>Confidence</th><th>AI Suggestion</th></tr>
            </thead>
            <tbody>
              {item.details.unmapped.map((u, i) => (
                <tr key={i}>
                  <td className="mono">{u.src}</td>
                  <td>
                    <div className="flex ai-c gap-8" style={{ width: 140 }}>
                      <div className="bar" style={{ flex: 1, height: 4, marginTop: 0 }}>
                        <i style={{ width: `${u.confidence * 100}%`, background: 'var(--st-amber)' }} />
                      </div>
                      <span className="mono tnum" style={{ fontSize: 11 }}>{(u.confidence * 100).toFixed(0)}%</span>
                    </div>
                  </td>
                  <td className="mono" style={{ fontSize: 12 }}>{u.suggestion}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {item.agent === 'dq' && item.details?.sample && (
        <div className="mb-16">
          <div className="kpi-label" style={{ marginBottom: 8 }}>Flagged Records ({item.details.sample.length} of many)</div>
          <table className="tbl" style={{ background: 'var(--bg-2)', border: '1px solid var(--border-0)', borderRadius: 8, overflow: 'hidden' }}>
            <thead>
              <tr><th>Claim ID</th><th>Issue</th><th>{item.details.sample[0].auto_fix ? 'Proposed Fix' : 'Anomaly'}</th></tr>
            </thead>
            <tbody>
              {item.details.sample.map((r, i) => (
                <tr key={i}>
                  <td className="mono">{r.claim_id}</td>
                  <td>{r.issue || `Amount ${r.amount}`}</td>
                  <td className="mono" style={{ fontSize: 12 }}>{r.auto_fix || `vs. median ${r.median}`}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {item.agent === 'smsca' && item.details?.new && (
        <div className="mb-16">
          <div className="kpi-label" style={{ marginBottom: 8 }}>New Fields ({item.details.new.length})</div>
          <div className="fcol gap-6">
            {item.details.new.map((n, i) => (
              <div key={i} style={{ padding: '8px 12px', border: '1px solid var(--border-0)', borderRadius: 6, background: 'var(--bg-2)', display: 'grid', gridTemplateColumns: '180px 1fr', gap: 12, fontSize: 12.5 }}>
                <span className="mono">{n.src}</span>
                <span className="text-2">{n.note}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="field-label" style={{ marginTop: 16 }}>Decision comment</div>
      <textarea className="textarea" rows={2} value={comment} onChange={e => setComment(e.target.value)}
        placeholder="Required for REJECT / ESCALATE. Recommended for APPROVE on HIGH severity items." />

      <div className="flex ai-c jc-sb mt-16">
        <div className="flex gap-8">
          <button className="btn btn-success" onClick={() => onResolve('APPROVE')}>
            <Icon name="check" size={13} /> APPROVE
          </button>
          <button className="btn btn-danger" onClick={() => onResolve('REJECT')}>
            <Icon name="x" size={13} /> REJECT
          </button>
          <button className="btn"><Icon name="edit" size={13} /> EDIT mapping</button>
          <button className="btn"><Icon name="flag" size={13} /> ESCALATE</button>
          <button className="btn"><Icon name="shield" size={13} /> ADD GUARDRAIL</button>
        </div>
        <span style={{ fontSize: 11.5, color: 'var(--text-3)' }}>
          Decision will be logged with your identity, the comment, and a SHA-256 of the item payload.
        </span>
      </div>
    </div>
  );
}

const COMPLETED_REVIEWS = [
  { id: 'cr-1', checkpoint: 'Schema mapping gate', summary: '142 fields, conformance 0.94', agent: 'smsca', decision: 'APPROVE', user: 'priya.rao', at: '2026-05-20T03:17:09Z' },
  { id: 'cr-2', checkpoint: 'PII review — claimant address', summary: '8 records, all auto-masked', agent: 'dq', decision: 'APPROVE', user: 'priya.rao', at: '2026-05-19T15:42:03Z' },
  { id: 'cr-3', checkpoint: 'Schema mapping gate', summary: '6 unmapped fields', agent: 'smsca', decision: 'REJECT', user: 'arjun.s', at: '2026-05-19T11:08:33Z' },
  { id: 'cr-4', checkpoint: 'Outlier — claim amount', summary: '1 record at ₹81L', agent: 'dq', decision: 'ESCALATE', user: 'arjun.s', at: '2026-05-19T09:24:11Z' },
  { id: 'cr-5', checkpoint: 'Lineage attestation review', summary: 'Pack v2026-05-18', agent: 'lineage', decision: 'APPROVE', user: 'priya.rao', at: '2026-05-18T16:51:09Z' },
  { id: 'cr-6', checkpoint: 'PII review — phone number', summary: '22 records, IRDAI-022 rule', agent: 'dq', decision: 'APPROVE', user: 'priya.rao', at: '2026-05-18T09:22:44Z' },
];

Object.assign(window, { HITLReview });
