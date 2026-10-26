"""Private aerial evidence and versioned operational cases.

The case owns operational state; legacy sites.status remains the intake status.
No annotation provenance or acquisition method is returned in product responses.
"""
import hashlib
import json
import os
from pathlib import Path
import secrets
import warnings
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, field_validator
from psycopg.types.json import Jsonb
from PIL import Image, UnidentifiedImageError


class Input(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)


class LinkInput(Input):
    site_id: UUID | None = None
    reason: str = Field(min_length=3, max_length=2000)


class StaffInput(Input):
    name: str = Field(min_length=1, max_length=200)
    role: Literal['officer', 'field_worker']


class EventInput(Input):
    id: UUID
    revision: int = Field(ge=0)
    action: Literal['start_review','request_verification','defer','reject','assign','observe','verify',
                    'inconclusive','plan_intervention','start_intervention','complete_intervention',
                    'schedule_followup','reassess','monitor','further_action','reopen']
    note: str = Field(min_length=3, max_length=5000)
    assignee_id: UUID | None = None
    due_at: datetime | None = None
    observed_at: datetime | None = None
    outcome: Literal['present','absent','inaccessible','inconclusive'] | None = None
    breeding_evidence: Literal['unknown','observed','not_observed'] = 'unknown'
    baseline_event_id: UUID | None = None
    attachment_ids: list[UUID] = Field(default_factory=list, max_length=10)

    @field_validator('due_at','observed_at')
    @classmethod
    def timezone(cls, value):
        if value is not None and value.utcoffset() is None:
            raise ValueError('Timestamp must include a timezone')
        return value


TRANSITIONS = {
    'start_review': ({'Potential'}, 'UnderReview'),
    'request_verification': ({'UnderReview'}, 'NeedsVerification'),
    'defer': ({'UnderReview'}, 'LowPriority'), 'reject': ({'UnderReview'}, 'Rejected'),
    'assign': ({'NeedsVerification','Inconclusive','VerificationAssigned'}, 'VerificationAssigned'),
    'observe': ({'VerificationAssigned'}, 'EvidenceRecorded'),
    'verify': ({'EvidenceRecorded'}, 'Verified'), 'inconclusive': ({'EvidenceRecorded'}, 'Inconclusive'),
    'plan_intervention': ({'Verified','NeedsFurtherAction'}, 'InterventionPlanned'),
    'start_intervention': ({'InterventionPlanned'}, 'InterventionInProgress'),
    'complete_intervention': ({'InterventionInProgress'}, 'InterventionCompleted'),
    'schedule_followup': ({'InterventionCompleted'}, 'FollowUpDue'),
    'reassess': ({'FollowUpDue'}, 'Reassessed'),
    'monitor': ({'Reassessed','Verified'}, 'Monitoring'),
    'further_action': ({'Reassessed'}, 'NeedsFurtherAction'),
    'reopen': ({'LowPriority','Rejected','Monitoring','Inconclusive'}, 'UnderReview'),
}
WORKER_ACTIONS = {'observe','start_intervention','complete_intervention','reassess'}


def validate_transition(state, event, actor, assignee_id):
    allowed, target = TRANSITIONS[event.action]
    if state not in allowed:
        raise HTTPException(409, 'This action is not available in the current state.')
    if actor['role'] == 'field_worker' and (event.action not in WORKER_ACTIONS or str(assignee_id) != actor['id']):
        raise HTTPException(403, 'Only the assigned worker can record this action.')
    if event.action in {'assign','plan_intervention','schedule_followup'} and (event.assignee_id is None or event.due_at is None):
        raise HTTPException(422, 'Assignee and due date are required.')
    if event.action in {'observe','reassess'} and (event.observed_at is None or event.outcome is None):
        raise HTTPException(422, 'Observation time and outcome are required.')
    if event.observed_at is not None and event.observed_at > datetime.now(event.observed_at.tzinfo):
        raise HTTPException(422, 'Observation time cannot be in the future.')
    if event.action == 'reassess' and event.baseline_event_id is None:
        raise HTTPException(422, 'Select a baseline observation for reassessment.')
    if event.outcome in {'inaccessible','inconclusive'} and event.breeding_evidence != 'unknown':
        raise HTTPException(422, 'An inaccessible or inconclusive inspection cannot assert breeding evidence.')
    return target


def create_router(connect):
    router = APIRouter(prefix='/aerial', tags=['Aerial findings'])
    bearer = HTTPBearer(auto_error=False)
    package_root = Path(os.environ.get('AERIAL_PACKAGE_ROOT', '/aerial-package')).resolve()
    evidence_root = Path(os.environ['EVIDENCE_ROOT']).resolve()

    def actor(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
        if credentials is None:
            raise HTTPException(401, 'Access token required')
        if secrets.compare_digest(credentials.credentials, os.environ['OPERATOR_TOKEN']):
            return {'id': 'pilot-operator', 'name': 'Pilot operator', 'role': 'operator'}
        token_hash = hashlib.sha256(credentials.credentials.encode()).hexdigest()
        with connect() as conn:
            staff = conn.execute('SELECT id,name,role FROM aerial_staff WHERE token_hash=%s AND revoked_at IS NULL', (token_hash,)).fetchone()
        if not staff:
            raise HTTPException(401, 'Access denied')
        return {**staff, 'id': str(staff['id'])}

    def officer(user):
        if user['role'] not in {'operator','officer'}:
            raise HTTPException(403, 'Officer access required')

    def accessible(conn, site_id, user, lock=False):
        case = conn.execute('SELECT c.*,s.label FROM aerial_cases c JOIN sites s ON s.id=c.site_id WHERE c.site_id=%s' + (' FOR UPDATE OF c' if lock else ''), (site_id,)).fetchone()
        if not case:
            raise HTTPException(404, 'Case not found')
        if user['role'] == 'field_worker' and str(case['assignee_id']) != user['id']:
            raise HTTPException(403, 'This case is not assigned to you')
        return case

    @router.get('/session')
    def session(user=Depends(actor)):
        return user

    @router.get('/staff')
    def staff_list(user=Depends(actor)):
        officer(user)
        with connect() as conn:
            return conn.execute('SELECT id,name,role FROM aerial_staff WHERE revoked_at IS NULL ORDER BY name').fetchall()

    @router.post('/staff', status_code=201)
    def create_staff(body: StaffInput, user=Depends(actor)):
        if user['role'] != 'operator':
            raise HTTPException(403, 'Operator access required')
        token = secrets.token_urlsafe(36)
        with connect() as conn:
            record = conn.execute('INSERT INTO aerial_staff(id,name,role,token_hash) VALUES (%s,%s,%s,%s) RETURNING id,name,role',
                (uuid4(), body.name, body.role, hashlib.sha256(token.encode()).hexdigest())).fetchone()
        return {**record, 'token': token}

    @router.delete('/staff/{staff_id}', status_code=204)
    def revoke_staff(staff_id: UUID, user=Depends(actor)):
        if user['role'] != 'operator':
            raise HTTPException(403, 'Operator access required')
        with connect() as conn:
            conn.execute('UPDATE aerial_staff SET revoked_at=now() WHERE id=%s', (staff_id,))

    @router.get('/cases')
    def cases(user=Depends(actor)):
        with connect() as conn:
            return conn.execute('SELECT c.*,s.label,(SELECT min(f.id) FROM aerial_findings f WHERE f.site_id=c.site_id) AS finding_id FROM aerial_cases c JOIN sites s ON s.id=c.site_id '
                'WHERE (%s OR c.assignee_id=%s) ORDER BY c.due_at NULLS LAST,c.updated_at DESC',
                (user['role'] != 'field_worker', None if user['role'] != 'field_worker' else user['id'])).fetchall()

    @router.get('/findings/{finding_id}')
    def finding(finding_id: str, user=Depends(actor)):
        with connect() as conn:
            row = conn.execute('SELECT * FROM aerial_findings WHERE id=%s', (finding_id,)).fetchone()
            if not row:
                raise HTTPException(404, 'Finding has not been imported on this server')
            if user['role'] == 'field_worker':
                if row['site_id'] is None:
                    raise HTTPException(403, 'Finding is not assigned to you')
                accessible(conn, row['site_id'], user)
            return {'id': row['id'], 'site_id': row['site_id'], 'previews': list(range(len(row['provenance']['previews'])))}

    @router.get('/findings/{finding_id}/previews/{index}')
    def preview(finding_id: str, index: int, user=Depends(actor)):
        finding(finding_id, user)
        with connect() as conn:
            row = conn.execute('SELECT provenance FROM aerial_findings WHERE id=%s', (finding_id,)).fetchone()
        previews = row['provenance']['previews']
        if not 0 <= index < len(previews):
            raise HTTPException(404, 'Evidence view not found')
        entry = previews[index]
        path = (package_root / entry['file']).resolve()
        if not path.is_relative_to(package_root) or not path.is_file():
            raise HTTPException(503, 'Evidence file unavailable')
        if hashlib.sha256(path.read_bytes()).hexdigest() != entry['sha256']:
            raise HTTPException(503, 'Evidence integrity check failed')
        return FileResponse(path, media_type='image/jpeg', headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})

    @router.get('/nearby')
    def nearby(latitude: float = Query(ge=-90,le=90), longitude: float = Query(ge=-180,le=180), user=Depends(actor)):
        officer(user)
        with connect() as conn:
            return conn.execute('SELECT id,label FROM sites WHERE NOT is_test AND ST_DWithin(location, '
                'ST_SetSRID(ST_MakePoint(%s,%s),4326)::geography,30) ORDER BY label LIMIT 50', (longitude,latitude)).fetchall()

    @router.post('/findings/{finding_id}/site')
    def link_site(finding_id: str, body: LinkInput, user=Depends(actor)):
        officer(user)
        with connect() as conn:
            row = conn.execute('SELECT * FROM aerial_findings WHERE id=%s FOR UPDATE', (finding_id,)).fetchone()
            if not row:
                raise HTTPException(404, 'Finding not imported')
            if row['site_id']:
                if body.site_id and body.site_id != row['site_id']:
                    raise HTTPException(409, 'Finding already linked to a different site')
                return {'site_id': row['site_id']}
            position = row['catalog']['position']
            if position is None:
                raise HTTPException(409, 'Location review required before site linkage')
            site_id = body.site_id or uuid4()
            if body.site_id:
                if not conn.execute('SELECT id FROM sites WHERE id=%s AND NOT is_test', (site_id,)).fetchone():
                    raise HTTPException(404, 'Real site not found')
            else:
                conn.execute('INSERT INTO sites(id,label,location) VALUES (%s,%s,ST_SetSRID(ST_MakePoint(%s,%s),4326)::geography)',
                    (site_id, row['catalog']['label'] + ' · ' + finding_id[-6:], position['lng'],position['lat']))
            conn.execute('INSERT INTO aerial_cases(site_id) VALUES (%s) ON CONFLICT DO NOTHING', (site_id,))
            conn.execute('UPDATE aerial_findings SET site_id=%s WHERE id=%s', (site_id,finding_id))
            conn.execute('INSERT INTO audit_events(id,action,record_id,actor) VALUES (%s,%s,%s,%s)',
                (uuid4(), 'aerial.link:' + finding_id + ':' + body.reason,site_id,user['id']))
            return {'site_id': site_id}

    @router.get('/cases/{site_id}')
    def case_detail(site_id: UUID, user=Depends(actor)):
        with connect() as conn:
            case = accessible(conn,site_id,user)
            case['events'] = conn.execute('SELECT id,revision,action,actor,payload,created_at FROM aerial_events WHERE site_id=%s ORDER BY revision', (site_id,)).fetchall()
            case['finding_ids'] = [r['id'] for r in conn.execute('SELECT id FROM aerial_findings WHERE site_id=%s ORDER BY id',(site_id,)).fetchall()]
            return case

    @router.post('/cases/{site_id}/attachments', status_code=201)
    async def upload_attachment(site_id: UUID, request: Request, user=Depends(actor)):
        with connect() as conn:
            accessible(conn,site_id,user)
        identity = uuid4()
        destination = evidence_root / f'aerial-{identity}'
        temporary = evidence_root / f'aerial-{identity}.part'
        size = 0
        checksum = hashlib.sha256()
        try:
            with temporary.open('xb') as stream:
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > 25 * 1024 * 1024:
                        raise HTTPException(413,'Image exceeds 25 MiB')
                    stream.write(chunk); checksum.update(chunk)
                stream.flush(); os.fsync(stream.fileno())
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter('error',Image.DecompressionBombWarning)
                    with Image.open(temporary) as image:
                        media_type = {'JPEG':'image/jpeg','PNG':'image/png'}.get(image.format)
                        if not media_type:
                            raise HTTPException(415,'JPEG or PNG image required')
                        image.verify()
            except (UnidentifiedImageError,OSError,ValueError,SyntaxError,Image.DecompressionBombError,Image.DecompressionBombWarning):
                raise HTTPException(415,'Invalid image')
            temporary.rename(destination)
            with connect() as conn:
                accessible(conn,site_id,user)
                conn.execute('INSERT INTO aerial_attachments(id,site_id,storage_key,sha256,media_type,size_bytes,actor) VALUES (%s,%s,%s,%s,%s,%s,%s)',
                    (identity,site_id,destination.name,checksum.hexdigest(),media_type,size,user['id']))
            return {'id':identity,'sha256':checksum.hexdigest()}
        except BaseException:
            temporary.unlink(missing_ok=True); destination.unlink(missing_ok=True)
            raise

    @router.get('/cases/{site_id}/attachments/{attachment_id}')
    def attachment(site_id: UUID, attachment_id: UUID, user=Depends(actor)):
        with connect() as conn:
            accessible(conn,site_id,user)
            row = conn.execute('SELECT storage_key,media_type,sha256 FROM aerial_attachments WHERE id=%s AND site_id=%s',(attachment_id,site_id)).fetchone()
        if not row:
            raise HTTPException(404,'Attachment not found')
        path = (evidence_root / row['storage_key']).resolve()
        if not path.is_relative_to(evidence_root) or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != row['sha256']:
            raise HTTPException(503,'Attachment unavailable or integrity check failed')
        return FileResponse(path,media_type=row['media_type'],headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})

    @router.post('/cases/{site_id}/events')
    def event(site_id: UUID, body: EventInput, user=Depends(actor)):
        payload = body.model_dump(mode='json')
        checksum = hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        with connect() as conn:
            case = accessible(conn,site_id,user,lock=True)
            previous = conn.execute('SELECT site_id,payload_sha256,actor FROM aerial_events WHERE id=%s', (body.id,)).fetchone()
            if previous:
                if previous['site_id'] != site_id or previous['payload_sha256'] != checksum or previous['actor'] != user['id']:
                    raise HTTPException(409,'Event ID already used with different content')
                return {'revision': case['revision'], 'state': case['state']}
            if case['revision'] != body.revision:
                raise HTTPException(409,'Case changed. Refresh before submitting again.')
            target = validate_transition(case['state'],body,user,case['assignee_id'])
            for attachment_id in body.attachment_ids:
                if not conn.execute('SELECT id FROM aerial_attachments WHERE id=%s AND site_id=%s',(attachment_id,site_id)).fetchone():
                    raise HTTPException(422,'Attachment must belong to this case')
            if body.assignee_id and not conn.execute('SELECT id FROM aerial_staff WHERE id=%s AND revoked_at IS NULL', (body.assignee_id,)).fetchone():
                raise HTTPException(422,'Active assignee required')
            if body.action == 'verify':
                latest = conn.execute("SELECT payload FROM aerial_events WHERE site_id=%s AND action='observe' ORDER BY revision DESC LIMIT 1", (site_id,)).fetchone()
                if not latest or latest['payload']['outcome'] in {'inaccessible','inconclusive'}:
                    raise HTTPException(409,'Inspection does not support verification; record an inconclusive decision')
            if body.baseline_event_id and not conn.execute("SELECT id FROM aerial_events WHERE id=%s AND site_id=%s AND action IN ('observe','reassess')", (body.baseline_event_id,site_id)).fetchone():
                raise HTTPException(422,'Baseline must be an observation from this case')
            revision = case['revision'] + 1
            conn.execute('INSERT INTO aerial_events(id,site_id,revision,action,actor,payload,payload_sha256) VALUES (%s,%s,%s,%s,%s,%s,%s)',
                (body.id,site_id,revision,body.action,user['id'],Jsonb(payload),checksum))
            conn.execute('UPDATE aerial_cases SET revision=%s,state=%s,assignee_id=%s,due_at=%s,updated_at=now() WHERE site_id=%s',
                (revision,target,body.assignee_id or case['assignee_id'],body.due_at if body.action in {'assign','plan_intervention','schedule_followup'} else None,site_id))
            return {'revision':revision,'state':target}

    return router
