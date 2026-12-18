import logging

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pymongo.database import Database
from pymongo.errors import PyMongoError

from app.database.mongo import get_db
from app.config import get_settings
from app.services.smtp_email import EmailDeliveryError, test_smtp_connection


router = APIRouter(tags=["health"])
logger = logging.getLogger(__name__)


@router.get("/")
async def root() -> dict:
    return {
        "status": "ok",
        "docs": "/docs",
        "health": "/health",
        "database_health": "/health/db",
    }


@router.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@router.get("/health/smtp")
async def smtp_health() -> dict:
    settings = get_settings()
    configured = bool(
        settings.smtp_username
        and settings.smtp_password
        and settings.smtp_from_email
    )
    return {
        "status": "configured" if configured else "missing_configuration",
        "host": settings.smtp_host,
        "port": settings.smtp_port,
        "tls": settings.smtp_use_tls,
        "username_configured": bool(settings.smtp_username),
        "password_configured": bool(settings.smtp_password),
        "from_email_configured": bool(settings.smtp_from_email),
    }


@router.get("/health/smtp/test")
async def smtp_connection_test() -> dict:
    try:
        result = test_smtp_connection()
    except EmailDeliveryError as exc:
        return JSONResponse(
            status_code=503,
            content={"status": "delivery_failed", "detail": exc.public_detail},
        )
    return {"status": "authenticated", "result": result}


@router.get("/ready")
async def ready() -> dict:
    return {"status": "ready"}


@router.get("/api/v1/health")
async def versioned_health() -> dict:
    return {"status": "ok", "api_version": "v1"}


@router.get("/health/db", response_model=None)
def database_health(db: Database = Depends(get_db)) -> dict | JSONResponse:
    try:
        db.command("ping")
    except PyMongoError as exc:
        logger.warning("Database health check failed (%s)", type(exc).__name__)
        return JSONResponse(
            status_code=503,
            content={"status": "unhealthy", "database": db.name},
        )
    return {"status": "healthy", "database": db.name}
