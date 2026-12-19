"""
FaceTrack Pro - Main FastAPI Application
"""

import asyncio
import logging
from contextlib import asynccontextmanager
from logging.handlers import RotatingFileHandler

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api import admin, auth, liveness_ws, recognize_ws
from app.api import signup as signup_api
from app.config import FRONTEND_DIR, LOGS_DIR, settings
from app.core.redis_state import redis_client
from app.core.request_limits import RequestProtectionMiddleware
from app.db.database import engine, init_db

logger = logging.getLogger("app")

CSP = (
    "default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; "
    "connect-src 'self' ws: wss:; style-src 'self'; script-src 'self'; "
    "frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
)


def setup_logging() -> None:
    root = logging.getLogger()
    if root.handlers:  # already configured (pytest, uvicorn --reload, ...)
        return
    logging.basicConfig(
        level=settings.LOG_LEVEL.upper(),
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
    )
    file_handler = RotatingFileHandler(
        LOGS_DIR / "facetrack.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root.addHandler(file_handler)


# === Lifespan (startup & shutdown) ===
@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    logger.info(
        "Starting %s v%s (debug=%s)", settings.APP_NAME, settings.APP_VERSION, settings.DEBUG
    )
    init_db()
    if not settings.ADMIN_PASSWORD:
        logger.warning("ADMIN_PASSWORD is not set: no bootstrap Owner will be created")
    if settings.PRELOAD_MODELS:
        try:
            from app.core.face_recognition import get_recognizer

            await asyncio.to_thread(get_recognizer)
        except Exception:
            logger.exception("Could not preload the face model (will retry on first use)")

    yield

    engine.dispose()
    logger.info("Shutting down %s", settings.APP_NAME)


# === FastAPI App ===
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="AI-powered face recognition attendance system with liveness detection",
    docs_url="/docs" if settings.DEBUG else None,
    redoc_url="/redoc" if settings.DEBUG else None,
    openapi_url="/openapi.json" if settings.DEBUG else None,
    lifespan=lifespan,
)

# === Middleware ===
app.add_middleware(RequestProtectionMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Permissions-Policy", "camera=(self), microphone=()")
    if request.url.path.startswith("/static"):
        response.headers.setdefault("Content-Security-Policy", CSP)
    return response


# === Routers ===
app.include_router(auth.router)
app.include_router(signup_api.router)
app.include_router(admin.router)
app.include_router(liveness_ws.router)
app.include_router(recognize_ws.router)

# === Static Files (Frontend) ===
app.mount("/static", StaticFiles(directory=FRONTEND_DIR, html=True), name="static")


# === Routes ===
@app.get("/", include_in_schema=False)
async def root():
    """Send visitors to the web UI."""
    return RedirectResponse(url="/static/index.html")


@app.get("/api/v1/info", tags=["API"])
async def info():
    """API information."""
    return {
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "status": "running",
        "docs": "/docs" if settings.DEBUG else None,
        "health": "/health",
    }


@app.get("/health", tags=["Health"])
async def health_check():
    """Liveness check: the application process is responding."""
    return {"status": "healthy", "app": settings.APP_NAME, "version": settings.APP_VERSION}


@app.get("/ready", tags=["Health"])
async def readiness_check():
    """Readiness check for database and configured shared state services."""
    checks = {"database": "healthy", "redis": "not_configured"}
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        logger.exception("Readiness check failed: database unavailable")
        checks["database"] = "unavailable"

    client = redis_client()
    if client is not None:
        try:
            client.ping()
            checks["redis"] = "healthy"
        except RedisError:
            logger.exception("Readiness check failed: Redis unavailable")
            checks["redis"] = "unavailable"
        finally:
            client.close()

    ready = all(value in {"healthy", "not_configured"} for value in checks.values())
    return JSONResponse(
        status_code=200 if ready else 503,
        content={"status": "ready" if ready else "not_ready", "checks": checks},
    )


@app.get("/api/v1/ping", tags=["API"])
async def ping():
    """Ping endpoint for API testing."""
    return {"message": "pong"}


# === Entry point ===
if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host=settings.HOST, port=settings.PORT, reload=settings.DEBUG)
