// src/Sidebar.jsx

function Sidebar({ current, onNav, collapsed, onToggleCollapse, hitlCount }) {
  const items = [
    { id: 'dashboard', label: 'Dashboard',     icon: 'dashboard' },
    { id: 'agents',    label: 'Agents',        icon: 'agents'    },
    { id: 'hitl',      label: 'HITL Review',   icon: 'review', badge: hitlCount },
    { id: 'reports',   label: 'Reports',       icon: 'reports'   },
    { id: 'settings',  label: 'Settings',      icon: 'settings'  },
  ];
  return (
    <aside className="sidebar">
      <button className="collapse-btn" onClick={onToggleCollapse} aria-label="Collapse sidebar">
        <Icon name={collapsed ? 'chevR' : 'chevL'} size={10} />
      </button>

      <div className="sidebar-brand">
        <div className="brand-mark">Φ</div>
        <div className="fcol" style={{ minWidth: 0 }}>
          <div className="brand-name">PHI Platform</div>
          <div className="brand-sub">Agentic Data v2.4</div>
        </div>
      </div>

      <div className="nav-section-label">Workspace</div>
      {items.slice(0, 2).map(it => (
        <div key={it.id} className="nav-item" data-active={current === it.id ? '1' : '0'}
             onClick={() => onNav(it.id)}>
          <Icon name={it.icon} size={17} />
          <span>{it.label}</span>
        </div>
      ))}

      <div className="nav-section-label">Operations</div>
      {items.slice(2, 4).map(it => (
        <div key={it.id} className="nav-item" data-active={current === it.id ? '1' : '0'}
             onClick={() => onNav(it.id)}>
          <Icon name={it.icon} size={17} />
          <span>{it.label}</span>
          {it.badge ? <span className="nav-badge">{it.badge}</span> : null}
        </div>
      ))}

      <div className="nav-section-label">Admin</div>
      <div className="nav-item" data-active={current === 'settings' ? '1' : '0'}
           onClick={() => onNav('settings')}>
        <Icon name="settings" size={17} />
        <span>Settings</span>
      </div>

      <div className="sidebar-footer">
        <div className="hipaa-dot" />
        <div className="fcol" style={{ minWidth: 0, lineHeight: 1.3 }}>
          <span style={{ fontWeight: 600, color: 'var(--text-1)', fontSize: 11 }}>HIPAA Compliant</span>
          <span style={{ fontSize: 10.5 }}>Encrypted environment</span>
        </div>
      </div>
    </aside>
  );
}

Object.assign(window, { Sidebar });
