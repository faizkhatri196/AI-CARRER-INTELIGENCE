import uuid
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from app.core.security import get_current_user, assert_owner
from app.database.connection import db

router = APIRouter(prefix="/api/feedback", tags=["feedback"])


class FeedbackCreateRequest(BaseModel):
    user_id: Optional[str] = None
    item_id: str
    item_type: str = Field(..., pattern="^(job_match|role_recommendation|candidate_ranking)$")
    rating: int = Field(..., ge=1, le=5)
    relevant: bool
    consent_for_eval: bool = False
    notes: Optional[str] = ""


@router.post("")
async def submit_feedback(
    req: FeedbackCreateRequest,
    current_user: dict = Depends(get_current_user),
):
    auth_user_id = assert_owner(current_user, req.user_id) if req.user_id else str(current_user["sub"])
    fb_id = str(uuid.uuid4())
    doc = {
        "feedback_id": fb_id,
        "user_id": auth_user_id,
        "item_id": req.item_id,
        "item_type": req.item_type,
        "rating": req.rating,
        "relevant": req.relevant,
        "consent_for_eval": req.consent_for_eval,
        "notes": (req.notes or "").strip(),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    await db.feedback.insert_one(doc)
    doc.pop("_id", None)
    return {"message": "Feedback recorded.", "feedback": doc}


@router.get("")
async def list_feedback(
    consented_only: bool = False,
    current_user: dict = Depends(get_current_user),
):
    auth_user_id = str(current_user["sub"])
    items = await db.feedback.find({"user_id": auth_user_id}, sort=[("created_at", -1)], limit=100)
    results = []
    for item in items:
        if consented_only and not item.get("consent_for_eval"):
            continue
        item.pop("_id", None)
        results.append(item)
    return {"count": len(results), "feedback": results}
