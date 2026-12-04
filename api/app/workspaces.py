"""Invite-only team workspaces, password identities and revocable cookie sessions."""
import hashlib
import hmac
import os
import secrets
import unicodedata
import uuid
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from psycopg import sql

identity = ContextVar('flowday_identity', default=None)
router = APIRouter(prefix='/api/workspaces', tags=['workspaces'])
COLORS = ['#7357db', '#078773', '#c44b65', '#2877b8', '#bb6b11', '#8b54b5', '#467835', '#a6482c']


def enabled():
    return os.getenv('FLOWDAY_WORKSPACES', 'false').lower() == 'true'


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def normalized(name):
    return unicodedata.normalize('NFKC', name).strip().casefold()


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    result = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()
    return salt + ':' + result


def password_matches(password, encoded):
    return hmac.compare_digest(password_hash(password, encoded.split(':')[0]), encoded)


def current():
    value = identity.get()
    if not value:
        raise HTTPException(401, '캘린더에 먼저 로그인해 주세요.')
    return value


def registry():
    from app.db import raw_connect
    return raw_connect()


def initialize_registry():
    with registry() as conn:
        conn.execute('''CREATE TABLE IF NOT EXISTS public.workspaces (
          id UUID PRIMARY KEY, name TEXT NOT NULL, schema_name TEXT UNIQUE NOT NULL,
          created_at TIMESTAMPTZ NOT NULL DEFAULT NOW())''')
        conn.execute('''CREATE TABLE IF NOT EXISTS public.members (
          id UUID PRIMARY KEY, workspace_id UUID NOT NULL REFERENCES public.workspaces(id),
          name TEXT NOT NULL, name_key TEXT NOT NULL, password_hash TEXT NOT NULL,
          color TEXT NOT NULL, UNIQUE(workspace_id,name_key))''')
        conn.execute('''CREATE TABLE IF NOT EXISTS public.sessions (
          token_hash TEXT PRIMARY KEY, member_id UUID NOT NULL REFERENCES public.members(id),
          expires_at TIMESTAMPTZ NOT NULL)''')
        conn.execute('''CREATE TABLE IF NOT EXISTS public.invites (
          token_hash TEXT PRIMARY KEY, workspace_id UUID NOT NULL REFERENCES public.workspaces(id),
          expires_at TIMESTAMPTZ NOT NULL)''')
        conn.execute('''CREATE TABLE IF NOT EXISTS public.login_attempts (
          bucket TEXT PRIMARY KEY, count INTEGER NOT NULL DEFAULT 0, reset_at TIMESTAMPTZ NOT NULL)''')
        conn.execute('''CREATE TABLE IF NOT EXISTS public.service_tokens (
          token_hash TEXT PRIMARY KEY, workspace_id UUID NOT NULL REFERENCES public.workspaces(id))''')
        conn.execute('''CREATE TABLE IF NOT EXISTS public.meeting_jobs (
          meeting_id BIGSERIAL PRIMARY KEY, workspace_id UUID NOT NULL REFERENCES public.workspaces(id),
          name TEXT, status TEXT NOT NULL DEFAULT 'waiting', summary TEXT, transcript TEXT,
          events JSONB NOT NULL DEFAULT '[]', error TEXT, audio_filename TEXT,
          base_date DATE NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW())''')


def throttle(request, action):
    bucket = digest((request.client.host if request.client else 'unknown') + ':' + action)
    with registry() as conn:
        row = conn.execute('''INSERT INTO public.login_attempts VALUES (%s,1,NOW()+INTERVAL '15 minutes')
          ON CONFLICT(bucket) DO UPDATE SET count=CASE WHEN login_attempts.reset_at<NOW() THEN 1 ELSE login_attempts.count+1 END,
          reset_at=CASE WHEN login_attempts.reset_at<NOW() THEN NOW()+INTERVAL '15 minutes' ELSE login_attempts.reset_at END
          RETURNING count''', (bucket,)).fetchone()
    if row['count'] > (15 if action == 'create' else 60):
        raise HTTPException(429, '요청이 많습니다. 15분 뒤 다시 시도해 주세요.')


def member_identity(conn, member_id):
    return conn.execute('''SELECT m.id AS member_id,m.name,m.color,w.id AS workspace_id,
      w.name AS workspace_name,w.schema_name FROM public.members m JOIN public.workspaces w ON w.id=m.workspace_id
      WHERE m.id=%s''', (member_id,)).fetchone()


def resolve_session(token):
    if not token: return None
    with registry() as conn:
        row = conn.execute('SELECT member_id FROM public.sessions WHERE token_hash=%s AND expires_at>NOW()', (digest(token),)).fetchone()
        return member_identity(conn, row['member_id']) if row else None


def set_session(conn, response, member_id):
    token = secrets.token_urlsafe(32)
    conn.execute("INSERT INTO public.sessions VALUES (%s,%s,NOW()+INTERVAL '7 days')", (digest(token), member_id))
    response.set_cookie('flowday_session', token, httponly=True, secure=os.getenv('COOKIE_SECURE','false')=='true',
                        samesite='lax', max_age=604800, path='/')


def public_identity(value):
    return {k: str(value[k]) for k in ('member_id','name','color','workspace_id','workspace_name')}


def new_invite(conn, workspace_id):
    token = secrets.token_urlsafe(32)
    row=conn.execute("INSERT INTO public.invites VALUES (%s,%s,NOW()+INTERVAL '7 days') RETURNING expires_at", (digest(token),workspace_id)).fetchone()
    return {'invite_token': token, 'expires_at': row['expires_at']}


class Credentials(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    password: str = Field(min_length=8, max_length=128)


class CreateWorkspace(Credentials):
    calendar_name: str = Field(min_length=1, max_length=80)


@router.get('/mode')
def mode():
    return {'enabled': enabled()}


@router.post('', status_code=201)
def create_workspace(body: CreateWorkspace, request: Request, response: Response):
    throttle(request,'create')
    if not normalized(body.name) or not body.calendar_name.strip():
        raise HTTPException(422, '이름과 캘린더 이름을 입력해 주세요.')
    from app.db import initialize_tables
    wid, mid = uuid.uuid4(), uuid.uuid4()
    schema = 'team_' + wid.hex
    with registry() as conn:
        conn.execute('INSERT INTO public.workspaces(id,name,schema_name) VALUES (%s,%s,%s)', (wid,body.calendar_name.strip(),schema))
        conn.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
        conn.execute(sql.SQL('SET LOCAL search_path TO {}').format(sql.Identifier(schema)))
        initialize_tables(conn)
        conn.execute('INSERT INTO public.members VALUES (%s,%s,%s,%s,%s,%s)', (mid,wid,body.name.strip(),normalized(body.name),password_hash(body.password),COLORS[0]))
        set_session(conn,response,mid)
        return {**public_identity(member_identity(conn,mid)), **new_invite(conn,wid)}


@router.get('/invites/{token}')
def invite_info(token: str):
    with registry() as conn:
        row=conn.execute('''SELECT w.id,w.name,i.expires_at FROM public.invites i JOIN public.workspaces w ON w.id=i.workspace_id
          WHERE i.token_hash=%s AND i.expires_at>NOW()''', (digest(token),)).fetchone()
    if not row: raise HTTPException(410,'초대 링크가 만료되었거나 유효하지 않습니다. 팀원에게 새 링크를 요청해 주세요.')
    return row


@router.post('/invites/{token}/join')
def join(token: str, body: Credentials, request: Request, response: Response):
    throttle(request,'login')
    with registry() as conn:
        invite=conn.execute('SELECT workspace_id FROM public.invites WHERE token_hash=%s AND expires_at>NOW()', (digest(token),)).fetchone()
        if not invite: raise HTTPException(410,'초대 링크가 만료되었거나 유효하지 않습니다.')
        wid=invite['workspace_id']
        conn.execute('SELECT id FROM public.workspaces WHERE id=%s FOR UPDATE',(wid,))
        row=conn.execute('SELECT * FROM public.members WHERE workspace_id=%s AND name_key=%s',(wid,normalized(body.name))).fetchone()
        if row:
            if not password_matches(body.password,row['password_hash']):
                raise HTTPException(401,'이미 사용 중인 이름입니다. 비밀번호를 확인하거나 다른 이름으로 참여하세요.')
            mid=row['id']
        else:
            if not normalized(body.name): raise HTTPException(422,'이름을 입력해 주세요.')
            count=conn.execute('SELECT COUNT(*) AS n FROM public.members WHERE workspace_id=%s',(wid,)).fetchone()['n']
            mid=uuid.uuid4()
            color=COLORS[count] if count<len(COLORS) else f'hsl({(count*137)%360} 60% 40%)'
            conn.execute('INSERT INTO public.members VALUES (%s,%s,%s,%s,%s,%s)',(mid,wid,body.name.strip(),normalized(body.name),password_hash(body.password),color))
        set_session(conn,response,mid)
        return public_identity(member_identity(conn,mid))


@router.post('/{workspace_id}/login')
def login(workspace_id: uuid.UUID, body: Credentials, request: Request, response: Response):
    throttle(request,'login')
    with registry() as conn:
        row=conn.execute('SELECT * FROM public.members WHERE workspace_id=%s AND name_key=%s',(workspace_id,normalized(body.name))).fetchone()
        if not row or not password_matches(body.password,row['password_hash']):
            raise HTTPException(401,'이름 또는 비밀번호가 맞지 않습니다.')
        set_session(conn,response,row['id'])
        return public_identity(member_identity(conn,row['id']))


@router.get('/me')
def me():
    value=current()
    with registry() as conn:
        members=conn.execute('SELECT id,name,color FROM public.members WHERE workspace_id=%s ORDER BY name',(value['workspace_id'],)).fetchall()
        bot_token=os.getenv('BOT_API_TOKEN','')
        connected=bool(bot_token and conn.execute('SELECT 1 FROM public.service_tokens WHERE workspace_id=%s AND token_hash=%s',
            (value['workspace_id'],digest(bot_token))).fetchone())
    return {**public_identity(value),'members':members,'discord_connected':connected,
            'discord_connect_available': bool(bot_token and os.getenv('DISCORD_PAIRING_CODE'))}


class DiscordConnection(BaseModel):
    pairing_code: str = Field(min_length=1, max_length=128)
    confirm_transfer: bool = False


@router.post('/discord/connect')
def connect_discord(body: DiscordConnection, request: Request):
    value=current()
    throttle(request, 'discord-connect')
    token=os.getenv('BOT_API_TOKEN','')
    code=os.getenv('DISCORD_PAIRING_CODE','')
    if not token or not code:
        raise HTTPException(503, '시연용 Discord 연결이 설정되지 않았습니다.')
    if not hmac.compare_digest(body.pairing_code.encode(), code.encode()):
        raise HTTPException(403, '연결 코드가 맞지 않습니다.')
    with registry() as conn:
        # Serialize moves of the one configured demo bot, including its first bind.
        conn.execute('SELECT pg_advisory_xact_lock(74193012)')
        row=conn.execute('SELECT workspace_id FROM public.service_tokens WHERE token_hash=%s', (digest(token),)).fetchone()
        transferring=bool(row and str(row['workspace_id']) != str(value['workspace_id']))
        if transferring and not body.confirm_transfer:
            raise HTTPException(409, '다른 캘린더에 연결되어 있습니다. 연결 이동 안내를 확인해 주세요.')
        conn.execute('INSERT INTO public.service_tokens VALUES (%s,%s) ON CONFLICT(token_hash) DO UPDATE SET workspace_id=EXCLUDED.workspace_id',
                     (digest(token),value['workspace_id']))
    return {'connected': True, 'transferred': transferring}


@router.post('/invite')
def invite():
    with registry() as conn:
        return new_invite(conn,current()['workspace_id'])


@router.post('/logout')
def logout(request: Request,response: Response):
    with registry() as conn:
        conn.execute('DELETE FROM public.sessions WHERE token_hash=%s',(digest(request.cookies.get('flowday_session','')),))
    response.delete_cookie('flowday_session',path='/')
    return {'ok': True}
