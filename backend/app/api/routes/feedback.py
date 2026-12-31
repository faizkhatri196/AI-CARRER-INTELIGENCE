import uuid
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from app.database.connection import db

router = APIRouter(prefix="/api/feedback", tags=["feedback"])


class FeedbackCreateRequest(BaseModel):
    user_id: str
    item_id: str
    item_type: str = Field(..., pattern="^(job_match|role_recommendation|candidate_ranking)$")
    rating: int = Field(..., ge=1, le=5)
    relevant: bool
    consent_for_eval: bool = False
    notes: Optional[str] = ""


@router.post("")
async def submit_feedback(req: FeedbackCreateRequest):
    fb_id = str(uuid.uuid4())
    doc = {
        "feedback_id": fb_id,
        "user_id": req.user_id,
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
async def list_feedback(consented_only: bool = False):
    items = await db.feedback.find({}, sort=[("created_at", -1)], limit=100)
    results = []
    for item in items:
        if consented_only and not item.get("consent_for_eval"):
            continue
        item.pop("_id", None)
        results.append(item)
    return {"count": len(results), "feedback": results}
