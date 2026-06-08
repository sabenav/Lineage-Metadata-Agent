// src/screens/Reports.jsx

function Reports() {
  const [query, setQuery] = React.useState('');
  const [agentFilter, setAgentFilter] = React.useState('all');
  const [typeFilter, setTypeFilter] = React.useState('all');
  const [preview, setPreview] = React.useState(null);

  const filtered = ARTIFACTS.filter(a => {
    if (agentFilter !== 'all' && a.agent !== agentFilter) return false;
    if (typeFilter !== 'all' && a.type !== typeFilter) return false;
    if (query && !a.name.toLowerCase().includes(query.toLowerCase()) && !a.runId.includes(query)) return false;
    return true;
  });

  const types = Array.from(new Set(ARTIFACTS.map(a => a.type)));

  return (
    <div data-screen-label="Reports">
      <div className="flex ai-c jc-sb mb-20">
        <div>
          <h1 className="page-title">Reports &amp; Artifacts</h1>
          <p className="page-sub">All generated artifacts across pipeline runs · {ARTIFACTS.length} items, preview &amp; download</p>
        </div>
        <div className="flex gap-8">
          <button className="btn btn-ghost btn-sm"><Icon name="download" size={13} /> Bulk download</button>
          <button className="btn btn-sm"><Icon name="external" size={13} /> Open GCS bucket</button>
        </div>
      </div>

      {/* Filter row */}
      <div className="card mb-20" style={{ padding: 14 }}>
        <div className="flex gap-8 ai-c">
          <div style={{ position: 'relative', flex: 1, minWidth: 240 }}>
            <Icon name="search" size={14} style={{ position: 'absolute', left: 12, top: '50%', transform: 'translateY(-50%)', color: 'var(--text-3)' }} />
            <input className="input" placeholder="Search by filename or run ID…" value={query} onChange={e => setQuery(e.target.value)}
                   style={{ paddingLeft: 36 }} />
          </div>
          <select className="select" value={agentFilter} onChange={e => setAgentFilter(e.target.value)} style={{ width: 200 }}>
            <option value="all">All agents</option>
            {AGENTS.map(a => <option key={a.id} value={a.id}>{a.short}</option>)}
          </select>
          <select className="select" value={typeFilter} onChange={e => setTypeFilter(e.target.value)} style={{ width: 200 }}>
            <option value="all">All types</option>
            {types.map(t => <option key={t} value={t}>{t}</option>)}
          </select>
          <button className="btn btn-ghost btn-sm" onClick={() => { setQuery(''); setAgentFilter('all'); setTypeFilter('all'); }}>
            Clear
          </button>
        </div>
      </div>

      <div className="card" style={{ padding: 0 }}>
        <table className="tbl">
          <thead>
            <tr>
              <th></th>
              <th>Artifact</th>
              <th>Type</th>
              <th>Agent</th>
              <th>Run ID</th>
              <th>Generated</th>
              <th>Size</th>
              <th className="col-action">Actions</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map(a => (
              <tr key={a.id} style={{ cursor: 'pointer' }} onClick={() => setPreview(a)}>
                <td style={{ width: 40 }}>
                  <div style={{
                    width: 28, height: 28, borderRadius: 6,
                    background: 'var(--accent-bg)', color: 'var(--accent-fg)',
                    display: 'grid', placeItems: 'center',
                  }}>
                    <Icon name={a.fmt === 'pdf' ? 'pdf' : a.fmt === 'sql' ? 'code' : a.fmt === 'scorecard' ? 'shield' : 'file'} size={14} />
                  </div>
                </td>
                <td className="mono" style={{ color: 'var(--text-0)', fontSize: 12.5, fontWeight: 500 }}>{a.name}</td>
                <td>
                  <span className="mono" style={{
                    fontSize: 11, padding: '2px 8px', borderRadius: 4,
                    background: 'var(--bg-3)', color: 'var(--text-1)',
                  }}>{a.type}</span>
                </td>
                <td className="text-2">{AGENT_BY_ID[a.agent]?.short}</td>
                <td><CopyId id={a.runId + '-full-id-extra'} /></td>
                <td><RelTime iso={a.generatedAt} /></td>
                <td className="mono tnum text-2">{a.size}</td>
                <td className="col-action">
                  <div className="flex jc-fe gap-6" onClick={e => e.stopPropagation()}>
                    <button className="btn btn-ghost btn-xs" onClick={() => setPreview(a)}>
                      <Icon name="eye" size={11} /> Preview
                    </button>
                    <button className="btn btn-ghost btn-xs"><Icon name="download" size={11} /></button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {filtered.length === 0 && (
          <div className="empty">
            <div className="empty-icon"><Icon name="search" size={18} /></div>
            <div style={{ color: 'var(--text-1)', fontSize: 14, fontWeight: 500 }}>No artifacts match</div>
            <div style={{ fontSize: 12.5, marginTop: 4 }}>Adjust filters or clear the search box.</div>
          </div>
        )}
      </div>

      {preview && <ReportPreviewDrawer artifact={preview} onClose={() => setPreview(null)} />}
    </div>
  );
}

function ReportPreviewDrawer({ artifact, onClose }) {
  return (
    <>
      <div className="drawer-scrim" onClick={onClose} />
      <div className="drawer">
        <div className="drawer-head">
          <div style={{
            width: 34, height: 34, borderRadius: 8,
            background: 'var(--accent-bg)', color: 'var(--accent-fg)',
            display: 'grid', placeItems: 'center', flexShrink: 0,
          }}>
            <Icon name={artifact.fmt === 'pdf' ? 'pdf' : artifact.fmt === 'sql' ? 'code' : 'file'} size={16} />
          </div>
          <div className="fcol gap-4" style={{ flex: 1, minWidth: 0 }}>
            <h3>{artifact.name}</h3>
            <div className="head-meta">
              {artifact.type} · {AGENT_BY_ID[artifact.agent]?.short} · run <CopyId id={artifact.runId + '-full'} /> · {artifact.size}
            </div>
          </div>
          <button className="btn btn-sm"><Icon name="download" size={13} /> Download</button>
          <button className="icon-btn" onClick={onClose}><Icon name="x" size={16} /></button>
        </div>
        <div className="drawer-body">
          {artifact.fmt === 'md' || artifact.fmt === 'pdf' ? <AttestationPreview /> :
           artifact.fmt === 'sql' ? <SqlPreview /> :
           artifact.fmt === 'scorecard' ? <ScorecardPreview /> :
           <MappingPreview />}
        </div>
        <div className="drawer-foot">
          <div className="text-3" style={{ fontSize: 11.5 }}>
            Generated by Agent <span className="mono">{AGENT_BY_ID[artifact.agent]?.num}</span> · <RelTime iso={artifact.generatedAt} />
          </div>
          <div className="flex gap-8">
            <button className="btn btn-ghost btn-sm">Open in GCS</button>
            <button className="btn btn-sm"><Icon name="external" size={13} /> Share</button>
          </div>
        </div>
      </div>
    </>
  );
}

// Markdown render (very minimal)
function AttestationPreview() {
  const lines = ATTESTATION_MD.split('\n');
  const out = [];
  let inList = false;
  let buffer = [];
  const flush = () => {
    if (inList) { out.push(<ul key={'ul' + out.length}>{buffer}</ul>); buffer = []; inList = false; }
  };
  const inline = (s) => {
    // bold and code
    const parts = [];
    let i = 0;
    const re = /(\*\*([^*]+)\*\*|`([^`]+)`)/g;
    let m;
    while ((m = re.exec(s)) !== null) {
      if (m.index > i) parts.push(s.slice(i, m.index));
      if (m[2]) parts.push(<strong key={parts.length}>{m[2]}</strong>);
      else parts.push(<code key={parts.length}>{m[3]}</code>);
      i = m.index + m[0].length;
    }
    if (i < s.length) parts.push(s.slice(i));
    return parts;
  };
  lines.forEach((line, idx) => {
    if (line.startsWith('# ')) { flush(); out.push(<h1 key={idx}>{inline(line.slice(2))}</h1>); }
    else if (line.startsWith('## ')) { flush(); out.push(<h2 key={idx}>{inline(line.slice(3))}</h2>); }
    else if (line.startsWith('### ')) { flush(); out.push(<h3 key={idx}>{inline(line.slice(4))}</h3>); }
    else if (line.startsWith('> ')) { flush(); out.push(<div key={idx} className="callout">{inline(line.slice(2))}</div>); }
    else if (line.startsWith('- ')) { inList = true; buffer.push(<li key={idx}>{inline(line.slice(2))}</li>); }
    else if (/^\d+\.\s/.test(line)) { inList = true; buffer.push(<li key={idx}>{inline(line.replace(/^\d+\.\s/, ''))}</li>); }
    else if (line.trim() === '') { flush(); }
    else { flush(); out.push(<p key={idx}>{inline(line)}</p>); }
  });
  flush();
  return <div className="md">{out}</div>;
}

function SqlPreview() {
  const code = SQL_PREVIEW;
  // very lightweight tokenizer (kw, str, num, com)
  const renderLine = (line) => {
    const parts = [];
    let rest = line;
    if (rest.startsWith('--')) return <span className="com">{rest}</span>;
    const re = /(\bSELECT\b|\bFROM\b|\bAS\b|\bCAST\b|\bDATE\b|\bDATETIME\b|\bWHERE\b|\bAND\b|\bOR\b|\bCREATE\b|\bOR\b|\bREPLACE\b|\bTABLE\b|\bPARTITION BY\b|\bCLUSTER BY\b|\bNUMERIC\b|\bIS\b|\bNOT\b|\bNULL\b|\bTRUE\b|\bCURRENT_TIMESTAMP\b|\bTIMESTAMP\b)|('[^']*')|(\b\d+\b)|(--.*$)/g;
    let m, last = 0, key = 0;
    while ((m = re.exec(rest)) !== null) {
      if (m.index > last) parts.push(<React.Fragment key={key++}>{rest.slice(last, m.index)}</React.Fragment>);
      if (m[1]) parts.push(<span key={key++} className="kw">{m[1]}</span>);
      else if (m[2]) parts.push(<span key={key++} className="str">{m[2]}</span>);
      else if (m[3]) parts.push(<span key={key++} className="num">{m[3]}</span>);
      else if (m[4]) parts.push(<span key={key++} className="com">{m[4]}</span>);
      last = m.index + m[0].length;
    }
    if (last < rest.length) parts.push(<React.Fragment key={key++}>{rest.slice(last)}</React.Fragment>);
    return parts;
  };
  const [copied, setCopied] = React.useState(false);
  return (
    <>
      <div className="kpi-label" style={{ marginBottom: 8 }}>BigQuery SQL · Bronze → Silver transform</div>
      <pre className="code">
        <button className="btn btn-ghost btn-xs copy" onClick={() => { navigator.clipboard.writeText(code); setCopied(true); setTimeout(() => setCopied(false), 1500); }}>
          <Icon name={copied ? 'check' : 'copy'} size={11} /> {copied ? 'Copied' : 'Copy'}
        </button>
        {code.split('\n').map((l, i) => (
          <div key={i}>
            <span className="com" style={{ display: 'inline-block', width: 30, opacity: 0.4, userSelect: 'none' }}>{String(i + 1).padStart(2, ' ')}</span>
            {renderLine(l)}
          </div>
        ))}
      </pre>
    </>
  );
}

function ScorecardPreview() {
  return (
    <div className="fcol gap-20">
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16, alignItems: 'center' }}>
        <div style={{ textAlign: 'center', padding: '20px 0' }}>
          <Gauge value={DQ_METRICS.dataplex_score} color="var(--st-green)" />
          <div style={{ marginTop: 12 }}>
            <Chip status="HEALTHY">HEALTHY</Chip>
          </div>
        </div>
        <div className="fcol gap-12">
          <KvRow label="Total Input" value={<span className="mono">18,492</span>} />
          <KvRow label="Pass Rate" value={<span className="mono">94.2%</span>} />
          <KvRow label="Clean → Silver" value={<span className="mono">17,417</span>} />
          <KvRow label="Quarantined" value={<span className="mono">1,075</span>} />
          <KvRow label="Auto-corrected" value={<span className="mono">312</span>} />
          <KvRow label="HITL pending" value={<span className="mono">14</span>} />
        </div>
      </div>

      <div>
        <div className="kpi-label" style={{ marginBottom: 10 }}>Failure breakdown</div>
        <div className="fcol gap-8">
          {[
            { label: 'PII pattern in free-text', count: 14, color: 'var(--st-red)' },
            { label: 'Discharge before admission', count: 187, color: 'var(--st-orange)' },
            { label: 'Outlier claim amount', count: 3, color: 'var(--st-amber)' },
            { label: 'TPA code not in dictionary', count: 421, color: 'var(--st-blue)' },
            { label: 'Currency mismatch', count: 88, color: 'var(--st-blue)' },
            { label: 'Age out of range', count: 184, color: 'var(--accent)' },
            { label: 'Other DQ failures', count: 178, color: 'var(--st-gray)' },
          ].map((row, i) => (
            <div key={i} className="flex ai-c gap-12">
              <span style={{ width: 200, fontSize: 12.5, color: 'var(--text-1)' }}>{row.label}</span>
              <div className="bar" style={{ flex: 1, marginTop: 0, height: 8 }}>
                <i style={{ width: `${Math.min(100, row.count / 4)}%`, background: row.color }} />
              </div>
              <span className="mono tnum" style={{ width: 50, textAlign: 'right', fontSize: 12 }}>{row.count}</span>
            </div>
          ))}
        </div>
      </div>

      <div>
        <div className="kpi-label" style={{ marginBottom: 10 }}>Compliance gates</div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 12 }}>
          <ComplianceTile label="HIPAA" status="PASS" />
          <ComplianceTile label="IRDAI" status="PASS" />
          <ComplianceTile label="GDPR" status="PASS" />
        </div>
      </div>
    </div>
  );
}

function ComplianceTile({ label, status }) {
  return (
    <div style={{ background: 'var(--bg-2)', border: '1px solid var(--border-0)', borderRadius: 8, padding: 14 }}>
      <div className="flex ai-c jc-sb">
        <span style={{ fontWeight: 600 }}>{label}</span>
        <Chip status={status === 'PASS' ? 'PASSED' : 'FAILED'} />
      </div>
      <div className="text-3" style={{ fontSize: 11.5, marginTop: 6 }}>All gates green</div>
    </div>
  );
}

function MappingPreview() {
  return (
    <>
      <div className="kpi-label" style={{ marginBottom: 8 }}>Field-level mapping · 142 mapped · 9 unmapped · 4 new</div>
      <table className="tbl" style={{ background: 'var(--bg-2)', border: '1px solid var(--border-0)', borderRadius: 8, overflow: 'hidden' }}>
        <thead>
          <tr>
            <th>Source Field</th>
            <th>Target</th>
            <th>Standard</th>
            <th>Confidence</th>
            <th>Transform</th>
          </tr>
        </thead>
        <tbody>
          {MAPPING_PREVIEW.map((m, i) => (
            <tr key={i}>
              <td className="mono">{m.src}</td>
              <td className="mono" style={{ fontSize: 11.5 }}>{m.tgt}</td>
              <td>{m.std === '—' ? <span className="text-3">—</span> :
                <span className="mono" style={{ fontSize: 11, padding: '2px 6px', borderRadius: 4, background: 'var(--bg-3)' }}>{m.std}</span>}</td>
              <td>
                {m.conf === null ? <span className="text-3">new</span> :
                  <div className="flex ai-c gap-8">
                    <div className="bar" style={{ flex: 1, marginTop: 0, height: 4, minWidth: 60 }}>
                      <i style={{
                        width: `${m.conf * 100}%`,
                        background: m.conf > 0.85 ? 'var(--st-green)' : m.conf > 0.6 ? 'var(--st-amber)' : 'var(--st-red)',
                      }} />
                    </div>
                    <span className="mono tnum" style={{ fontSize: 11 }}>{(m.conf * 100).toFixed(0)}%</span>
                  </div>}
              </td>
              <td className="mono" style={{ fontSize: 11, color: 'var(--text-2)' }}>{m.tx}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

Object.assign(window, { Reports });
