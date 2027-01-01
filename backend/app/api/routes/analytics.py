from typing import Dict, Any
from fastapi import APIRouter, HTTPException, Depends
from app.core.security import require_recruiter
from app.database.connection import db
from app.services.analytics_service import analytics_service

router = APIRouter(prefix="/api/analytics", tags=["analytics"])

@router.get("/recruiter/{job_id}")
async def get_recruiter_analytics(
    job_id: str,
    current_user: Dict[str, Any] = Depends(require_recruiter),
):
    job = await db.jobs.find_one({"_id": job_id})
    if job:
        job_org = (job.get("organization") or "Default").strip()
        user_org = (current_user.get("organization") or "Independent").strip()
        if job_org not in (user_org, "Default"):
            raise HTTPException(status_code=403, detail="Access denied: job belongs to a different organization.")
    return await analytics_service.get_recruiter_analytics(job_id)

