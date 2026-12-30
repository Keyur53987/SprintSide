"""Queue authorization, worker leases and transactional project handoff."""
from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import select, func
from database import MeetingAgentHost, MeetingAgentRun, Meeting, DeliveryPlan, Membership
from security import now
from scripts.meeting_agent_worker import claim, renew, import_transcript


def schedule_body():
    return {'request_id':str(uuid4()), 'title':'Client discussion',
            'meeting_url':'https://meet.google.com/viw-mvuf-muu',
            'scheduled_at':datetime.now(timezone.utc).isoformat(), 'max_minutes':5, 'consent_confirmed':True}


def host(store, workspace):
    host_id=str(uuid4())
    with store.begin() as db:
        db.add(MeetingAgentHost(id=host_id,workspace_id=workspace['id'],last_seen=now(),state='Ready'))
    return host_id


def test_requires_live_worker_and_deduplicates_scheduling(client,project,store):
    _,w,p=project
    path=f"/api/projects/{p['id']}/meeting-agent"
    body=schedule_body()
    assert client.post(path,json=body).status_code==503
    host(store,w)
    response=client.post(path,json=body)
    assert response.status_code==201,response.text
    assert client.post(path,json=body).json()==response.json()
    assert client.post(path,json=schedule_body()).status_code==409
    assert client.post(path,json={**body,'consent_confirmed':False}).status_code==422
    assert client.post(path,json={**body,'meeting_url':'https://evil.example/capture'}).status_code==422
    assert client.get(path).json()['worker_available']


def test_worker_claim_stop_and_import_access_are_consistent(client,project,store):
    _,w,p=project
    hid=host(store,w)
    path=f"/api/projects/{p['id']}/meeting-agent"
    response=client.post(path,json=schedule_body())
    rid=response.json()['id']
    assert claim(hid,w['id'])['id']==rid
    assert claim(str(uuid4()),w['id']) is None
    assert renew(hid,w['id'],rid,'Recording')
    assert client.post(path+'/'+rid+'/stop').status_code==204
    assert not renew(hid,w['id'],rid,'Transcribing')
    import pytest
    with pytest.raises(RuntimeError):
        import_transcript(hid,w['id'],rid,'[00:00] Build accessible tracking.')
    with store() as db:
        assert db.scalar(select(func.count()).select_from(Meeting))==0


def test_import_creates_exactly_one_meeting_and_reviewable_plan(client,project,store):
    _,w,p=project
    hid=host(store,w)
    path=f"/api/projects/{p['id']}/meeting-agent"
    rid=client.post(path,json=schedule_body()).json()['id']
    claim(hid,w['id']);assert renew(hid,w['id'],rid,'Transcribing')
    source='[00:00:01] Client: Customers need accessible order tracking.'
    import_transcript(hid,w['id'],rid,source)
    import_transcript(hid,w['id'],rid,source)
    with store() as db:
        assert db.scalar(select(func.count()).select_from(Meeting))==1
        assert db.scalar(select(func.count()).select_from(DeliveryPlan))==1
        assert db.get(MeetingAgentRun,rid).status=='Completed'
        assert db.scalar(select(DeliveryPlan)).source_text==source
    assert client.get(path).json()['runs'][0]['data']['plan_id']


def test_removed_requester_and_expired_lease_cannot_import(client,project,store,account):
    user,w,p=project
    hid=host(store,w)
    path=f"/api/projects/{p['id']}/meeting-agent"
    rid=client.post(path,json=schedule_body()).json()['id']
    claim(hid,w['id'])
    with store.begin() as db:db.get(Membership,(w['id'],user['id'])).role='Viewer'
    assert not renew(hid,w['id'],rid)
    assert client.post(path+'/'+rid+'/stop').status_code==403
    with store.begin() as db:
        row=db.get(MeetingAgentRun,rid);row.lease_until=0
    assert claim(hid,w['id']) is None
    with store() as db:assert db.get(MeetingAgentRun,rid).status=='Failed'
