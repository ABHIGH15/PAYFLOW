from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app import models  # noqa: F401 - ensures SQLAlchemy registers all table models
from app.config import settings
from app.database import Base, engine, get_db
from app.routes import customers, dashboard, merchants, payments

STATIC_DIR = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Create missing tables on startup (not a substitute for database migrations)
    Base.metadata.create_all(bind=engine)
    if engine.dialect.name == "postgresql":
        with engine.begin() as conn:
            conn.execute(
                text("ALTER TABLE webhook_events ALTER COLUMN payment_id DROP NOT NULL")
            )
            conn.execute(
                text("ALTER TABLE webhook_events ADD COLUMN IF NOT EXISTS entity_id VARCHAR(32)")
            )
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.2.0",
    description="Learning-friendly simulated payment platform and Control Center.",
    lifespan=lifespan,
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/health", tags=["Health"])
def health_check(db: Session = Depends(get_db)) -> dict[str, str]:
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection failed.",
        ) from exc

    return {"status": "ok", "database": "connected"}


app.include_router(dashboard.router)
app.include_router(merchants.router)
app.include_router(customers.router)
app.include_router(payments.router)
