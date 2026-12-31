"""FastAPI application entry point for MediBridge modular monolith."""

from contextlib import asynccontextmanager
import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.core.audit import set_request_id
from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.core.exceptions import register_exception_handlers
from app.core.storage import PrivateFileStorage
from app.modules.auth.router import router as auth_router
from app.modules.customers.router import (
    admin_router as customers_admin_router,
    router as customers_router,
)
from app.modules.deliveries.router import router as deliveries_router
from app.modules.deliveries.ws import ws_router
from app.modules.fulfilment.router import router as fulfilment_router
from app.modules.inventory.router import router as inventory_router
from app.modules.medicines.router import router as medicines_router
from app.modules.notifications.router import router as notifications_router
from app.modules.orders.router import router as orders_router
from app.modules.partners.router import router as partners_router
from app.modules.payments.router import router as payments_router
from app.modules.prescriptions.router import router as prescriptions_router
from app.modules.procurement.router import router as procurement_router
from app.modules.reports.router import router as reports_router


logger = logging.getLogger("medibridge.main")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Verify runtime safety settings on startup without blocking boot."""
    cfg = get_settings()
    if cfg.is_production and "dev-only" in cfg.jwt_secret_key:
        logger.warning("Production environment active with development JWT secret key.")
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        openapi_url=f"{settings.api_v1_prefix}/openapi.json",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_origin_regex=settings.cors_origin_regex,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Total-Pages", "Content-Disposition"],
    )

    register_exception_handlers(app)

    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
        set_request_id(rid)
        try:
            response = await call_next(request)
        finally:
            set_request_id(None)
        response.headers["X-Request-ID"] = rid
        return response

    @app.get("/health", tags=["system"])
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "medibridge-api"}

    @app.get("/health/db", tags=["system"])
    async def health_db():
        storage_ok = False
        try:
            base = PrivateFileStorage().base_dir
            storage_ok = base.exists() and base.is_dir()
        except Exception:
            storage_ok = False

        alembic_rev: str | None = None
        try:
            async with AsyncSessionLocal() as session:
                await session.execute(text("SELECT 1"))
                try:
                    alembic_rev = await session.scalar(
                        text("SELECT version_num FROM alembic_version LIMIT 1")
                    )
                except Exception:
                    alembic_rev = None
            return {
                "status": "ok" if storage_ok else "degraded",
                "database": "connected",
                "alembic_version": alembic_rev,
                "storage_ready": storage_ok,
            }
        except Exception as exc:
            logger.exception("Health DB check failed: %s", exc)
            return JSONResponse(
                status_code=503,
                content={
                    "status": "error",
                    "database": "disconnected",
                    "storage_ready": storage_ok,
                },
            )

    prefix = settings.api_v1_prefix
    app.include_router(auth_router, prefix=prefix)
    app.include_router(customers_router, prefix=prefix)
    app.include_router(customers_admin_router, prefix=prefix)
    app.include_router(medicines_router, prefix=prefix)
    app.include_router(inventory_router, prefix=prefix)
    app.include_router(orders_router, prefix=prefix)
    app.include_router(prescriptions_router, prefix=prefix)
    app.include_router(partners_router, prefix=prefix)
    app.include_router(procurement_router, prefix=prefix)
    app.include_router(fulfilment_router, prefix=prefix)
    app.include_router(deliveries_router, prefix=prefix)
    app.include_router(payments_router, prefix=prefix)
    app.include_router(notifications_router, prefix=prefix)
    app.include_router(reports_router, prefix=prefix)
    app.include_router(ws_router, prefix=prefix)

    return app


app = create_app()
