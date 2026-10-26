import { Camera, Crosshair, MapPin, X } from 'lucide-react';
import type { Finding } from '../geospatial/findings';
import { FindingOperations } from './FindingOperations';
export function FindingDetail({ finding, onClose }: { finding: Finding; onClose: () => void }) {
  return <aside className="detail-panel finding-detail" aria-label={`Details for ${finding.id}`}>
    <div className="detail-head"><div><span className="site-id">{finding.id}</span><h2>{finding.label}</h2></div>
      <button className="icon-button" onClick={onClose} aria-label="Close finding details"><X size={18} /></button></div>
    <div className="detail-status-row"><span className="finding-status">Awaiting inspection</span></div>
    <div className="detail-location-row"><MapPin size={13} /><span>{finding.areas.join(' · ')}</span>
      {finding.position && <code className="coord-chip">{finding.position.lat.toFixed(5)}, {finding.position.lng.toFixed(5)}</code>}</div>
    <section className="detail-section"><span className="section-kicker">What we currently know</span>
      <p>{finding.label} recorded within the surveyed area. Current field conditions have not been confirmed.</p>
      <small className="detail-missing">Captured 19 August 2026</small></section>
    <div className="detail-facts"><div><Camera size={16} /><span>Classification</span><strong>{finding.label}</strong></div>
      <div><Crosshair size={16} /><span>Location</span><strong>{finding.position ? 'Mapped point' : 'Awaiting location review'}</strong></div></div>
    {!finding.position && <p className="quality-note">A ground location is required before this finding appears on the map.</p>}
    {finding.hasRestrictions && <p className="quality-note">Some evidence has image-quality or extent limitations.</p>}
    <details className="detail-section finding-evidence-section"><summary>Evidence &amp; follow-up <span>{finding.evidenceCount} views</span></summary>
      <FindingOperations finding={finding} /></details>
  </aside>;
}
