import { ArrowDown, ArrowRight, ClipboardCheck, Layers, Map, MessageSquare, RadioTower, ScanLine } from 'lucide-react';
import { Link } from 'react-router-dom';

const workspaces = [
  {
    number: '01', category: 'Aerial intelligence', title: 'Explore the environment',
    description: 'See survey imagery, environmental findings and ward boundaries in their geographic context.',
    detail: 'Completed surveys remain available as evidence for future review.',
    action: 'Open Sites & Map', to: '/sites', Icon: Map, tone: 'aerial', access: 'Map & survey evidence',
  },
  {
    number: '02', category: 'Ground intelligence', title: 'Look closer on the ground',
    description: 'Access LunchBox devices, deployments and trap observations through the private pilot.',
    detail: 'Operator sign-in required. Simulated and unreviewed records are labelled.',
    action: 'Open LunchBox', to: '/lunchbox', Icon: RadioTower, tone: 'ground', access: 'Private pilot',
  },
  {
    number: '03', category: 'Knowledge & guidance', title: 'Ask ARSHA',
    description: 'Explore questions about mosquitoes, prevention and surveillance with the knowledge assistant.',
    detail: 'Check supporting sources and verify important guidance.',
    action: 'Open Assistant', to: '/assistant', Icon: MessageSquare, tone: 'guidance', access: 'Public guidance',
  },
  {
    number: '04', category: 'Citizen report review', title: 'Bring reports into view',
    description: 'Review citizen reports and hotspot candidates in the staff workspace.',
    detail: 'Staff access required. Report review has its own workflow.',
    action: 'Open staff review', to: '/staff-review', Icon: ClipboardCheck, tone: 'review', access: 'Staff access',
  },
];

export function OverviewPage() {
  return (
    <div className="system-home">
      <section className="system-hero" aria-labelledby="system-heading">
        <div className="system-hero-copy">
          <span className="system-eyebrow">Mosquito Risk Intelligence · Nashik</span>
          <h1 id="system-heading">Understand the evidence.<br /><em>Guide the response.</em></h1>
          <p>A mosquito surveillance system bringing aerial evidence, ground observations and community reports toward informed field action.</p>
          <a className="system-primary" href="#workspaces">Choose a workspace <ArrowDown size={18} aria-hidden="true" /></a>
        </div>
        <div className="system-evidence" aria-label="Evidence sources informing human review">
          <span className="system-eyebrow">Different perspectives. A shared purpose.</span>
          <div className="system-source"><ScanLine size={22} aria-hidden="true" /><div><strong>From the air</strong><span>Surveys & environmental features</span></div></div>
          <div className="system-source"><RadioTower size={22} aria-hidden="true" /><div><strong>On the ground</strong><span>Traps & field observations</span></div></div>
          <div className="system-source"><MessageSquare size={22} aria-hidden="true" /><div><strong>From the community</strong><span>Reports & local knowledge</span></div></div>
          <div className="system-evidence-footer"><Layers size={20} aria-hidden="true" /><span>Evidence gains meaning through human review.</span></div>
        </div>
      </section>

      <section id="workspaces" className="system-workspaces" aria-labelledby="workspaces-heading">
        <div className="system-section-heading"><div><span className="system-eyebrow">Start here</span><h2 id="workspaces-heading">Where would you like to work?</h2></div><p>Choose the evidence or task you want to explore.</p></div>
        <div className="system-workspace-grid">
          {workspaces.map(({ number, category, title, description, detail, action, to, Icon, tone, access }) => (
            <article key={to} className={`system-workspace ${tone}`}>
              <div className="system-card-top"><span className="system-card-icon"><Icon size={25} aria-hidden="true" /></span><span className="system-access">{access}</span></div>
              <p className="system-category"><span>{number}</span> {category}</p>
              <h3>{title}</h3><p className="system-description">{description}</p><p className="system-detail">{detail}</p>
              <Link to={to}>{action}<ArrowRight size={18} aria-hidden="true" /></Link>
            </article>
          ))}
        </div>
      </section>

      <section className="system-purpose" aria-labelledby="purpose-heading">
        <div><span className="system-eyebrow">The bigger picture</span><h2 id="purpose-heading">From observation to follow-up.</h2><p>The aim is to follow a location over time: collect evidence, verify what is there, record a response and return to assess change.</p><span className="system-development">Field verification & response workflow · In development</span></div>
        <ol className="system-steps">
          <li><span>1</span><div><strong>Observe</strong><p>Gather surveys, trap observations and reports.</p></div></li>
          <li><span>2</span><div><strong>Verify</strong><p>Review the evidence and investigate conditions in the field.</p></div></li>
          <li><span>3</span><div><strong>Respond</strong><p>Assign appropriate action and record what was done.</p></div></li>
          <li><span>4</span><div><strong>Follow up</strong><p>Revisit the location and compare new evidence.</p></div></li>
        </ol>
      </section>
      <footer className="system-note"><strong>Every source has a role.</strong> Environmental imagery, mosquito observations and human verification answer different questions. Their evidence needs to be reviewed before drawing conclusions about breeding or disease risk.</footer>
    </div>
  );
}
