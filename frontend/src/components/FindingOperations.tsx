import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import type { FormEvent } from 'react';
import type { Finding } from '../geospatial/findings';
import { object } from '../geospatial/findings';

interface Staff { id: string; name: string; role: string }
interface CaseEvent { id: string; revision: number; action: string; actor: string; created_at: string; payload: { note: string; outcome: string | null; breeding_evidence: string; observed_at: string | null; attachment_ids: string[] } }
interface Case { site_id: string; label: string; state: string; revision: number; due_at: string | null; events: CaseEvent[] }
interface FindingDetail { id: string; site_id: string | null; previews: number[] }
const actions: Record<string, Array<[string, string]>> = {
  Potential: [['start_review','Start review']], UnderReview: [['request_verification','Request verification'],['defer','Defer'],['reject','Reject']],
  NeedsVerification: [['assign','Assign inspection']], VerificationAssigned: [['observe','Record inspection'],['assign','Reassign']],
  EvidenceRecorded: [['verify','Accept inspection'],['inconclusive','Mark inconclusive']], Inconclusive: [['assign','Assign another inspection'],['reopen','Reopen review']],
  Verified: [['plan_intervention','Plan intervention'],['monitor','Monitor']], InterventionPlanned: [['start_intervention','Start intervention']],
  InterventionInProgress: [['complete_intervention','Record completion']], InterventionCompleted: [['schedule_followup','Schedule follow-up']],
  FollowUpDue: [['reassess','Record reassessment']], Reassessed: [['monitor','Monitor'],['further_action','Further action needed']],
  NeedsFurtherAction: [['plan_intervention','Plan next intervention']], Monitoring: [['reopen','Reopen review']], LowPriority: [['reopen','Reopen review']], Rejected: [['reopen','Reopen review']],
};
const workerActions = new Set(['observe','start_intervention','complete_intervention','reassess']);
function staffRows(value: unknown): Staff[] {
  if (!Array.isArray(value)) throw new Error('Invalid staff response.');
  return value.map((row: unknown) => {
    if (!object(row) || typeof row.id !== 'string' || typeof row.name !== 'string' || typeof row.role !== 'string') throw new Error('Invalid staff record.');
    return { id: row.id, name: row.name, role: row.role };
  });
}
function parseCase(value: unknown): Case {
  if (!object(value) || typeof value.site_id !== 'string' || typeof value.label !== 'string' || typeof value.state !== 'string'
    || !Object.hasOwn(actions, value.state) || typeof value.revision !== 'number' || !Number.isInteger(value.revision)
    || (value.due_at !== null && typeof value.due_at !== 'string') || !Array.isArray(value.events)) throw new Error('Invalid case response.');
  const events = value.events.map((row: unknown): CaseEvent => {
    if (!object(row) || typeof row.id !== 'string' || typeof row.action !== 'string' || typeof row.actor !== 'string'
      || typeof row.revision !== 'number' || typeof row.created_at !== 'string' || !object(row.payload)
      || typeof row.payload.note !== 'string' || (row.payload.outcome !== null && typeof row.payload.outcome !== 'string')
      || typeof row.payload.breeding_evidence !== 'string' || (row.payload.observed_at !== null && typeof row.payload.observed_at !== 'string')
      || !Array.isArray(row.payload.attachment_ids) || !row.payload.attachment_ids.every(id => typeof id === 'string')) throw new Error('Invalid case history.');
    return { id: row.id, action: row.action, actor: row.actor, revision: row.revision, created_at: row.created_at,
      payload: { note: row.payload.note, outcome: row.payload.outcome, breeding_evidence: row.payload.breeding_evidence, observed_at: row.payload.observed_at, attachment_ids: row.payload.attachment_ids } };
  });
  return { site_id: value.site_id, label: value.label, state: value.state, revision: value.revision, due_at: value.due_at, events };
}

export function FindingOperations({ finding }: { finding: Finding }) {
  const [entry, setEntry] = useState('');
  const [token, setToken] = useState('');
  const [user, setUser] = useState<Staff | null>(null);
  const [detail, setDetail] = useState<FindingDetail | null>(null);
  const [record, setRecord] = useState<Case | null>(null);
  const [staff, setStaff] = useState<Staff[]>([]);
  const [nearby, setNearby] = useState<Array<{ id: string; label: string }>>([]);
  const [previews, setPreviews] = useState<string[]>([]);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const [action, setAction] = useState('');
  const [newToken, setNewToken] = useState('');
  const [queue, setQueue] = useState<Array<{ finding_id: string; label: string; state: string; due_at: string | null }>>([]);
  const [attachmentPreview, setAttachmentPreview] = useState('');
  useEffect(() => () => { if (attachmentPreview) URL.revokeObjectURL(attachmentPreview); }, [attachmentPreview]);

  async function request(path: string, init?: RequestInit): Promise<unknown> {
    const response = await fetch(`/api/aerial${path}`, { ...init, cache: 'no-store', headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}`, ...init?.headers } });
    if (!response.ok) {
      const message: unknown = await response.json().catch(() => null);
      throw new Error(object(message) && typeof message.detail === 'string' ? message.detail : `Request failed (${response.status}). Check the server connection.`);
    }
    return response.status === 204 ? null : response.json();
  }
  useEffect(() => {
    if (!token) return;
    const controller = new AbortController();
    const urls: string[] = [];
    setBusy(true); setError(''); setDetail(null); setRecord(null); setPreviews([]);
    async function load() {
      try {
        const response = await fetch('/api/aerial/session', { signal: controller.signal, headers: { Authorization: `Bearer ${token}` }, cache: 'no-store' });
        if (!response.ok) throw new Error('Unable to connect. Check your access token and server connection.');
        const session: unknown = await response.json();
        const current = staffRows([session])[0];
        const pending = await request('/cases', { signal: controller.signal });
        if (!Array.isArray(pending) || !pending.every((r: unknown) => object(r) && typeof r.finding_id === 'string' && typeof r.label === 'string' && typeof r.state === 'string' && (r.due_at === null || typeof r.due_at === 'string'))) throw new Error('Invalid work queue.');
        if (controller.signal.aborted) return;
        setUser(current); setQueue(pending);
        const value = await request(`/findings/${finding.id}`, { signal: controller.signal });
        if (!object(value) || value.id !== finding.id || (value.site_id !== null && typeof value.site_id !== 'string')
          || !Array.isArray(value.previews) || !value.previews.every(n => typeof n === 'number' && Number.isInteger(n) && n >= 0)) throw new Error('Invalid evidence response.');
        const next: FindingDetail = { id: finding.id, site_id: value.site_id, previews: value.previews };
        const nextCase = next.site_id ? parseCase(await request(`/cases/${next.site_id}`, { signal: controller.signal })) : null;
        const nextStaff = current.role !== 'field_worker' ? staffRows(await request('/staff', { signal: controller.signal })) : [];
        const locations = current.role !== 'field_worker' && finding.position && !next.site_id ? await request(`/nearby?latitude=${finding.position.lat}&longitude=${finding.position.lng}`, { signal: controller.signal }) : [];
        if (!Array.isArray(locations) || !locations.every((r: unknown) => object(r) && typeof r.id === 'string' && typeof r.label === 'string')) throw new Error('Invalid nearby sites response.');
        for (const index of next.previews) {
          const image = await fetch(`/api/aerial/findings/${finding.id}/previews/${index}`, { signal: controller.signal, headers: { Authorization: `Bearer ${token}` }, cache: 'no-store' });
          if (!image.ok) throw new Error('An evidence image is unavailable.');
          urls.push(URL.createObjectURL(await image.blob()));
        }
        if (controller.signal.aborted) return;
        setUser(current); setDetail(next); setRecord(nextCase); setStaff(nextStaff); setNearby(locations); setPreviews([...urls]); setAction('');
      } catch (failure) {
        if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : 'Unable to load records.');
      } finally { if (!controller.signal.aborted) setBusy(false); }
    }
    void load();
    return () => { controller.abort(); urls.forEach(url => URL.revokeObjectURL(url)); };
    // request uses the current in-memory token; all load dependencies are explicit.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token, finding.id, refresh]);

  async function mutate(work: () => Promise<void>) {
    setBusy(true); setError('');
    try { await work(); setRefresh(r => r + 1); }
    catch (failure) { setError(failure instanceof Error ? failure.message : 'Unable to save.'); }
    finally { setBusy(false); }
  }
  function link(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const data = new FormData(event.currentTarget);
    void mutate(async () => { await request(`/findings/${finding.id}/site`, { method:'POST', body:JSON.stringify({ site_id:data.get('site') || null, reason:data.get('reason') }) }); });
  }
  function saveEvent(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (!record) return;
    const form = event.currentTarget; const data = new FormData(form);
    const date = (name: string) => data.get(name) ? new Date(String(data.get(name))).toISOString() : null;
    const payload = { id:crypto.randomUUID(), revision:record.revision, action, note:data.get('note'), assignee_id:data.get('assignee') || null,
      due_at:date('due'), observed_at:date('observed'), outcome:data.get('outcome') || null, breeding_evidence:data.get('breeding') || 'unknown', baseline_event_id:data.get('baseline') || null, attachment_ids: [] as string[] };
    void mutate(async () => {
      const file = data.get('image');
      if (file instanceof File && file.size) {
        const upload = await request(`/cases/${record.site_id}/attachments`, {method:'POST',body:file,headers:{'Content-Type':file.type}});
        if (!object(upload) || typeof upload.id !== 'string') throw new Error('Invalid attachment response');
        payload.attachment_ids.push(upload.id);
      }
      await request(`/cases/${record.site_id}/events`, { method:'POST',body:JSON.stringify(payload) }); form.reset();
    });
  }
  const assignment = ['assign','plan_intervention','schedule_followup'].includes(action);
  const observation = ['observe','reassess'].includes(action);
  return <div className="finding-operations">
    <h3>Evidence &amp; follow-up</h3>
    {!token ? <form onSubmit={event => { event.preventDefault(); setToken(entry.trim()); setEntry(''); }}>
      <label>Access token<input type="password" autoComplete="off" value={entry} onChange={event => setEntry(event.target.value)} required /></label>
      <button className="primary-button" disabled={!entry.trim()}>Connect</button>
    </form> : <div><button className="secondary-button" onClick={() => { setToken(''); setUser(null); setDetail(null); setRecord(null); setPreviews([]); setNewToken(''); setError(''); setQueue([]); setAttachmentPreview(''); }}>Disconnect</button>{' '}
      <button className="secondary-button" disabled={busy} onClick={() => setRefresh(r => r + 1)}>Refresh records</button>{user && <p>{user.name} · {user.role.replace('_',' ')}</p>}</div>}
    {busy && <p role="status">Loading or saving records…</p>}{error && <p role="alert">{error}</p>}
    {!token && <p>Connect to open evidence and work with site records.</p>}
    {!!queue.length && <details><summary>Work queue ({queue.length})</summary><ul>{queue.map(item => <li key={item.finding_id}><Link to={`/findings?finding=${item.finding_id}`}>{item.label}</Link> · {item.state}{item.due_at && <> · Due {new Date(item.due_at).toLocaleString()}{Date.parse(item.due_at) < Date.now() ? ' · Overdue' : ''}</>}</li>)}</ul></details>}
    {detail && <><p>{detail.previews.length} evidence views</p><div className="finding-evidence">{previews.map((url,index) => <a href={url} target="_blank" rel="noreferrer" key={url}><img src={url} alt={`${finding.label}, evidence view ${index + 1}`} /></a>)}</div></>}
    {detail && !record && finding.position && user?.role !== 'field_worker' && <form onSubmit={link}>
      <label>Site<select name="site"><option value="">Create a new potential site</option>{nearby.map(s => <option key={s.id} value={s.id}>{s.label}</option>)}</select></label>
      <label>Linking reason<input name="reason" required minLength={3} maxLength={2000} /></label><button className="primary-button" disabled={busy}>Save site link</button>
    </form>}
    {record && <><h3>{record.label}</h3><p><strong>{record.state.replace(/([a-z])([A-Z])/g,'$1 $2')}</strong> · Revision {record.revision}</p>
      {record.due_at && <p>Due {new Date(record.due_at).toLocaleString()}{Date.parse(record.due_at) < Date.now() ? ' · Overdue' : ''}</p>}
      <form onSubmit={saveEvent}><label>Next action<select required value={action} onChange={e => setAction(e.target.value)}><option value="">Choose an action</option>{actions[record.state].filter(([id]) => user?.role !== 'field_worker' || workerActions.has(id)).map(([id,label]) => <option key={id} value={id}>{label}</option>)}</select></label>
        {assignment && <><label>Assignee<select name="assignee" required><option value="">Choose staff member</option>{staff.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}</select></label><label>Due date<input name="due" type="datetime-local" required /></label></>}
        {observation && <><label>Observed at<input name="observed" type="datetime-local" required /></label><label>Inspection outcome<select name="outcome" required><option value="">Choose outcome</option><option value="present">Condition present</option><option value="absent">Condition absent</option><option value="inaccessible">Inaccessible</option><option value="inconclusive">Inconclusive</option></select></label><label>Breeding evidence<select name="breeding"><option value="unknown">Unknown / not assessed</option><option value="observed">Observed</option><option value="not_observed">Not observed</option></select></label></>}
        {action === 'reassess' && <label>Baseline observation<select name="baseline" required><option value="">Choose baseline</option>{record.events.filter(e => ['observe','reassess'].includes(e.action)).map(e => <option key={e.id} value={e.id}>Revision {e.revision} · {e.payload.observed_at}</option>)}</select></label>}
        {action && <><label>Findings / reason<textarea name="note" required minLength={3} maxLength={5000} /></label><label>Supporting image (optional)<input name="image" type="file" accept="image/jpeg,image/png" /></label><button className="primary-button" disabled={busy}>Save action</button></>}
      </form><h4>Case history</h4><ol className="finding-history">{record.events.map(event => <li key={event.id}><strong>{event.action.replaceAll('_',' ')}</strong> · {new Date(event.created_at).toLocaleString()}<p>{event.payload.note}</p>{event.payload.outcome && <p>Outcome: {event.payload.outcome} · Breeding evidence: {event.payload.breeding_evidence.replaceAll('_',' ')}</p>}<small>Recorded by {event.actor}</small>{event.payload.attachment_ids.map((id,index) => <button key={id} onClick={() => { void mutate(async () => { const response = await fetch(`/api/aerial/cases/${record.site_id}/attachments/${id}`,{headers:{Authorization:`Bearer ${token}`},cache:'no-store'}); if (!response.ok) throw new Error('Attachment unavailable'); setAttachmentPreview(URL.createObjectURL(await response.blob())); }); }}>Open attachment {index + 1}</button>)}</li>)}</ol>{attachmentPreview && <div className="finding-evidence"><img src={attachmentPreview} alt="Inspection attachment" /><button onClick={() => setAttachmentPreview('')}>Close attachment</button></div>}</>}
    {user?.role === 'operator' && <details><summary>Staff access</summary><form onSubmit={event => { event.preventDefault(); const data = new FormData(event.currentTarget); void mutate(async () => { const value = await request('/staff',{method:'POST',body:JSON.stringify({name:data.get('name'),role:data.get('role')})}); if (!object(value) || typeof value.token !== 'string') throw new Error('Invalid staff response'); setNewToken(value.token); }); }}>
      <label>Staff name<input name="name" required maxLength={200} /></label><label>Role<select name="role"><option value="field_worker">Field worker</option><option value="officer">Officer</option></select></label><button disabled={busy}>Create staff access</button></form>
      {newToken && <label>New access token — save it now<input type="password" readOnly value={newToken} onFocus={e => e.target.select()} /><button onClick={() => setNewToken('')}>Clear token</button></label>}
      {staff.map(s => <p key={s.id}>{s.name} · {s.role}{' '}<button disabled={busy} onClick={() => { void mutate(async () => { await request(`/staff/${s.id}`,{method:'DELETE'}); }); }}>Revoke access</button></p>)}
    </details>}
  </div>;
}
