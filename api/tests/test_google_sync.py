"""Exercise real local DB sync against a deterministic Google HTTP adapter."""
import copy
import json
import httpx
import pytest
from test_workspaces import clients, make, EVENT
from app import google_calendar as google

class GoogleServer:
    def __init__(self):
        self.events={};self.version=0;self.pages=0;self.conflict=False
    def save(self,event):
        self.version+=1
        event=copy.deepcopy(event);event['etag']=str(self.version)
        self.events[event['id']]=event
        return event
    def handle(self,request):
        method=request.method;path=request.url.path;gid=path.rsplit('/',1)[-1]
        if method=='GET' and gid=='events':
            self.pages+=1
            items=list(self.events.values())
            if len(items)>1 and not request.url.params.get('pageToken'):
                return httpx.Response(200,json={'items':items[:1],'nextPageToken':'second'})
            return httpx.Response(200,json={'items':items[1:] if request.url.params.get('pageToken') else items})
        if method=='POST':
            body=json.loads(request.content)
            if body['id'] in self.events:return httpx.Response(409,json={})
            return httpx.Response(200,json=self.save(body))
        event=self.events.get(gid)
        if not event or event.get('status')=='cancelled':return httpx.Response(410,json={})
        if method=='GET':return httpx.Response(200,json=event)
        if self.conflict or (request.headers.get('If-Match') and request.headers['If-Match']!=event['etag']):
            return httpx.Response(412,json={})
        if method=='PATCH':return httpx.Response(200,json=self.save({**event,**json.loads(request.content)}))
        if method=='DELETE':
            self.save({**event,'status':'cancelled'})
            return httpx.Response(204)
        return httpx.Response(500)

@pytest.fixture
def sync(clients,monkeypatch):
    a,b,c=clients;make(a)
    remote=GoogleServer()
    monkeypatch.setattr(google,'get_valid_access_token',lambda:'test-token')
    monkeypatch.setattr(google,'calendar_client',lambda token:httpx.Client(transport=httpx.MockTransport(remote.handle)))
    def run():
        r=a.post('/api/auth/google/sync');assert r.status_code==200,r.text
        return r.json()
    return a,remote,run


def external(gid='external'):
    return {'id':gid,'summary':'Google 일정','start':{'dateTime':EVENT['start_at']},'end':{'dateTime':EVENT['end_at']}}


def test_local_create_update_delete_and_idempotency(sync):
    a,remote,run=sync
    eid=a.post('/api/events',json=EVENT).json()['event_id']
    assert run()['pushed']==1
    assert run()['pushed']==0
    assert len(remote.events)==1
    a.patch(f'/api/events/{eid}',json={'title':'수정한 일정'})
    assert run()['pushed']==1
    assert next(iter(remote.events.values()))['summary']=='수정한 일정'
    a.delete(f'/api/events/{eid}')
    assert run()['deleted']==1
    assert next(iter(remote.events.values()))['status']=='cancelled'
    assert a.get('/api/events').json()['events']==[]


def test_remote_create_update_delete_and_all_day_pagination(sync):
    a,remote,run=sync
    remote.save(external())
    remote.save({'id':'allday','summary':'종일','start':{'date':'2026-12-12'},'end':{'date':'2026-12-13'}})
    assert run()['pulled']==2
    rows=a.get('/api/events').json()['events']
    assert len(rows)==2 and any(r['all_day'] for r in rows)
    assert remote.pages==2
    remote.save({**remote.events['external'],'summary':'Google에서 수정'})
    assert run()['updated']==1
    remote.save({**remote.events['external'],'status':'cancelled'})
    assert run()['deleted']>=1
    assert len(a.get('/api/events').json()['events'])==1


def test_simultaneous_edits_google_wins_and_recurring_excluded(sync):
    a,remote,run=sync
    remote.save(external());run()
    eid=a.get('/api/events').json()['events'][0]['event_id']
    a.patch(f'/api/events/{eid}',json={'title':'로컬 편집'})
    remote.save({**remote.events['external'],'summary':'동시 Google 편집'})
    result=run();assert result['conflicts']==1
    assert a.get('/api/events').json()['events'][0]['title']=='동시 Google 편집'
    remote.save({**external('recurring'),'recurrence':['RRULE:FREQ=DAILY']})
    assert run()['skipped']==1
    assert len(a.get('/api/events').json()['events'])==1


def test_etag_conflict_does_not_overwrite_google(sync):
    a,remote,run=sync
    remote.save(external());run()
    eid=a.get('/api/events').json()['events'][0]['event_id']
    a.patch(f'/api/events/{eid}',json={'title':'로컬 편집'})
    remote.conflict=True
    assert run()['conflicts']==1
    assert remote.events['external']['summary']=='Google 일정'


def test_list_error_does_not_delete_local(sync,monkeypatch):
    a,remote,run=sync
    a.post('/api/events',json=EVENT);run()
    monkeypatch.setattr(google,'calendar_client',lambda token:httpx.Client(transport=httpx.MockTransport(lambda request:httpx.Response(503,json={}))))
    assert a.post('/api/auth/google/sync').status_code==502
    assert len(a.get('/api/events').json()['events'])==1


def test_disconnect_keeps_event_mapping_for_reconnection(sync):
    a,remote,run=sync
    a.post('/api/events',json=EVENT)
    assert run()['pushed']==1
    assert a.post('/api/auth/google/disconnect').status_code==200
    assert run()['pushed']==0
    assert len(remote.events)==1


def test_email_only_consent_is_not_a_calendar_connection(sync):
    a,remote,run=sync
    from app.workspaces import identity,registry
    from app.db import connect
    wid=a.get('/api/workspaces/me').json()['workspace_id']
    with registry() as conn:team=conn.execute('SELECT schema_name FROM public.workspaces WHERE id=%s',(wid,)).fetchone()
    token=identity.set({'workspace_id':wid,'schema_name':team['schema_name']})
    try:
        google.save_google_credentials('test@example.invalid','test-token',scopes='openid https://www.googleapis.com/auth/userinfo.email')
        status=google.get_google_connection_status()
        assert status['connected'] is False
        assert status['needs_reauthorization'] is True
        with pytest.raises(google.GooglePermissionError):
            google.require_calendar_permission('openid https://www.googleapis.com/auth/userinfo.email')
        google.require_calendar_permission('https://www.googleapis.com/auth/calendar.events')
    finally:identity.reset(token)
