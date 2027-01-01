from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Optional, Dict, Any
from app.core.security import get_current_user, assert_owner
from app.database.connection import db
from app.services.linkedin_service import linkedin_service

router = APIRouter(prefix="/api/linkedin", tags=["linkedin"])

class LinkedInReq(BaseModel):
    user_id: Optional[str] = None
    linkedin_text: str

@router.post("/analyze")
async def analyze_linkedin(
    request: LinkedInReq,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    auth_user_id = assert_owner(current_user, request.user_id) if request.user_id else str(current_user["sub"])
    profile = await db.profiles.find_one({"user_id": auth_user_id}, sort=[("timestamp", -1)])
    if not profile:
        raise HTTPException(status_code=404, detail="Please upload a resume first to compare your LinkedIn profile.")

    resume_text = profile.get("resume_text", "")
    resume_skills = profile.get("skills", [])

    analysis = linkedin_service.analyze_profile_vs_resume(
        request.linkedin_text, resume_text, resume_skills
    )
    return analysis

