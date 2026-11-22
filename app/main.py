"""
FaceTrack Pro - Main FastAPI Application
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api import admin
from app.api import attendance
from app.api import liveness_ws
from app.api import recognize_ws
from app.api import signup as signup_api
from app.config import settings


# === Lifespan (startup & shutdown) ===
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan events."""
    print(f"🚀 Starting {settings.APP_NAME} v{settings.APP_VERSION}")
    print(f"📍 Debug mode: {settings.DEBUG}")
    print(f"🌐 Server: http://{settings.HOST}:{settings.PORT}")
    print(f"💾 Database: {settings.DATABASE_URL}")

    yield

    print(f"👋 Shutting down {settings.APP_NAME}")


# === FastAPI App ===
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="AI-powered face recognition attendance system with liveness detection",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)


# === CORS Middleware ===
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# === Include Routers ===
app.include_router(signup_api.router)
app.include_router(liveness_ws.router)
app.include_router(recognize_ws.router)
app.include_router(attendance.router)
app.include_router(admin.router)

# === Static Files (Frontend) ===
app.mount("/static", StaticFiles(directory="frontend"), name="static")


# === Routes ===
@app.get("/", tags=["Root"])
async def root():
    """Root endpoint — API info."""
    return {
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "status": "running",
        "docs": "/docs",
        "health": "/health",
    }


@app.get("/health", tags=["Health"])
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
    }


@app.get("/api/v1/ping", tags=["API"])
async def ping():
    """Ping endpoint for API testing."""
    return {"message": "pong"}


# === Exception Handlers ===
@app.exception_handler(404)
async def not_found_handler(request, exc):
    return JSONResponse(
        status_code=404,
        content={"error": "Not found", "path": str(request.url)},
    )


# === Entry point ===
if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG,
    )