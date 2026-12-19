import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPBasic, HTTPBasicCredentials

from app.config import settings

SESSION_COOKIE_NAME = "payflow_session"
LOGIN_CSRF_COOKIE_NAME = "payflow_login_csrf"
SESSION_TTL_SECONDS = 60 * 60 * 12  # 12 hours
STATE_CHANGING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

_basic_security = HTTPBasic(auto_error=False)


def auth_is_configured() -> bool:
    return bool(settings.dashboard_username and settings.dashboard_password)


def ensure_auth_configured() -> None:
    if not auth_is_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication is not configured. Set DASHBOARD_USERNAME and DASHBOARD_PASSWORD.",
        )


def verify_login_credentials(username: str, password: str) -> bool:
    if not auth_is_configured():
        return False
    assert settings.dashboard_username is not None
    assert settings.dashboard_password is not None
    user_ok = secrets.compare_digest(username, settings.dashboard_username)
    pass_ok = secrets.compare_digest(password, settings.dashboard_password)
    return user_ok and pass_ok


def is_https_request(request: Request) -> bool:
    forwarded_proto = request.headers.get("x-forwarded-proto", "")
    return forwarded_proto.split(",")[0].strip().lower() == "https" or request.url.scheme == "https"


def _sign(data: bytes) -> str:
    digest = hmac.new(
        settings.session_secret.encode("utf-8"),
        data,
        hashlib.sha256,
    ).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii")


def _encode_signed_payload(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    body = base64.urlsafe_b64encode(raw).decode("ascii")
    sig = _sign(body.encode("ascii"))
    return f"{body}.{sig}"


def _decode_signed_payload(token: str | None) -> dict[str, Any] | None:
    if not token or "." not in token:
        return None
    try:
        body, sig = token.split(".", 1)
        expected_sig = _sign(body.encode("ascii"))
        if not secrets.compare_digest(sig, expected_sig):
            return None
        payload = json.loads(base64.urlsafe_b64decode(body.encode("ascii")))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


def create_session_token(username: str) -> tuple[str, str]:
    csrf_token = secrets.token_urlsafe(32)
    payload = {
        "u": username,
        "csrf": csrf_token,
        "exp": int(time.time()) + SESSION_TTL_SECONDS,
    }
    return _encode_signed_payload(payload), csrf_token


def create_login_csrf_pair() -> tuple[str, str]:
    """Generate a signed cookie token and matching form token for /login."""
    csrf_token = secrets.token_urlsafe(32)
    cookie_token = _encode_signed_payload(
        {"csrf": csrf_token, "exp": int(time.time()) + 1800}
    )
    return cookie_token, csrf_token


def verify_login_csrf(request: Request, form_csrf_token: str) -> bool:
    cookie_token = request.cookies.get(LOGIN_CSRF_COOKIE_NAME)
    payload = _decode_signed_payload(cookie_token)
    if not payload:
        return False
    expected = payload.get("csrf", "")
    return bool(expected and form_csrf_token and secrets.compare_digest(form_csrf_token, expected))


def get_session(request: Request) -> dict[str, Any] | None:
    return _decode_signed_payload(request.cookies.get(SESSION_COOKIE_NAME))


def verify_csrf_header(request: Request, session: dict[str, Any]) -> None:
    if request.method in STATE_CHANGING_METHODS:
        header_token = request.headers.get("X-CSRF-Token", "")
        expected = session.get("csrf", "")
        if not header_token or not expected or not secrets.compare_digest(header_token, expected):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Missing or invalid CSRF token.",
            )


def require_dashboard_page(request: Request) -> dict[str, Any]:
    ensure_auth_configured()
    session = get_session(request)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_303_SEE_OTHER,
            headers={"Location": "/login"},
        )
    return session


def require_dashboard_api(request: Request) -> dict[str, Any]:
    ensure_auth_configured()
    session = get_session(request)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please log in to the dashboard.",
        )
    verify_csrf_header(request, session)
    return session


def require_api_auth(
    request: Request,
    credentials: HTTPBasicCredentials | None = Depends(_basic_security),
) -> str:
    """
    Protect business API routes (/merchants, /customers, /payments).

    - Browser sessions authenticate via HTTP-only cookie + X-CSRF-Token on writes.
    - Programmatic clients (curl / Swagger UI) can use HTTP Basic credentials.
    """
    ensure_auth_configured()
    session = get_session(request)
    if session:
        verify_csrf_header(request, session)
        return str(session["u"])

    if credentials and verify_login_credentials(credentials.username, credentials.password):
        return credentials.username

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required.",
        headers={"WWW-Authenticate": 'Basic realm="PayFlow API"'},
    )
