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
from app.services.webhook_service import send_payment_webhook

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

router = APIRouter(tags=["Dashboard"])


def _render_dashboard_page(
    request: Request,
    session: dict,
    template_name: str,
    page_title: str,
    page_subtitle: str,
    active_page: str,
):
    return templates.TemplateResponse(
        request=request,
        name=template_name,
        context={
            "app_name": settings.app_name,
            "page_title": page_title,
            "page_subtitle": page_subtitle,
            "active_page": active_page,
            "username": session["u"],
            "csrf_token": session["csrf"],
        },
    )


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
    return _render_dashboard_page(
        request,
        session,
        "overview.html",
        "Overview",
        "Simulated payment operations & automation monitoring",
        "overview",
    )


@router.get("/ui/merchants", response_class=HTMLResponse)
def merchants_page(
    request: Request,
    session: dict = Depends(require_dashboard_page),
):
    return _render_dashboard_page(
        request,
        session,
        "merchants.html",
        "Merchants",
        "Create, search, and inspect merchant accounts",
        "merchants",
    )


@router.get("/ui/customers", response_class=HTMLResponse)
def customers_page(
    request: Request,
    session: dict = Depends(require_dashboard_page),
):
    return _render_dashboard_page(
        request,
        session,
        "customers.html",
        "Customers",
        "Create customers linked to merchants and inspect payment history",
        "customers",
    )


@router.get("/ui/payments", response_class=HTMLResponse)
def payments_page(
    request: Request,
    session: dict = Depends(require_dashboard_page),
):
    return _render_dashboard_page(
        request,
        session,
        "payments.html",
        "Payment Simulator",
        "Simulate succeeded or failed transactions and inspect generated webhook events",
        "payments",
    )


@router.get("/ui/automation", response_class=HTMLResponse)
def automation_page(
    request: Request,
    session: dict = Depends(require_dashboard_page),
):
    return _render_dashboard_page(
        request,
        session,
        "automation.html",
        "Automation Center",
        "Trigger synthetic payment events and monitor webhook deliveries to n8n",
        "automation",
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
                "entity_id": e.entity_id or e.payment_id,
                "event_type": e.event_type,
                "delivery_status": e.delivery_status,
                "http_status_code": e.http_status_code,
                "error_message": e.error_message,
                "created_at": e.created_at.isoformat(),
            }
            for e in recent_events
        ],
    }


@router.get("/api/merchants/{merchant_id}")
def merchant_detail(
    merchant_id: str,
    db: Session = Depends(get_db),
    _session: dict = Depends(require_dashboard_api),
) -> dict:
    merchant = db.get(Merchant, merchant_id)
    if not merchant:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Merchant '{merchant_id}' not found.",
        )

    customers = list(
        db.scalars(
            select(Customer)
            .where(Customer.merchant_id == merchant_id)
            .order_by(Customer.created_at.desc())
        )
    )
    payments = list(
        db.scalars(
            select(Payment)
            .where(Payment.merchant_id == merchant_id)
            .order_by(Payment.created_at.desc())
        )
    )

    return {
        "merchant": {
            "id": merchant.id,
            "name": merchant.name,
            "email": merchant.email,
            "created_at": merchant.created_at.isoformat(),
        },
        "customers": [
            {
                "id": c.id,
                "name": c.name,
                "email": c.email,
                "created_at": c.created_at.isoformat(),
            }
            for c in customers
        ],
        "payments": [
            {
                "id": p.id,
                "customer_id": p.customer_id,
                "amount": p.amount,
                "currency": p.currency,
                "status": p.status,
                "description": p.description,
                "failure_reason": p.failure_reason,
                "created_at": p.created_at.isoformat(),
            }
            for p in payments
        ],
    }


@router.get("/api/customers/{customer_id}")
def customer_detail(
    customer_id: str,
    db: Session = Depends(get_db),
    _session: dict = Depends(require_dashboard_api),
) -> dict:
    customer = db.get(Customer, customer_id)
    if not customer:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Customer '{customer_id}' not found.",
        )

    merchant = db.get(Merchant, customer.merchant_id)
    payments = list(
        db.scalars(
            select(Payment)
            .where(Payment.customer_id == customer_id)
            .order_by(Payment.created_at.desc())
        )
    )

    return {
        "customer": {
            "id": customer.id,
            "merchant_id": customer.merchant_id,
            "merchant_name": merchant.name if merchant else customer.merchant_id,
            "name": customer.name,
            "email": customer.email,
            "created_at": customer.created_at.isoformat(),
        },
        "payments": [
            {
                "id": p.id,
                "amount": p.amount,
                "currency": p.currency,
                "status": p.status,
                "description": p.description,
                "failure_reason": p.failure_reason,
                "created_at": p.created_at.isoformat(),
            }
            for p in payments
        ],
    }


@router.get("/api/payments/{payment_id}")
def payment_detail(
    payment_id: str,
    db: Session = Depends(get_db),
    _session: dict = Depends(require_dashboard_api),
) -> dict:
    payment = db.get(Payment, payment_id)
    if not payment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Payment '{payment_id}' not found.",
        )

    merchant = db.get(Merchant, payment.merchant_id)
    customer = db.get(Customer, payment.customer_id)
    events = list(
        db.scalars(
            select(WebhookEvent)
            .where(WebhookEvent.payment_id == payment_id)
            .order_by(WebhookEvent.created_at.desc())
        )
    )

    return {
        "payment": {
            "id": payment.id,
            "merchant_id": payment.merchant_id,
            "merchant_name": merchant.name if merchant else payment.merchant_id,
            "customer_id": payment.customer_id,
            "customer_name": customer.name if customer else payment.customer_id,
            "amount": payment.amount,
            "currency": payment.currency,
            "status": payment.status,
            "description": payment.description,
            "failure_reason": payment.failure_reason,
            "created_at": payment.created_at.isoformat(),
        },
        "webhook_events": [
            {
                "id": e.id,
                "event_type": e.event_type,
                "delivery_status": e.delivery_status,
                "http_status_code": e.http_status_code,
                "error_message": e.error_message,
                "created_at": e.created_at.isoformat(),
            }
            for e in events
        ],
    }


@router.get("/api/webhook-events")
def list_webhook_events(
    db: Session = Depends(get_db),
    _session: dict = Depends(require_dashboard_api),
) -> dict:
    events = list(
        db.scalars(select(WebhookEvent).order_by(WebhookEvent.created_at.desc()).limit(50))
    )
    return {
        "webhook_configured": bool(settings.n8n_webhook_url),
        "events": [
            {
                "id": e.id,
                "payment_id": e.payment_id,
                "entity_id": e.entity_id or e.payment_id,
                "event_type": e.event_type,
                "delivery_status": e.delivery_status,
                "http_status_code": e.http_status_code,
                "error_message": e.error_message,
                "created_at": e.created_at.isoformat(),
            }
            for e in events
        ],
    }


@router.post("/api/automation/test", status_code=status.HTTP_201_CREATED)
def run_test_automation(
    db: Session = Depends(get_db),
    _session: dict = Depends(require_dashboard_api),
) -> dict:
    """Create a synthetic failed payment and trigger the existing webhook pipeline."""
    merchant = db.scalar(
        select(Merchant).where(Merchant.email == "automation-demo@payflow.example")
    )
    if not merchant:
        merchant = Merchant(
            name="PayFlow Demo Store",
            email="automation-demo@payflow.example",
        )
        db.add(merchant)
        db.commit()
        db.refresh(merchant)

    customer = db.scalar(
        select(Customer).where(
            Customer.merchant_id == merchant.id,
            Customer.email == "alex.rivera@example.com",
        )
    )
    if not customer:
        customer = Customer(
            merchant_id=merchant.id,
            name="Alex Rivera",
            email="alex.rivera@example.com",
        )
        db.add(customer)
        db.commit()
        db.refresh(customer)

    payment = Payment(
        merchant_id=merchant.id,
        customer_id=customer.id,
        amount=4999,
        currency="USD",
        status="failed",
        description="Synthetic n8n automation test",
        failure_reason="insufficient_funds",
    )
    db.add(payment)
    db.commit()
    db.refresh(payment)

    event = send_payment_webhook(payment, db)

    return {
        "payment": {
            "id": payment.id,
            "merchant_id": payment.merchant_id,
            "customer_id": payment.customer_id,
            "amount": payment.amount,
            "currency": payment.currency,
            "status": payment.status,
            "failure_reason": payment.failure_reason,
            "created_at": payment.created_at.isoformat(),
        },
        "webhook_event": {
            "id": event.id,
            "payment_id": event.payment_id,
            "event_type": event.event_type,
            "delivery_status": event.delivery_status,
            "http_status_code": event.http_status_code,
            "error_message": event.error_message,
            "created_at": event.created_at.isoformat(),
        },
    }
