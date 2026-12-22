"""BloodBridge FastAPI application entrypoint and AWS Lambda Mangum adapter."""

from __future__ import annotations

import uuid
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from mangum import Mangum

from app.analytics.router import router as analytics_router
from app.auth.router import router as auth_router
from app.common.config import get_settings
from app.common.db import get_store
from app.common.exceptions import register_exception_handlers
from app.common.models import MEDICAL_DISCLAIMER
from app.common.seed import seed_demo_data
from app.donors.router import router as donors_router
from app.geospatial.router import router as geospatial_router
from app.institutions.router import router as institutions_router
from app.matching.router import router as matching_router
from app.notifications.router import router as notifications_router
from app.requests.router import router as requests_router
from app.users.router import router as users_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    if settings.seed_demo_data and settings.env in ("local", "test"):
        seed_demo_data(get_store())
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="BloodBridge API",
        version="1.0.0",
        description=(
            "Intelligent Emergency Blood Donor Coordination Network — Event-driven serverless API.\n\n"
            f"**Clinical Safety Notice:** {MEDICAL_DISCLAIMER}"
        ),
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def attach_correlation_id(request: Request, call_next):
        correlation_id = request.headers.get("X-Correlation-ID", f"corr_{uuid.uuid4().hex[:12]}")
        request.state.correlation_id = correlation_id
        response = await call_next(request)
        response.headers["X-Correlation-ID"] = correlation_id
        return response

    register_exception_handlers(app)

    @app.get("/health", tags=["Health"])
    def health() -> dict:
        return {
            "status": "ok",
            "service": "bloodbridge-api",
            "env": settings.env,
            "storageBackend": settings.storage_backend,
            "version": settings.api_version,
        }

    api_v1 = APIRouter(prefix="/v1")
    api_v1.include_router(auth_router)
    api_v1.include_router(users_router)
    api_v1.include_router(donors_router)
    api_v1.include_router(institutions_router)
    api_v1.include_router(requests_router)
    api_v1.include_router(matching_router)
    api_v1.include_router(notifications_router)
    api_v1.include_router(geospatial_router)
    api_v1.include_router(analytics_router)
    app.include_router(api_v1)

    return app


app = create_app()
handler = Mangum(app, lifespan="off")
