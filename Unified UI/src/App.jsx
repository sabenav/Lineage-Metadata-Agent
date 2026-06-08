// src/App.jsx — Top-level state & routing

const TWEAK_DEFAULTS = /*EDITMODE-BEGIN*/{
  "theme": "dark",
  "accent": "#7c83ff",
  "density": "regular",
  "showHitl": true,
  "demoMode": "completed"
}/*EDITMODE-END*/;

const ACCENT_HUE = {
  '#7c83ff': 260,  // indigo (default)
  '#22d3ee': 195,  // cyan
  '#34d399': 155,  // emerald
  '#f59e0b': 75,   // amber
  '#f472b6': 340,  // pink
};

function App() {
  const [t, setTweak] = useTweaks(TWEAK_DEFAULTS);
  const [route, setRoute] = React.useState({ screen: 'dashboard', agentId: null });
  const [sidebarCollapsed, setSidebarCollapsed] = React.useState(false);
  const [running, setRunning] = React.useState(false);
  const [statuses, setStatuses] = React.useState({
    ingestion: 'COMPLETED', smsca: 'COMPLETED', dq: 'AWAITING_REVIEW', lineage: 'IDLE',
  });
  const [hitlItems, setHitlItems] = React.useState(HITL_ITEMS);

  // Apply theme & density on root
  React.useEffect(() => {
    document.documentElement.dataset.theme = t.theme;
    document.documentElement.dataset.density = t.density;
    document.documentElement.style.setProperty('--accent-h', ACCENT_HUE[t.accent] || 250);
  }, [t.theme, t.density, t.accent]);

  // Demo mode controls baseline status
  React.useEffect(() => {
    if (t.demoMode === 'completed') {
      setStatuses({ ingestion: 'COMPLETED', smsca: 'COMPLETED', dq: 'AWAITING_REVIEW', lineage: 'IDLE' });
    } else if (t.demoMode === 'fresh') {
      setStatuses({ ingestion: 'IDLE', smsca: 'IDLE', dq: 'IDLE', lineage: 'IDLE' });
    } else if (t.demoMode === 'failed') {
      setStatuses({ ingestion: 'COMPLETED', smsca: 'FAILED', dq: 'IDLE', lineage: 'IDLE' });
    }
  }, [t.demoMode]);

  // Pipeline runner: progresses statuses through stages
  React.useEffect(() => {
    if (!running) return;
    const order = ['ingestion', 'smsca', 'dq', 'lineage'];
    let i = order.findIndex(id => statuses[id] !== 'COMPLETED');
    if (i === -1) { setRunning(false); return; }
    const cur = order[i];
    setStatuses(s => ({ ...s, [cur]: 'RUNNING' }));
    const timer = setTimeout(() => {
      setStatuses(s => ({ ...s, [cur]: 'COMPLETED' }));
    }, 1800);
    return () => clearTimeout(timer);
  }, [running, statuses]);

  const onRunPipeline = () => {
    setStatuses({ ingestion: 'IDLE', smsca: 'IDLE', dq: 'IDLE', lineage: 'IDLE' });
    setTimeout(() => setRunning(true), 100);
  };
  const onPause = () => setRunning(false);

  const onNavAgent = (id) => setRoute({ screen: 'agent', agentId: id });

  const onResolveHitl = (id, decision) => {
    setHitlItems(items => {
      const next = { ...items };
      for (const lane of Object.keys(next)) {
        next[lane] = next[lane].filter(x => x.id !== id);
      }
      return next;
    });
    // If DQ HITL is cleared, mark DQ as COMPLETED and pause
    if (statuses.dq === 'AWAITING_REVIEW') {
      setTimeout(() => setStatuses(s => ({ ...s, dq: 'COMPLETED' })), 300);
    }
  };

  // Build breadcrumbs
  const crumbs = (() => {
    const base = ['PHI Platform'];
    if (route.screen === 'dashboard') return [...base, 'Dashboard'];
    if (route.screen === 'agent') return [...base, 'Agents', AGENT_BY_ID[route.agentId]?.short || ''];
    if (route.screen === 'hitl') return [...base, 'HITL Review'];
    if (route.screen === 'settings') return [...base, 'Settings'];
    if (route.screen === 'reports') return [...base, 'Reports & Artifacts'];
    if (route.screen === 'agents') return [...base, 'Agents'];
    return base;
  })();

  const totalHitl = hitlItems.smsca.length + hitlItems.dq.length + hitlItems.lineage.length;

  const onNav = (screen) => {
    if (screen === 'agents') {
      setRoute({ screen: 'agents', agentId: null });
    } else {
      setRoute({ screen, agentId: null });
    }
  };

  return (
    <div className="app" data-sidebar={sidebarCollapsed ? 'collapsed' : 'expanded'}>
      <Sidebar
        current={route.screen}
        onNav={onNav}
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed(!sidebarCollapsed)}
        hitlCount={totalHitl}
      />
      <main className="main">
        <Header
          crumbs={crumbs}
          env="PROD"
          project="anz-cloud-migration"
          theme={t.theme}
          hitlCount={totalHitl}
          onToggleTheme={() => setTweak('theme', t.theme === 'dark' ? 'light' : 'dark')}
        />
        <div className="content">
          {route.screen === 'dashboard' && (
            <Dashboard
              statuses={statuses}
              running={running}
              onNavAgent={onNavAgent}
              onRunPipeline={onRunPipeline}
              onPause={onPause}
              onNavHITL={() => setRoute({ screen: 'hitl' })}
              hitlItems={hitlItems}
            />
          )}
          {route.screen === 'agents' && (
            <AgentsList statuses={statuses} onNavAgent={onNavAgent} />
          )}
          {route.screen === 'agent' && (
            <AgentDetail
              agentId={route.agentId}
              statuses={statuses}
              hitlItems={hitlItems}
              onNavHITL={() => setRoute({ screen: 'hitl' })}
              onNavBack={() => setRoute({ screen: 'agents' })}
            />
          )}
          {route.screen === 'hitl' && (
            <HITLReview hitlItems={hitlItems} onResolve={onResolveHitl} />
          )}
          {route.screen === 'settings' && <Settings />}
          {route.screen === 'reports' && <Reports />}
        </div>
      </main>

      <TweaksPanel>
        <TweakSection label="Appearance">
          <TweakRadio label="Theme" value={t.theme}
            options={['dark', 'light']}
            onChange={v => setTweak('theme', v)} />
          <TweakColor label="Accent" value={t.accent}
            options={Object.keys(ACCENT_HUE)}
            onChange={v => setTweak('accent', v)} />
          <TweakRadio label="Density" value={t.density}
            options={['compact', 'regular', 'comfy']}
            onChange={v => setTweak('density', v)} />
        </TweakSection>
        <TweakSection label="Demo state">
          <TweakSelect label="Pipeline state" value={t.demoMode}
            options={[
              { value: 'completed', label: 'Mid-run · HITL pending' },
              { value: 'fresh',     label: 'Fresh · all idle' },
              { value: 'failed',    label: 'Failed at SMSCA' },
            ]}
            onChange={v => setTweak('demoMode', v)} />
          <TweakButton label="Trigger live run" onClick={onRunPipeline} />
        </TweakSection>
      </TweaksPanel>
    </div>
  );
}

// ── Agents List screen ─────────────────────────────────────────────────────
function AgentsList({ statuses, onNavAgent }) {
  return (
    <div data-screen-label="Agents">
      <div className="flex ai-c jc-sb mb-20">
        <div>
          <h1 className="page-title">Agents</h1>
          <p className="page-sub">4 sequential agents · click into each for steps, logs, metrics and HITL</p>
        </div>
      </div>

      <PipelineDiagram statuses={statuses} onNodeClick={onNavAgent} />

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: 16, marginTop: 24 }}>
        {AGENTS.map(a => {
          const state = AGENT_STATE[a.id];
          const status = statuses[a.id] || 'IDLE';
          return (
            <div key={a.id} className="card" style={{ cursor: 'pointer' }} onClick={() => onNavAgent(a.id)}>
              <div className="flex ai-c jc-sb mb-12" style={{ gap: 16 }}>
                <div className="flex ai-c gap-12" style={{ minWidth: 0 }}>
                  <div style={{
                    width: 44, height: 44, borderRadius: 10,
                    background: 'var(--accent-bg)', color: 'var(--accent-fg)',
                    display: 'grid', placeItems: 'center', flexShrink: 0,
                  }}>
                    <Icon name={a.icon} size={20} strokeWidth={1.5} />
                  </div>
                  <div className="fcol gap-4" style={{ minWidth: 0 }}>
                    <span className="mono text-3" style={{ fontSize: 10.5, fontWeight: 600, letterSpacing: 0.1 }}>
                      AGENT {String(a.num).padStart(2, '0')}
                    </span>
                    <div style={{ fontSize: 15, fontWeight: 600, letterSpacing: '-0.005em' }}>{a.name}</div>
                  </div>
                </div>
                <Chip status={status} />
              </div>
              <div className="text-2" style={{ fontSize: 12.5, marginBottom: 14 }}>{a.long}</div>
              <div className="flex jc-sb" style={{ fontSize: 11.5, color: 'var(--text-3)' }}>
                <span>Last run <RelTime iso={state.lastRun} /> · <span className="mono">{state.duration}</span></span>
                <span>Open detail <Icon name="chevR" size={11} style={{ verticalAlign: 'middle' }} /></span>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

// ── Mount ──────────────────────────────────────────────────────────────────
const root = ReactDOM.createRoot(document.getElementById('root'));
root.render(<App />);
