// src/Header.jsx

function Header({ crumbs, env, project, onToggleTheme, theme, hitlCount }) {
  return (
    <header className="header">
      <div className="crumbs">
        {crumbs.map((c, i) => (
          <React.Fragment key={i}>
            {i > 0 && <span className="sep"><Icon name="chevR" size={11} /></span>}
            <span className={i === crumbs.length - 1 ? 'cur' : ''}>{c}</span>
          </React.Fragment>
        ))}
      </div>

      <div className="header-right">
        <span className="env-tag" data-env={env}>
          <span style={{ width: 6, height: 6, borderRadius: '50%', background: 'currentColor' }} />
          {env}
        </span>
        <div className="project-tag">
          <Icon name="cloud" size={13} />
          <span>{project}</span>
        </div>
        <button className="icon-btn" onClick={onToggleTheme} title={theme === 'dark' ? 'Switch to light' : 'Switch to dark'}>
          {theme === 'dark'
            ? <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round"><circle cx="12" cy="12" r="4"/><line x1="12" y1="2" x2="12" y2="4"/><line x1="12" y1="20" x2="12" y2="22"/><line x1="4.93" y1="4.93" x2="6.34" y2="6.34"/><line x1="17.66" y1="17.66" x2="19.07" y2="19.07"/><line x1="2" y1="12" x2="4" y2="12"/><line x1="20" y1="12" x2="22" y2="12"/><line x1="4.93" y1="19.07" x2="6.34" y2="17.66"/><line x1="17.66" y1="6.34" x2="19.07" y2="4.93"/></svg>
            : <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>}
        </button>
        <button className="icon-btn">
          <Icon name="search" size={16} />
        </button>
        <button className="icon-btn">
          <Icon name="bell" size={16} />
          {hitlCount > 0 && <span className="dot" />}
        </button>
        <div className="avatar" title="Priya Rao · Data Engineering Lead">PR</div>
      </div>
    </header>
  );
}

Object.assign(window, { Header });
