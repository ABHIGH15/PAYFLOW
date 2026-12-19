from pathlib import Path

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth import (
    LOGIN_CSRF_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    SESSION_TTL_SECONDS,
    create_login_csrf_pair,
    create_session_token,
    ensure_auth_configured,
    get_session,
    is_https_request,
    require_dashboard_api,
    require_dashboard_page,
    verify_csrf_header,
    verify_login_credentials,
    verify_login_csrf,
)
from app.config import settings
from app.database import get_db
from app.models import Customer, Merchant, Payment, WebhookEvent

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

router = APIRouter(tags=["Dashboard"])


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    if get_session(request):
        return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)

    cookie_token, form_csrf = create_login_csrf_pair()
    response = templates.TemplateResponse(
        request=request,
        name="login.html",
        context={
            "app_name": settings.app_name,
            "csrf_token": form_csrf,
            "error": None,
            "auth_ready": bool(settings.dashboard_username and settings.dashboard_password),
        },
    )
    response.set_cookie(
        key=LOGIN_CSRF_COOKIE_NAME,
        value=cookie_token,
        httponly=True,
        samesite="lax",
        secure=is_https_request(request),
        max_age=1800,
    )
    return response


@router.post("/login", response_class=HTMLResponse)
def login_submit(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    csrf_token: str = Form(...),
):
    ensure_auth_configured()

    if not verify_login_csrf(request, csrf_token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid login form token. Refresh the page and try again.",
        )

    if not verify_login_credentials(username, password):
        cookie_token, form_csrf = create_login_csrf_pair()
        response = templates.TemplateResponse(
            request=request,
            name="login.html",
            context={
                "app_name": settings.app_name,
                "csrf_token": form_csrf,
                "error": "Invalid username or password.",
                "auth_ready": True,
            },
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
        response.set_cookie(
            key=LOGIN_CSRF_COOKIE_NAME,
            value=cookie_token,
            httponly=True,
            samesite="lax",
            secure=is_https_request(request),
            max_age=1800,
        )
        return response

    session_token, _csrf = create_session_token(username)
    redirect = RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
    redirect.delete_cookie(LOGIN_CSRF_COOKIE_NAME)
    redirect.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=session_token,
        httponly=True,
        samesite="lax",
        secure=is_https_request(request),
        max_age=SESSION_TTL_SECONDS,
    )
    return redirect


@router.post("/logout")
def logout(request: Request, csrf_token: str = Form(default="")):
    session = get_session(request)
    if session:
        # Allow either HTML form csrf_token or X-CSRF-Token header
        expected = session.get("csrf", "")
        if csrf_token:
            import secrets

            if not expected or not secrets.compare_digest(csrf_token, expected):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Invalid CSRF token.",
                )
        else:
            verify_csrf_header(request, session)

    redirect = RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)
    redirect.delete_cookie(SESSION_COOKIE_NAME)
    return redirect


@router.get("/", response_class=HTMLResponse)
def overview_page(
    request: Request,
    session: dict = Depends(require_dashboard_page),
):
    return templates.TemplateResponse(
        request=request,
        name="overview.html",
        context={
            "app_name": settings.app_name,
            "page_title": "Overview",
            "active_page": "overview",
            "username": session["u"],
            "csrf_token": session["csrf"],
        },
    )


@router.get("/api/overview")
def overview_data(
    db: Session = Depends(get_db),
    _session: dict = Depends(require_dashboard_api),
) -> dict:
    db_connected = True
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        db_connected = False

    total_merchants = db.scalar(select(func.count(Merchant.id))) or 0
    total_customers = db.scalar(select(func.count(Customer.id))) or 0
    total_payments = db.scalar(select(func.count(Payment.id))) or 0
    succeeded_payments = (
        db.scalar(select(func.count(Payment.id)).where(Payment.status == "succeeded")) or 0
    )
    failed_payments = (
        db.scalar(select(func.count(Payment.id)).where(Payment.status == "failed")) or 0
    )

    recent_payments = list(
        db.scalars(select(Payment).order_by(Payment.created_at.desc()).limit(8))
    )
    recent_events = list(
        db.scalars(select(WebhookEvent).order_by(WebhookEvent.created_at.desc()).limit(8))
    )

    return {
        "health": {
            "api": "ok",
            "database": "connected" if db_connected else "disconnected",
            "webhook_configured": bool(settings.n8n_webhook_url),
        },
        "kpis": {
            "total_merchants": total_merchants,
            "total_customers": total_customers,
            "total_payments": total_payments,
            "succeeded_payments": succeeded_payments,
            "failed_payments": failed_payments,
        },
        "recent_payments": [
            {
                "id": p.id,
                "merchant_id": p.merchant_id,
                "customer_id": p.customer_id,
                "amount": p.amount,
                "currency": p.currency,
                "status": p.status,
                "description": p.description,
                "failure_reason": p.failure_reason,
                "created_at": p.created_at.isoformat(),
            }
            for p in recent_payments
        ],
        "recent_webhook_events": [
            {
                "id": e.id,
                "payment_id": e.payment_id,
                "event_type": e.event_type,
                "delivery_status": e.delivery_status,
                "http_status_code": e.http_status_code,
                "error_message": e.error_message,
                "created_at": e.created_at.isoformat(),
            }
            for e in recent_events
        ],
    }
