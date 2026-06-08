// src/PipelineDiagram.jsx

function PipelineDiagram({ statuses, onNodeClick, running, compact = false }) {
  // statuses: { ingestion: 'COMPLETED', ... }
  return (
    <div className="pipeline-frame">
      <div className="pipeline-head">
        <div className="fcol gap-4">
          <h3>Claims Pipeline · Bronze → Silver → Attestation</h3>
          <div className="text-3" style={{ fontSize: 11.5, fontFamily: 'var(--font-mono)' }}>
            DAG · 4 agents · sequential · {running ? 'live' : 'last sync ' + relativeTime('2026-05-20T08:29:31Z')}
          </div>
        </div>
        <div className="legend">
          <span className="legend-item"><span className="legend-swatch" style={{background: 'var(--st-green)'}} />Completed</span>
          <span className="legend-item"><span className="legend-swatch" style={{background: 'var(--st-blue)'}} />Running</span>
          <span className="legend-item"><span className="legend-swatch" style={{background: 'var(--st-amber)'}} />Review</span>
          <span className="legend-item"><span className="legend-swatch" style={{background: 'var(--st-gray)'}} />Idle</span>
        </div>
      </div>

      <div className="dag-grid">
        {AGENTS.map((agent, i) => {
          const status = statuses[agent.id] || 'IDLE';
          const state = AGENT_STATE[agent.id];
          const nextStatus = i < AGENTS.length - 1 ? (statuses[AGENTS[i + 1].id] || 'IDLE') : null;
          return (
            <React.Fragment key={agent.id}>
              <DagNode agent={agent} status={status} state={state} onClick={() => onNodeClick && onNodeClick(agent.id)} />
              {i < AGENTS.length - 1 && (
                <DagEdge
                  active={status === 'COMPLETED' && (nextStatus === 'RUNNING' || nextStatus === 'AWAITING_REVIEW')}
                  complete={status === 'COMPLETED' && (nextStatus === 'COMPLETED' || nextStatus === 'AWAITING_REVIEW')}
                />
              )}
            </React.Fragment>
          );
        })}
      </div>
    </div>
  );
}

function DagNode({ agent, status, state, onClick }) {
  const [hover, setHover] = React.useState(false);
  return (
    <div className="dag-node" data-status={status} onClick={onClick}
         onMouseEnter={() => setHover(true)} onMouseLeave={() => setHover(false)}>
      <div className="dag-node-head">
        <div className="flex ai-c gap-8" style={{ minWidth: 0 }}>
          <div className="dag-num">{String(agent.num).padStart(2, '0')}</div>
          <div style={{ minWidth: 0, flex: 1 }}>
            <div className="dag-node-title">{agent.short}</div>
          </div>
        </div>
        <Icon name={agent.icon} size={14} style={{ opacity: 0.6, flexShrink: 0 }} />
      </div>
      <div className="dag-node-sub">
        {hover ? agent.long : agent.desc}
      </div>
      <div className="dag-node-foot">
        <Chip status={status} />
        <span title={state?.lastRun}>
          {status === 'IDLE' ? '—' : <RelTime iso={state?.lastRun} />}
        </span>
      </div>
    </div>
  );
}

function DagEdge({ active, complete }) {
  return (
    <div className="dag-edge" data-active={active ? '1' : '0'} data-complete={complete ? '1' : '0'}>
      <svg preserveAspectRatio="none" viewBox="0 0 80 24">
        <path d="M 0 12 L 70 12" />
        <polygon className="arrowhead" points="70,7 80,12 70,17" />
      </svg>
    </div>
  );
}

Object.assign(window, { PipelineDiagram });
