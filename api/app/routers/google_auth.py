"""Google Calendar OAuth 및 수동 동기화 라우터."""
import secrets
import os
from app.workspaces import identity
from urllib.parse import urlencode
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse
from ..google_calendar import (
    GooglePermissionError,
    build_google_auth_url,
    disconnect_google,
    exchange_code_for_tokens,
    get_google_connection_status,
    get_google_oauth_config,
    is_google_configured,
    sync_google_calendar,
)

router = APIRouter(prefix="/api/auth/google", tags=["google-calendar"])


@router.get("/status")
def google_status():
    return get_google_connection_status()


@router.get("/login")
def google_login():
    if not is_google_configured():
        raise HTTPException(
            status_code=503,
            detail="GOOGLE_CLIENT_ID와 GOOGLE_CLIENT_SECRET을 .env에 먼저 설정해 주세요.",
        )
    state = secrets.token_urlsafe(24)
    auth_url = build_google_auth_url(state)
    response = RedirectResponse(url=auth_url, status_code=302)
    response.set_cookie(
        key="google_oauth_state",
        value=state + ':' + str((identity.get() or {}).get('workspace_id','legacy')),
        httponly=True,
        secure=os.getenv('COOKIE_SECURE','false')=='true',
        max_age=600,
        samesite="lax",
    )
    return response


@router.get("/callback")
def google_callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
):
    frontend_url = get_google_oauth_config()["frontend_url"]
    if error:
        return RedirectResponse(url=f"{frontend_url}/?{urlencode({'google_error': error})}")

    saved_state = request.cookies.get("google_oauth_state")
    expected = (state or '') + ':' + str((identity.get() or {}).get('workspace_id','legacy'))
    if not code or not state or not saved_state or not secrets.compare_digest(saved_state,expected):
        return RedirectResponse(
            url=f"{frontend_url}/?{urlencode({'google_error': 'invalid_oauth_state'})}"
        )

    try:
        exchange_code_for_tokens(code)
    except GooglePermissionError as exc:
        return RedirectResponse(url=f"{frontend_url}/?{urlencode({'google_error': str(exc)})}")
    except Exception as exc:
        return RedirectResponse(
            url=f"{frontend_url}/?{urlencode({'google_error': 'Google 연결에 실패했습니다. 계정과 설정을 확인하세요.'})}"
        )

    response = RedirectResponse(url=f"{frontend_url}/?google_connected=1", status_code=302)
    response.delete_cookie("google_oauth_state")
    return response


@router.post("/sync")
def google_sync():
    try:
        result = sync_google_calendar()
        return {"status": "ok", **result}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Google 캘린더 응답에 실패했습니다. 연결 상태를 확인하고 다시 시도해 주세요.")


@router.post("/disconnect")
def google_disconnect():
    disconnect_google()
    return {"connected": False}