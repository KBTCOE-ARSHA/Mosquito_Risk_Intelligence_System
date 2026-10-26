import type { ReactNode } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import { Activity, ClipboardCheck, FileBarChart, Map, MessageSquare, RadioTower, Settings, ShieldCheck } from 'lucide-react';

const primaryItems = [
  { to: '/', label: 'Overview', icon: Activity },
  { to: '/sites', label: 'Sites & Map', icon: Map },
  { to: '/lunchbox', label: 'KBTCOE · LunchBox', icon: RadioTower },
  { to: '/assistant', label: 'ARSHA Assistant', icon: MessageSquare },
];

const plannedItems = [
  { label: 'Surveys', icon: RadioTower },
  { label: 'Field Operations', icon: ClipboardCheck },
  { label: 'Reports', icon: FileBarChart },
  { label: 'Administration', icon: Settings },
];

export function AppShell({ children }: { children: ReactNode }) {
  const location = useLocation();
  const isLunchBox = location.pathname === '/lunchbox';
  const isMap = location.pathname === '/sites';
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand-block">
          <div className="brand-mark"><ShieldCheck size={21} /></div>
          <div>
            <strong>Mosquito Risk</strong>
            <span>Intelligence</span>
          </div>
        </div>

        <nav className="nav-stack" aria-label="Primary navigation">
          <p className="nav-label">Workspace</p>
          {primaryItems.map(({ to, label, icon: Icon }) => (
            <NavLink key={to} to={to} end={to === '/'} className={({ isActive }: { isActive: boolean }) => `nav-item ${isActive ? 'active' : ''}`}>
              <Icon size={18} />
              <span>{label}</span>
            </NavLink>
          ))}
          {/* Backend-served staff review console (full page, its own backend-verified login). */}
          <a href="/dashboard" className="nav-item">
            <ClipboardCheck size={18} />
            <span>Staff review</span>
          </a>
          <p className="nav-label planned-label">Planned</p>
          {plannedItems.map(({ label, icon: Icon }) => (
            <div key={label} className="nav-item planned" aria-disabled="true">
              <Icon size={18} />
              <span>{label}</span>
              <em>soon</em>
            </div>
          ))}
        </nav>

        <div className="sidebar-foot">
          <span className="demo-dot" />
          <div>
            <strong>{isLunchBox ? 'KBTCOE private pilot' : isMap ? 'Surveillance workspace' : 'Demo workspace'}</strong>
            <span>{isLunchBox ? 'Ground review pending' : isMap ? 'Survey findings & site records' : 'Seed data · not live NMC data'}</span>
          </div>
        </div>
      </aside>

      <div className="main-column">
        <header className="topbar">
          <div>
            <span className="eyebrow">Pilot operations</span>
            <strong>{isLunchBox ? 'KBTCOE · LunchBox observations' : 'Surveillance Operations Dashboard'}</strong>
          </div>
          <div className="user-chip" aria-label={isLunchBox ? 'Private pilot access' : isMap ? 'Map workspace' : 'Current demo user'}>
            <span>VD</span>
            <div>
              <strong>{isLunchBox ? 'Private pilot' : isMap ? 'Workspace' : 'Demo Coordinator'}</strong>
              <small>{isLunchBox ? 'Operator access' : isMap ? 'Survey review' : 'Health Officer role'}</small>
            </div>
          </div>
        </header>
        <main className="page-area">{children}</main>
      </div>
    </div>
  );
}
