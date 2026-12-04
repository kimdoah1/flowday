"""Resolve workspace before any data route; service tokens have narrow scopes."""
import hmac
import os
import re
from starlette.responses import JSONResponse
from app.workspaces import enabled, identity, registry, resolve_session, digest


async def workspace_access(request, call_next):
    if not enabled() or not request.url.path.startswith('/api/'):
        return await call_next(request)
    path=request.url.path
    public=(path in {'/api/health','/api/workspaces/mode','/api/workspaces'} or
            re.fullmatch(r'/api/workspaces/invites/[^/]+(?:/join)?',path) or
            re.fullmatch(r'/api/workspaces/[0-9a-f-]+/login',path))
    value=None
    worker_token=request.headers.get('X-Worker-Token','')
    bot_token=request.headers.get('X-Bot-Token','')
    if worker_token:
        expected=os.getenv('WORKER_API_TOKEN','')
        if not expected or not hmac.compare_digest(expected,worker_token):
            return JSONResponse({'detail':'Invalid service credentials'},status_code=401)
        if not ((path=='/api/meetings' and request.method=='GET') or
                (re.fullmatch(r'/api/meetings/\d+/result',path) and request.method=='POST')):
            return JSONResponse({'detail':'Worker route only'},status_code=403)
        value={'service':'worker'}
    elif bot_token:
        with registry() as conn:
            row=conn.execute('''SELECT w.id AS workspace_id,w.schema_name,w.name AS workspace_name
              FROM public.service_tokens s JOIN public.workspaces w ON w.id=s.workspace_id WHERE s.token_hash=%s''',(digest(bot_token),)).fetchone()
        if not row: return JSONResponse({'detail':'Invalid service credentials'},status_code=401)
        if (request.method,path) not in {('POST','/api/ai/extract'),('POST','/api/proposals'),('GET','/api/events'),('GET','/api/proposals')}:
            return JSONResponse({'detail':'Bot route only'},status_code=403)
        value={**row,'service':'bot','name':'Discord','color':'#5865f2'}
    else:
        value=resolve_session(request.cookies.get('flowday_session'))
        if not value and not public:
            return JSONResponse({'detail':'캘린더에 먼저 로그인해 주세요.'},status_code=401)
        selected=request.headers.get('X-Workspace-ID') or request.query_params.get('workspace')
        if value and selected and not public and selected!=str(value['workspace_id']):
            return JSONResponse({'detail':'다른 탭에서 캘린더가 변경되었습니다. 새로고침 후 다시 로그인해 주세요.'},status_code=409)
        if path.endswith('/result') or (path=='/api/meetings' and request.method=='GET'):
            return JSONResponse({'detail':'Worker route only'},status_code=403)
        # Non-simple header prevents cross-origin form submissions, including login CSRF.
        if request.method not in {'GET','HEAD','OPTIONS'} and request.headers.get('X-Flowday-Request')!='1':
            return JSONResponse({'detail':'요청 출처를 확인할 수 없습니다.'},status_code=403)
    token=identity.set(value)
    try: return await call_next(request)
    finally: identity.reset(token)
