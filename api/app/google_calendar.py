"""Google OAuth 2.0 및 Google Calendar 수동 동기화 헬퍼."""
from datetime import datetime, timedelta, timezone
import os
from urllib.parse import urlencode
import httpx
from .db import connect

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"
GOOGLE_CALENDAR_EVENTS_URL = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
GOOGLE_SCOPES = "https://www.googleapis.com/auth/calendar.events https://www.googleapis.com/auth/userinfo.email"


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

        email = ""
        access_token = tokens.get("access_token", "")
        if access_token:
            info_res = client.get(
                GOOGLE_USERINFO_URL,
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if info_res.status_code == 200:
                email = info_res.json().get("email", "")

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
            row = conn.execute("SELECT email FROM google_credentials WHERE id = 1").fetchone()
        if not row:
            return {"configured": configured, "connected": False, "email": ""}
        return {
            "configured": configured,
            "connected": True,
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
    return {
        "summary": event_row["title"],
        "description": event_row.get("memo") or "",
        "start": {"dateTime": start_iso, "timeZone": "Asia/Seoul"},
        "end": {"dateTime": end_iso, "timeZone": "Asia/Seoul"},
    }


def sync_google_calendar() -> dict[str, int]:
    token = get_valid_access_token()
    if not token:
        raise ValueError("Google 캘린더가 연동되어 있지 않습니다.")

    with connect() as conn:
        unsynced = conn.execute(
            "SELECT * FROM events WHERE google_event_id IS NULL ORDER BY start_at, event_id"
        ).fetchall()

    pushed = 0
    with httpx.Client(timeout=10.0) as client:
        for ev in unsynced:
            res = client.post(
                GOOGLE_CALENDAR_EVENTS_URL,
                headers={"Authorization": f"Bearer {token}"},
                json=_to_google_event_body(ev),
            )
            res.raise_for_status()
            google_event_id = res.json().get("id")
            if google_event_id:
                with connect() as conn:
                    conn.execute(
                        "UPDATE events SET google_event_id = %s WHERE event_id = %s",
                        (google_event_id, ev["event_id"]),
                    )
                pushed += 1

    return {"pushed": pushed}