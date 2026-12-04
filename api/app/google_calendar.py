"""Google OAuth 2.0 및 Google Calendar 수동 동기화 헬퍼."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import hashlib
import json
from urllib.parse import quote
import os
from urllib.parse import urlencode
import httpx
from .db import connect

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"
GOOGLE_CALENDAR_EVENTS_URL = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
GOOGLE_SCOPES = "https://www.googleapis.com/auth/calendar.events https://www.googleapis.com/auth/userinfo.email"


class GooglePermissionError(ValueError):
    pass


def has_calendar_permission(scopes):
    return bool(set((scopes or '').split()) & {
        'https://www.googleapis.com/auth/calendar.events',
        'https://www.googleapis.com/auth/calendar',
    })


def require_calendar_permission(scopes):
    if not has_calendar_permission(scopes):
        raise GooglePermissionError('Google 캘린더 접근 권한이 허용되지 않았습니다. 다시 연동하고 Google 권한 화면에서 캘린더 일정 조회·수정 권한을 허용해 주세요.')


def get_google_oauth_config() -> dict[str, str]:
    return {
        "client_id": os.getenv("GOOGLE_CLIENT_ID", "").strip(),
        "client_secret": os.getenv("GOOGLE_CLIENT_SECRET", "").strip(),
        "redirect_uri": os.getenv(
            "GOOGLE_REDIRECT_URI", "http://localhost:8080/api/auth/google/callback"
        ).strip(),
        "frontend_url": os.getenv("FRONTEND_URL", "http://localhost:8080").strip().rstrip("/"),
    }


def is_google_configured() -> bool:
    cfg = get_google_oauth_config()
    return bool(cfg["client_id"] and cfg["client_secret"])


def build_google_auth_url(state: str) -> str:
    cfg = get_google_oauth_config()
    params = {
        "client_id": cfg["client_id"],
        "redirect_uri": cfg["redirect_uri"],
        "response_type": "code",
        "scope": GOOGLE_SCOPES,
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"


def exchange_code_for_tokens(code: str) -> dict:
    cfg = get_google_oauth_config()
    with httpx.Client(timeout=10.0) as client:
        token_res = client.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": cfg["client_id"],
                "client_secret": cfg["client_secret"],
                "redirect_uri": cfg["redirect_uri"],
                "grant_type": "authorization_code",
            },
        )
        token_res.raise_for_status()
        tokens = token_res.json()
        require_calendar_permission(tokens.get('scope', ''))

        email = ""
        access_token = tokens.get("access_token", "")
        if access_token:
            info_res = client.get(
                GOOGLE_USERINFO_URL,
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if info_res.status_code == 200:
                email = info_res.json().get("email", "")

    with connect() as conn:
        binding=conn.execute('SELECT email FROM google_binding WHERE id=1').fetchone()
        if binding and binding['email'] != email:
            raise ValueError('이 팀은 처음 연결한 Google 계정으로 다시 연결해 주세요. 다른 계정은 새 팀 캘린더에서 연결할 수 있습니다.')
        conn.execute('INSERT INTO google_binding(id,email) VALUES (1,%s) ON CONFLICT(id) DO NOTHING',(email,))
    save_google_credentials(
        email=email,
        access_token=tokens["access_token"],
        refresh_token=tokens.get("refresh_token", ""),
        scopes=tokens.get("scope", GOOGLE_SCOPES),
        expires_in=tokens.get("expires_in"),
    )
    return {"email": email}


def save_google_credentials(
    email: str,
    access_token: str,
    refresh_token: str = "",
    scopes: str = GOOGLE_SCOPES,
    expires_in: int | None = None,
) -> None:
    expiry = None
    if expires_in:
        expiry = datetime.now(timezone.utc) + timedelta(seconds=int(expires_in))

    with connect() as conn:
        conn.execute(
            """
            INSERT INTO google_credentials (id, email, access_token, refresh_token, scopes, expiry, updated_at)
            VALUES (1, %(email)s, %(access_token)s, %(refresh_token)s, %(scopes)s, %(expiry)s, NOW())
            ON CONFLICT (id) DO UPDATE SET
              email = COALESCE(NULLIF(EXCLUDED.email, ''), google_credentials.email),
              access_token = EXCLUDED.access_token,
              refresh_token = COALESCE(NULLIF(EXCLUDED.refresh_token, ''), google_credentials.refresh_token),
              scopes = EXCLUDED.scopes,
              expiry = EXCLUDED.expiry,
              updated_at = NOW()
            """,
            {
                "email": email,
                "access_token": access_token,
                "refresh_token": refresh_token,
                "scopes": scopes,
                "expiry": expiry,
            },
        )


def get_google_connection_status() -> dict:
    configured = is_google_configured()
    try:
        with connect() as conn:
            row = conn.execute("SELECT email,scopes FROM google_credentials WHERE id = 1").fetchone()
        if not row:
            return {"configured": configured, "connected": False, "email": ""}
        return {
            "configured": configured,
            "connected": has_calendar_permission(row.get("scopes")),
            "needs_reauthorization": not has_calendar_permission(row.get("scopes")),
            "email": row.get("email", ""),
        }
    except Exception:
        return {"configured": configured, "connected": False, "email": ""}


def disconnect_google() -> None:
    with connect() as conn:
        conn.execute("DELETE FROM google_credentials WHERE id = 1")


def get_valid_access_token() -> str | None:
    try:
        with connect() as conn:
            row = conn.execute("SELECT * FROM google_credentials WHERE id = 1").fetchone()
    except Exception:
        return None

    if not row:
        return None

    require_calendar_permission(row.get("scopes"))
    expiry = row.get("expiry")
    now = datetime.now(timezone.utc)
    if expiry is not None:
        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)
        if expiry > now + timedelta(seconds=60):
            return row["access_token"]

    refresh_token = row.get("refresh_token")
    if not refresh_token or not is_google_configured():
        return row.get("access_token")

    cfg = get_google_oauth_config()
    try:
        with httpx.Client(timeout=10.0) as client:
            res = client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "client_id": cfg["client_id"],
                    "client_secret": cfg["client_secret"],
                    "refresh_token": refresh_token,
                    "grant_type": "refresh_token",
                },
            )
            res.raise_for_status()
            refreshed = res.json()
        new_token = refreshed["access_token"]
        save_google_credentials(
            email=row.get("email", ""),
            access_token=new_token,
            refresh_token=refresh_token,
            scopes=row.get("scopes", GOOGLE_SCOPES),
            expires_in=refreshed.get("expires_in"),
        )
        return new_token
    except Exception:
        return None


def _to_google_event_body(event_row: dict) -> dict:
    start_at = event_row["start_at"]
    end_at = event_row["end_at"]
    start_iso = start_at.isoformat() if hasattr(start_at, "isoformat") else str(start_at)
    end_iso = end_at.isoformat() if hasattr(end_at, "isoformat") else str(end_at)
    if event_row.get('all_day'):
        return {'summary':event_row['title'], 'description':event_row.get('memo') or '',
                'start':{'date':start_iso[:10]}, 'end':{'date':end_iso[:10]}}
    return {
        "summary": event_row["title"],
        "description": event_row.get("memo") or "",
        "start": {"dateTime": start_iso, "timeZone": "Asia/Seoul"},
        "end": {"dateTime": end_iso, "timeZone": "Asia/Seoul"},
    }




def fingerprint(row):
    return hashlib.sha256(json.dumps(_to_google_event_body(row), sort_keys=True).encode()).hexdigest()


def _remote_fields(event):
    start, end = event.get('start',{}), event.get('end',{})
    all_day = 'date' in start
    def parse(value):
        if all_day:
            return datetime.fromisoformat(value['date']).replace(tzinfo=ZoneInfo('Asia/Seoul'))
        parsed = datetime.fromisoformat(value['dateTime'].replace('Z','+00:00'))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=ZoneInfo(value.get('timeZone','Asia/Seoul')))
        return parsed.astimezone(ZoneInfo('Asia/Seoul'))
    return {'title':event.get('summary') or '(제목 없음)', 'memo':event.get('description') or '',
            'start_at':parse(start),'end_at':parse(end),'all_day':all_day}


def calendar_client(token):
    return httpx.Client(timeout=20.0, headers={"Authorization":f"Bearer {token}"})


def sync_google_calendar():
    """Manual two-way sync. Google wins simultaneous edits; recurrence is excluded.

    Use per-workspace advisory lock, pagination, etags and deletion tombstones.
    Never interpret an incomplete list response as remote deletion.
    """
    token=get_valid_access_token()
    if not token: raise ValueError('Google 캘린더가 연동되어 있지 않습니다.')
    counts=dict(pushed=0,pulled=0,updated=0,deleted=0,conflicts=0,skipped=0)
    from app.workspaces import identity
    context=identity.get() or {}
    team=str(context.get('workspace_id','legacy'))
    with connect() as conn, calendar_client(token) as client:
        if not conn.execute('SELECT pg_try_advisory_xact_lock(hashtext(%s)) AS locked',('google:'+team,)).fetchone()['locked']:
            raise ValueError('이미 동기화 중입니다. 잠시 후 다시 시도해 주세요.')
        remote=[]
        params={'showDeleted':'true','singleEvents':'false','maxResults':250}
        for _ in range(40):
            res=client.get(GOOGLE_CALENDAR_EVENTS_URL,params=params)
            res.raise_for_status()
            data=res.json(); remote.extend(data.get('items',[]))
            if not data.get('nextPageToken'): break
            params['pageToken']=data['nextPageToken']
        else:
            raise ValueError('Google 일정이 너무 많습니다. 별도 팀 계정의 캘린더를 사용해 주세요.')
        for item in remote:
            gid=item['id']
            row=conn.execute('SELECT * FROM events WHERE google_event_id=%s FOR UPDATE',(gid,)).fetchone()
            # Recover a successful remote insert whose local transaction was interrupted.
            marker=item.get('extendedProperties',{}).get('private',{})
            if not row and marker.get('flowday_team')==team and marker.get('flowday_event','').isdigit():
                row=conn.execute('SELECT * FROM events WHERE event_id=%s AND google_event_id IS NULL FOR UPDATE',(int(marker['flowday_event']),)).fetchone()
                if row:
                    conn.execute('UPDATE events SET google_event_id=%s WHERE event_id=%s',(gid,row['event_id']))
                    row['google_event_id']=gid
            if item.get('status')=='cancelled':
                if row and not row['deleted_at']:
                    conn.execute('UPDATE events SET deleted_at=NOW(),google_etag=%s WHERE event_id=%s',(item.get('etag'),row['event_id']))
                    counts['deleted']+=1
                continue
            if item.get('recurrence') or item.get('recurringEventId'):
                counts['skipped']+=1
                continue
            if row and row['deleted_at']: continue
            try: fields=_remote_fields(item)
            except (KeyError,ValueError):
                counts['skipped']+=1
                continue
            if fields['end_at']<=fields['start_at']:
                counts['skipped']+=1
                continue
            if not row:
                conn.execute("""INSERT INTO events(title,start_at,end_at,source,memo,google_event_id,google_etag,sync_fingerprint,all_day,creator_name,creator_color)
                    VALUES (%(title)s,%(start_at)s,%(end_at)s,'google',%(memo)s,%(gid)s,%(etag)s,%(fp)s,%(all_day)s,'Google','#4285f4')""",
                    {**fields,'gid':gid,'etag':item.get('etag'),'fp':fingerprint(fields)})
                counts['pulled']+=1
            elif item.get('etag')!=row['google_etag']:
                if row['sync_fingerprint'] and fingerprint(row)!=row['sync_fingerprint']:
                    counts['conflicts']+=1
                conn.execute("""UPDATE events SET title=%(title)s,start_at=%(start_at)s,end_at=%(end_at)s,memo=%(memo)s,
                    all_day=%(all_day)s,google_etag=%(etag)s,sync_fingerprint=%(fp)s WHERE event_id=%(id)s""",
                    {**fields,'etag':item.get('etag'),'fp':fingerprint(fields),'id':row['event_id']})
                counts['updated']+=1
        rows=conn.execute('SELECT * FROM events ORDER BY event_id FOR UPDATE').fetchall()
        for row in rows:
            gid=row['google_event_id']
            if row['deleted_at']:
                if not gid: continue
                res=client.delete(GOOGLE_CALENDAR_EVENTS_URL+'/'+quote(gid,safe=''),headers={'If-Match':row['google_etag']} if row['google_etag'] else {})
                if res.status_code==412:
                    counts['conflicts']+=1
                    # A concurrently changed Google event wins over a local deletion.
                    latest=client.get(GOOGLE_CALENDAR_EVENTS_URL+'/'+quote(gid,safe=''))
                    latest.raise_for_status()
                    fields=_remote_fields(latest.json())
                    conn.execute("""UPDATE events SET title=%(title)s,start_at=%(start_at)s,end_at=%(end_at)s,memo=%(memo)s,
                      all_day=%(all_day)s,deleted_at=NULL,google_etag=%(etag)s,sync_fingerprint=%(fp)s WHERE event_id=%(id)s""",
                      {**fields,'etag':latest.json().get('etag'),'fp':fingerprint(fields),'id':row['event_id']})
                    continue
                if res.status_code not in (404,410): res.raise_for_status()
                conn.execute('UPDATE events SET google_event_id=NULL,google_etag=NULL WHERE event_id=%s',(row['event_id'],))
                counts['deleted']+=1
                continue
            fp=fingerprint(row)
            if gid and fp==row['sync_fingerprint']: continue
            body=_to_google_event_body(row)
            if gid:
                res=client.patch(GOOGLE_CALENDAR_EVENTS_URL+'/'+quote(gid,safe=''),json=body,headers={'If-Match':row['google_etag']} if row['google_etag'] else {})
                if res.status_code in (404,410):
                    conn.execute('UPDATE events SET deleted_at=NOW() WHERE event_id=%s',(row['event_id'],));counts['deleted']+=1;continue
            else:
                body['id']='f'+hashlib.sha256((team+':'+str(row['event_id'])).encode()).hexdigest()[:40]
                body['extendedProperties']={'private':{'flowday_team':team,'flowday_event':str(row['event_id'])}}
                res=client.post(GOOGLE_CALENDAR_EVENTS_URL,json=body)
                if res.status_code==409:
                    res=client.get(GOOGLE_CALENDAR_EVENTS_URL+'/'+body['id'])
            if res.status_code==412:
                counts['conflicts']+=1
                continue
            res.raise_for_status(); saved=res.json()
            conn.execute('UPDATE events SET google_event_id=%s,google_etag=%s,sync_fingerprint=%s WHERE event_id=%s',
                         (saved['id'],saved.get('etag'),fp,row['event_id']))
            counts['pushed']+=1
    return counts
