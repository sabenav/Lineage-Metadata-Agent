// src/screens/Dashboard.jsx

function Dashboard({ statuses, running, onNavAgent, onRunPipeline, onPause, onNavHITL, hitlItems }) {
  const totalHitl = hitlItems.smsca.length + hitlItems.dq.length + hitlItems.lineage.length;
  const lastRunStatus = running ? 'IN_PROGRESS' : (statuses.lineage === 'COMPLETED' ? 'COMPLETED' : 'AWAITING_REVIEW');

  return (
    <div data-screen-label="Dashboard">
      <div className="flex ai-c jc-sb mb-20">
        <div>
          <h1 className="page-title">Pipeline Overview</h1>
          <p className="page-sub">Orchestrating 4 agents for the Health-insurance claims pipeline on <span className="mono">anz-cloud-migration</span></p>
        </div>
        <div className="flex ai-c gap-8">
          <button className="btn btn-ghost btn-sm">
            <Icon name="refresh" size={14} /> Refresh
          </button>
          <button className="btn btn-sm">
            <Icon name="external" size={14} /> Open in GCP Console
          </button>
        </div>
      </div>

      {totalHitl > 0 && (
        <div className="banner banner-amber">
          <div className="banner-icon"><Icon name="alert" size={16} /></div>
          <div className="banner-body">
            <div className="banner-title">{totalHitl} item{totalHitl !== 1 ? 's' : ''} require your review before the pipeline can proceed</div>
            <div className="banner-desc">
              {hitlItems.dq.length > 0 && `${hitlItems.dq.length} Data Quality · `}
              {hitlItems.smsca.length > 0 && `${hitlItems.smsca.length} Schema Mapping · `}
              SLA: 48h · oldest: <RelTime iso={hitlItems.dq[0]?.createdAt || hitlItems.smsca[0]?.createdAt} />
            </div>
          </div>
          <button className="btn btn-warn" onClick={onNavHITL}>
            Review Now <Icon name="arrow_right" size={14} />
          </button>
        </div>
      )}

      <PipelineDiagram statuses={statuses} onNodeClick={onNavAgent} running={running} />

      {/* Pipeline control bar */}
      <div className="pipeline-controls">
        <button className="btn btn-primary" onClick={running ? onPause : onRunPipeline}>
          <Icon name={running ? 'pause' : 'play'} size={14} />
          {running ? 'Pause Pipeline' : 'Run Full Pipeline'}
        </button>

        <div className="ctrl-sep" />

        <div className="ctrl-group">
          <span className="ctrl-label">Run from step</span>
          <select className="select" style={{ width: 200 }} defaultValue="ingestion">
            {AGENTS.map(a => (
              <option key={a.id} value={a.id}>{a.num}. {a.short}</option>
            ))}
          </select>
        </div>

        <div className="ctrl-sep" />

        <div className="ctrl-group">
          <Toggle label="Auto-advance" defaultOn={true} />
        </div>

        <div className="ctrl-group">
          <Toggle label="HITL required" defaultOn={true} />
        </div>

        <div style={{ marginLeft: 'auto', fontSize: 11.5, color: 'var(--text-3)' }}>
          <span className="mono">cron: 0 3 * * * IST</span> · next sched <RelTime iso="2026-05-21T03:00:00Z" />
        </div>
      </div>

      {/* KPI cards */}
      <div className="kpi-grid">
        <Kpi label="Total Pipeline Runs" value="1,284" sub="+18 this week" spark={[8,10,12,9,14,18,18]} />
        <Kpi label="Last Run Status" value={
          <span style={{ display: 'inline-flex', alignItems: 'baseline', gap: 10 }}>
            <Chip status={lastRunStatus} />
          </span>
        } valueRaw sub="run 7a8f3c92 · 14m 21s · 3 of 4 agents complete" />
        <Kpi label="Data Quality Score" value="96.4" unit="%" sub={<span style={{ color: 'var(--st-green-fg)' }}>↑ 0.8% vs 7d avg</span>} spark={[94,95,96,95,96,97,96]} color="var(--st-green)" />
        <Kpi label="Attestation Packs" value="142" sub="generated lifetime · last 8h ago" spark={[3,4,3,5,4,6,5]} />
      </div>

      {/* Recent runs */}
      <div className="card" style={{ padding: 0 }}>
        <div style={{ padding: '18px 20px 14px', display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          <div className="fcol gap-4">
            <h3 style={{ margin: 0, fontSize: 14, fontWeight: 600 }}>Recent Pipeline Runs</h3>
            <span className="text-3" style={{ fontSize: 12 }}>Last 7 runs across all environments</span>
          </div>
          <div className="flex ai-c gap-8">
            <button className="btn btn-ghost btn-sm"><Icon name="filter" size={13} /> Filter</button>
            <button className="btn btn-sm">View all <Icon name="chevR" size={12} /></button>
          </div>
        </div>
        <table className="tbl">
          <thead>
            <tr>
              <th>Run ID</th>
              <th>Started</th>
              <th>Status</th>
              <th>Duration</th>
              <th>Progress</th>
              <th>Initiator</th>
              <th className="col-action"></th>
            </tr>
          </thead>
          <tbody>
            {RECENT_RUNS.map(r => (
              <tr key={r.runId}>
                <td><CopyId id={r.runId} /></td>
                <td><RelTime iso={r.startedAt} /></td>
                <td><Chip status={r.status} /></td>
                <td className="mono tnum">{r.duration}</td>
                <td>
                  <div className="flex ai-c gap-8">
                    <ProgressDots steps={r.steps} status={r.status} />
                    <span className="mono tnum" style={{ fontSize: 12, color: 'var(--text-2)' }}>{r.steps}</span>
                  </div>
                </td>
                <td>
                  <span className="flex ai-c gap-6" style={{ fontSize: 12.5 }}>
                    {r.user === 'scheduled'
                      ? <><Icon name="clock" size={13} style={{ opacity: 0.5 }} /> Scheduled</>
                      : <><Icon name="user" size={13} style={{ opacity: 0.5 }} /> @{r.user}</>}
                  </span>
                </td>
                <td className="col-action">
                  <div className="flex jc-fe gap-6">
                    <button className="btn btn-ghost btn-xs">View</button>
                    <button className="btn btn-ghost btn-xs">Re-run</button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function Kpi({ label, value, valueRaw, unit, sub, spark, color }) {
  return (
    <div className="kpi">
      <div className="kpi-label">{label}</div>
      {valueRaw
        ? <div style={{ marginTop: 2 }}>{value}</div>
        : <div className="kpi-value">{value}{unit && <span className="kpi-unit">{unit}</span>}</div>}
      {sub && <div className="kpi-delta" style={{ color: 'var(--text-3)' }}>{sub}</div>}
      {spark && <Spark values={spark} color={color || 'var(--accent)'} />}
    </div>
  );
}

function ProgressDots({ steps, status }) {
  const [done, total] = steps.split('/').map(Number);
  return (
    <div className="flex gap-4">
      {Array.from({ length: total }).map((_, i) => {
        let bg = 'var(--bg-3)';
        let bd = 'var(--border-1)';
        if (i < done) { bg = 'var(--st-green)'; bd = 'var(--st-green-bd)'; }
        else if (i === done && status === 'IN_PROGRESS') { bg = 'var(--st-blue)'; bd = 'var(--st-blue-bd)'; }
        else if (i === done && status === 'FAILED') { bg = 'var(--st-red)'; bd = 'var(--st-red-bd)'; }
        else if (i === done && status === 'AWAITING_REVIEW') { bg = 'var(--st-amber)'; bd = 'var(--st-amber-bd)'; }
        return (
          <span key={i} style={{
            width: 8, height: 8, borderRadius: 2, background: bg, border: '1px solid ' + bd,
            ...(i === done && status === 'IN_PROGRESS' ? { animation: 'pulse-dot 1.4s ease-in-out infinite' } : {}),
          }} />
        );
      })}
    </div>
  );
}

function Toggle({ label, defaultOn, onChange }) {
  const [on, setOn] = React.useState(!!defaultOn);
  return (
    <label className="flex ai-c gap-8" style={{ cursor: 'pointer', fontSize: 12.5, color: 'var(--text-1)' }}>
      <div className="tswitch" data-on={on ? '1' : '0'} onClick={() => { setOn(!on); onChange && onChange(!on); }} />
      <span>{label}</span>
    </label>
  );
}

Object.assign(window, { Dashboard, Kpi, Toggle, ProgressDots });
