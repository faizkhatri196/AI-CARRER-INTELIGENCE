import os
import sys

# Ensure current directory is on python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# 1. Load env variables from .env
env_path = os.path.abspath(os.path.join(os.path.dirname(__file__), ".env"))
if os.path.exists(env_path):
    with open(env_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and "=" in line and not line.startswith("#"):
                key, val = line.split("=", 1)
                os.environ[key.strip()] = val.strip()

from contextlib import asynccontextmanager
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from typing import Dict, Any
import logging

from app.core.config import settings
from app.core.diagnostics import get_system_diagnostics
from app.core.middleware import RateLimitMiddleware, RequestObservabilityMiddleware
from app.core.security import get_current_user
from app.database.connection import db, DatabaseUnavailableError
from app.database.indexes import ensure_indexes
from app.api.routes import (
    auth, jobs, screening, candidates,
    resume_studio, analytics, chatbot,
    linkedin, ml_metrics, market, feedback
)
from app.api.v1 import (
    auth as v1_auth,
    automation as v1_automation,
    candidates as v1_candidates,
    jobs as v1_jobs,
    matches as v1_matches,
    models as v1_models,
    privacy as v1_privacy,
    resume_studio as v1_resume_studio,
)

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("main")

@asynccontextmanager
async def lifespan(app: FastAPI):
    await ensure_indexes(db)
    yield
    logger.info("Executing graceful shutdown: closing database clients and active connections...")
    if hasattr(db, "client") and db.client:
        try:
            db.client.close()
            logger.info("Database client closed cleanly.")
        except Exception as e:
            logger.warning(f"Error during database client shutdown: {e}")

app = FastAPI(
    title="CareerLens AI API",
    version="2.0.0",
    description="CareerLens AI — Resume Analysis, Job Compatibility, Skills-Gap Intelligence, and Talent Screening API.",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)
app.add_middleware(RateLimitMiddleware)
app.add_middleware(RequestObservabilityMiddleware)


@app.exception_handler(DatabaseUnavailableError)
async def database_unavailable_handler(request: Request, exc: DatabaseUnavailableError):
    return JSONResponse(
        status_code=503,
        content={"detail": "Database service is temporarily unavailable."},
    )

# Mount Modular Routers
app.include_router(auth.router)
app.include_router(jobs.router)
app.include_router(screening.router)
app.include_router(candidates.router)
app.include_router(resume_studio.router)
app.include_router(analytics.router)
app.include_router(chatbot.router)
app.include_router(linkedin.router)
app.include_router(ml_metrics.router)
app.include_router(market.router)
app.include_router(feedback.router)

# Mount Versioned v1 Routers (Stage 1+)
app.include_router(v1_auth.router)
app.include_router(v1_candidates.router)
app.include_router(v1_jobs.router)
app.include_router(v1_matches.router)
app.include_router(v1_models.router)
app.include_router(v1_resume_studio.router)
app.include_router(v1_automation.router)
app.include_router(v1_privacy.router)

# Root & Health Endpoints for Production Deployment
@app.get("/")
def read_root():
    return {
        "status": "CareerLens AI API is running",
        "version": settings.VERSION,
        "database_mode": "local_resilient" if db.use_local else "mongodb_live",
        "docs_url": "/docs"
    }

@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "timestamp": os.environ.get("BUILD_TIME", "2026"),
        "version": settings.VERSION
    }

@app.get("/ready")
async def readiness_check():
    try:
        user_count = await db.users.count_documents({})
        return {
            "status": "ready",
            "database": "local_explicit" if db.use_local else "connected",
            "use_local": db.use_local,
            "user_count": user_count
        }
    except Exception as e:
        return JSONResponse(
            status_code=503,
            content={
                "status": "unavailable",
                "database": "disconnected",
                "database_error": str(e),
                "use_local": False,
            },
        )

@app.get("/api/system/diagnostics")
def system_diagnostics():
    return get_system_diagnostics(db)

# Backwards-compatibility aliases for existing endpoints (authenticated)
@app.post("/api/upload")
async def legacy_upload(
    file: UploadFile = File(...),
    user_id: str = Form(default=""),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    return await candidates.upload_candidate_resume(file=file, user_id=user_id, current_user=current_user)

@app.get("/api/profile/{user_id}")
async def legacy_get_profile(
    user_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    return await candidates.get_candidate_profile(user_id=user_id, current_user=current_user)

@app.post("/api/roadmap/update")
async def legacy_roadmap_update(
    request: candidates.DynamicRoadmapRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    return await candidates.generate_personalized_roadmap(request, current_user=current_user)

if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 10000))
    uvicorn.run(app, host="0.0.0.0", port=port, reload=False)
