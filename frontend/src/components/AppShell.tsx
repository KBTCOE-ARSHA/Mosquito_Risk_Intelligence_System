import { useState, type ReactNode } from 'react';
import { Link, NavLink, useLocation } from 'react-router-dom';
import { Menu, ShieldCheck, X } from 'lucide-react';
import '../styles-overview.css';

const items = [ ['/', 'Overview'], ['/sites', 'Sites & Map'], ['/lunchbox', 'LunchBox'], ['/assistant', 'ARSHA Assistant'], ['/staff-review', 'Staff review'] ];
export function AppShell({ children }: { children: ReactNode }) {
  const location = useLocation();
  const [menuPath, setMenuPath] = useState<string | null>(null);
  const open = menuPath === location.pathname;
  return <div className={`app-shell horizontal-shell${location.pathname === '/assistant' ? ' app-shell-assistant' : ''}`}>
    <a className="skip-link" href="#main-content">Skip to content</a>
    <header className="workspace-header">
      <Link className="workspace-brand" to="/" aria-label="Mosquito Risk Intelligence home"><span className="brand-mark"><ShieldCheck size={23} /></span><span><strong>Mosquito Risk</strong><small>Intelligence</small></span></Link>
      <button className="navigation-toggle" aria-expanded={open} aria-controls="workspace-navigation" onClick={() => setMenuPath(open ? null : location.pathname)}>{open ? <X size={20} /> : <Menu size={20} />}{open ? 'Close menu' : 'Menu'}</button>
      <nav id="workspace-navigation" className={`workspace-navigation${open ? ' is-open' : ''}`} aria-label="Primary navigation" onKeyDown={event => { if (event.key === 'Escape') { setMenuPath(null); document.querySelector<HTMLButtonElement>('.navigation-toggle')?.focus(); } }}>
        {items.map(([to, label]) => <NavLink key={to} to={to} end={to === '/'} onClick={() => setMenuPath(null)}>{label}</NavLink>)}
      </nav>
    </header>
    <div className="main-column"><main id="main-content" tabIndex={-1} className="page-area">{children}</main></div>
  </div>;
}
