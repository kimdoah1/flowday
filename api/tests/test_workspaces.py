"""Real PostgreSQL tests for membership, invite expiry, isolation and worker boundaries."""
import os
from uuid import uuid4
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.workspaces import registry, digest

HEAD={'X-Flowday-Request':'1'}
EVENT={'title':'팀 일정','start_at':'2026-12-10T09:00:00+09:00','end_at':'2026-12-10T10:00:00+09:00'}

@pytest.fixture
def clients(monkeypatch):
    if not os.getenv('DATABASE_URL'):pytest.skip('PostgreSQL required')
    monkeypatch.setenv('FLOWDAY_WORKSPACES','true')
    monkeypatch.setenv('COOKIE_SECURE','false')
    monkeypatch.setenv('LLM_MODE','rule')
    monkeypatch.setenv('WORKER_API_TOKEN','worker-test-secret')
    with TestClient(app,headers=HEAD) as a, TestClient(app,headers=HEAD) as b, TestClient(app,headers=HEAD) as c:
        with registry() as conn:conn.execute('DELETE FROM public.login_attempts')
        yield a,b,c


def make(client,name='가람'):
    response=client.post('/api/workspaces',json={'name':name,'password':'test-password','calendar_name':'테스트 '+uuid4().hex[:6]})
    assert response.status_code==201,response.text
    return response.json()


def test_join_same_permissions_and_isolation(clients):
    a,b,c=clients
    team=make(a)
    assert c.get('/api/events').status_code==401
    joined=b.post(f"/api/workspaces/invites/{team['invite_token']}/join",json={'name':'나래','password':'another-password'})
    assert joined.status_code==200,joined.text
    assert joined.json()['color']!=team['color']
    event=a.post('/api/events',json=EVENT).json()
    assert event['creator_name']=='가람'
    assert b.get('/api/events').json()['events'][0]['event_id']==event['event_id']
    assert b.patch(f"/api/events/{event['event_id']}",json={'title':'다른 팀원 수정'}).status_code==200
    other=make(c)
    assert other['workspace_id']!=team['workspace_id']
    assert c.get('/api/events').json()['events']==[]
    assert c.patch(f"/api/events/{event['event_id']}",json={'title':'접근 불가'}).status_code==404
    assert b.delete(f"/api/events/{event['event_id']}").status_code==204
    assert a.get('/api/events').json()['events']==[]


def test_expired_invite_keeps_member_login(clients):
    a,b,c=clients;team=make(a)
    with registry() as conn:
        stored=conn.execute('SELECT password_hash FROM public.members WHERE id=%s',(team['member_id'],)).fetchone()
        assert stored['password_hash']!='test-password'
        conn.execute("UPDATE public.invites SET expires_at=NOW()-INTERVAL '1 second' WHERE token_hash=%s",(digest(team['invite_token']),))
    assert b.get('/api/workspaces/invites/'+team['invite_token']).status_code==410
    assert b.post('/api/workspaces/invites/'+team['invite_token']+'/join',json={'name':'새사람','password':'test-password'}).status_code==410
    assert b.post(f"/api/workspaces/{team['workspace_id']}/login",json={'name':'가람','password':'wrong-password'}).status_code==401
    assert b.post(f"/api/workspaces/{team['workspace_id']}/login",json={'name':'가람','password':'test-password'}).status_code==200
    assert b.post('/api/workspaces/logout').status_code==200
    assert b.get('/api/events').status_code==401
    with TestClient(app) as no_header:
        assert no_header.post('/api/workspaces',json={'name':'x','password':'password','calendar_name':'x'}).status_code==403


def test_names_cannot_be_taken_over_and_sessions_expire(clients):
    a,b,c=clients;team=make(a)
    path='/api/workspaces/invites/'+team['invite_token']+'/join'
    assert b.post(path,json={'name':'가람','password':'wrong-password'}).status_code==401
    assert b.post(path,json={'name':'가람','password':'test-password'}).status_code==200
    with registry() as conn:
        conn.execute("UPDATE public.sessions SET expires_at=NOW()-INTERVAL '1 second' WHERE member_id=%s",(team['member_id'],))
    assert a.get('/api/events').status_code==401
    assert b.get('/api/events').status_code==401


def test_meetings_persist_and_worker_only_routes(clients):
    a,b,c=clients;team=make(a);make(b)
    upload=a.post('/api/meetings',files={'file':('test.txt','12월 10일 오후 2시에 팀 회의'.encode())})
    assert upload.status_code==201,upload.text
    mid=upload.json()['meeting_id']
    assert a.get(f'/api/meetings/{mid}').json()['status']=='done'
    assert b.get(f'/api/meetings/{mid}').status_code==404
    assert a.get('/api/meetings').status_code==403
    assert a.post(f'/api/meetings/{mid}/result',json={'transcript':'wrong'}).status_code==403
    assert c.get('/api/events',headers={'X-Worker-Token':'worker-test-secret'}).status_code==403
    with TestClient(app,headers=HEAD) as reopened:
        reopened.cookies.update(a.cookies)
        assert reopened.get(f'/api/meetings/{mid}').json()['transcript']=='12월 10일 오후 2시에 팀 회의'
    with registry() as conn:
        assert conn.execute('SELECT * FROM public.meeting_jobs WHERE meeting_id=%s',(mid,)).fetchone()


def test_bot_scoped_to_one_team_and_oauth_requires_state(clients):
    a,b,c=clients;team=make(a);make(b)
    token=uuid4().hex
    with registry() as conn:conn.execute('INSERT INTO public.service_tokens VALUES (%s,%s)',(digest(token),team['workspace_id']))
    response=c.post('/api/proposals',headers={'X-Bot-Token':token},json={**EVENT,'source':'discord','external_id':'discord-'+uuid4().hex})
    assert response.status_code==201,response.text
    assert len(a.get('/api/proposals').json()['proposals'])==1
    assert b.get('/api/proposals').json()['proposals']==[]
    assert c.post('/api/events',headers={'X-Bot-Token':token},json=EVENT).status_code==403
    callback=a.get('/api/auth/google/callback?code=fake&state=fake',follow_redirects=False)
    assert callback.status_code==307
    assert 'invalid_oauth_state' in callback.headers['location']


def test_stale_browser_tab_cannot_silently_switch_workspace(clients):
    a,b,c=clients;first=make(a);second=make(b)
    assert a.get('/api/events',headers={'X-Workspace-ID':second['workspace_id']}).status_code==409
    assert a.get('/api/events',headers={'X-Workspace-ID':first['workspace_id']}).status_code==200


def test_discord_connect_requires_code_and_confirmed_transfer(clients,monkeypatch):
    a,b,c=clients
    first=make(a);second=make(b)
    token=uuid4().hex
    monkeypatch.setenv('BOT_API_TOKEN',token)
    monkeypatch.setenv('DISCORD_PAIRING_CODE','demo-test-code')
    payload={'pairing_code':'demo-test-code','confirm_transfer':True}
    path='/api/workspaces/discord/connect'
    assert c.post(path,json=payload).status_code==401
    assert a.post(path,json={'pairing_code':'잘못된 코드'}).status_code==403
    assert a.post(path,json=payload).status_code==200
    assert a.get('/api/workspaces/me').json()['discord_connected'] is True
    assert b.get('/api/workspaces/me').json()['discord_connected'] is False
    assert c.post(path,headers={'X-Bot-Token':token},json=payload).status_code==403
    a.post('/api/events',json=EVENT)
    candidate={**EVENT,'source':'discord','external_id':'old-'+uuid4().hex}
    assert c.post('/api/proposals',headers={'X-Bot-Token':token},json=candidate).status_code==201
    assert b.post(path,json={'pairing_code':'demo-test-code'}).status_code==409
    assert a.get('/api/workspaces/me').json()['discord_connected'] is True
    assert b.post(path,json=payload).json()['transferred'] is True
    assert b.post(path,json=payload).json()['transferred'] is False
    assert a.get('/api/workspaces/me').json()['discord_connected'] is False
    assert b.get('/api/workspaces/me').json()['discord_connected'] is True
    candidate['external_id']='new-'+uuid4().hex
    assert c.post('/api/proposals',headers={'X-Bot-Token':token},json=candidate).status_code==201
    assert len(a.get('/api/proposals').json()['proposals'])==1
    assert len(b.get('/api/proposals').json()['proposals'])==1
    assert len(a.get('/api/events').json()['events'])==1
    assert b.get('/api/events').json()['events']==[]
    monkeypatch.delenv('DISCORD_PAIRING_CODE')
    assert b.post(path,json=payload).status_code==503
