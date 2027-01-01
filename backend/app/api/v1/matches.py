import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core.security import assert_owner, get_current_user
from app.database.connection import db
from app.domains.intelligence.matching import evaluate_candidate_job_match
from app.services.resume_parser import parse_complete_resume
from app.services.skill_inference import skill_engine
from app.services.storage_service import object_storage

router = APIRouter(prefix="/api/v1/matches", tags=["v1-matches"])


class MatchCreateRequest(BaseModel):
    job_id: Optional[str] = None
    job_title: Optional[str] = None
    job_description: Optional[str] = None
    required_skills: Optional[List[str]] = None
    preferred_skills: Optional[List[str]] = None
    min_experience_years: Optional[float] = Field(default=0.0, ge=0.0)
    education_requirements: Optional[str] = None
    location: Optional[str] = None
    country_code: Optional[str] = None
    remote: Optional[bool] = False


@router.post("")
async def create_match_v1(
    body: MatchCreateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    user_id = str(current_user["sub"])
    profile = await db.candidate_profiles.find_one({"user_id": user_id})
    if not profile:
        legacy = await db.profiles.find_one({"user_id": user_id}, sort=[("timestamp", -1)])
        if not legacy:
            raise HTTPException(
                status_code=404,
                detail="Upload a resume or complete your candidate profile before running a match.",
            )
        profile = dict(legacy)

    # Load latest extraction for education, raw_text, and formatting counts
    extraction = None
    if profile.get("latest_resume_id"):
        extraction = await db.resume_extractions.find_one({"resume_id": profile["latest_resume_id"]})
    if not extraction:
        extraction = await db.resume_extractions.find_one({"user_id": user_id}, sort=[("created_at", -1)])

    enriched_profile = dict(profile)
    raw_text = ""
    action_verb_count = 0
    metric_count = 0

    if extraction:
        if not enriched_profile.get("education") and extraction.get("education"):
            enriched_profile["education"] = extraction["education"]
        raw_text = extraction.get("raw_text") or ""
        action_verb_count = int(extraction.get("action_verb_count") or 0)
        metric_count = int(extraction.get("metric_count") or 0)

    if not raw_text and profile.get("latest_resume_id"):
        version = await db.resume_versions.find_one({"resume_id": profile["latest_resume_id"]})
        if version and version.get("object_key"):
            raw_bytes = object_storage.get_object(version["object_key"])
            if raw_bytes:
                parsed = parse_complete_resume(raw_bytes, version.get("filename", "resume.txt"))
                raw_text = parsed.raw_text
                action_verb_count = parsed.action_verb_count
                metric_count = parsed.metric_count
    if not raw_text:
        raw_text = profile.get("resume_text") or ""

    # Resolve target job (persisted job_listings / jobs OR ad-hoc)
    job_payload: Dict[str, Any] = {}
    if body.job_id:
        persisted = await db.job_listings.find_one({"external_id": body.job_id})
        if not persisted:
            persisted = await db.jobs.find_one({"_id": body.job_id})
        if not persisted:
            raise HTTPException(status_code=404, detail="Target job not found.")
        job_payload = dict(persisted)
        job_payload["job_id"] = body.job_id
        if not job_payload.get("required_skills") and job_payload.get("skills"):
            job_payload["required_skills"] = list(job_payload["skills"])
    else:
        if not body.job_title and not body.job_description:
            raise HTTPException(
                status_code=400,
                detail="Provide either job_id or job_title / job_description.",
            )
        req_skills = body.required_skills
        if req_skills is None and body.job_description:
            req_skills = skill_engine.extract_explicit_skills(body.job_description)[:8]
        job_payload = {
            "job_id": f"ad_hoc_{uuid.uuid4().hex[:10]}",
            "title": body.job_title or "Target Role",
            "description": body.job_description or "",
            "required_skills": req_skills or [],
            "preferred_skills": body.preferred_skills or [],
            "min_experience_years": float(body.min_experience_years or 0.0),
            "education_requirements": body.education_requirements or "",
            "location": body.location or "",
            "country_code": body.country_code,
            "remote": bool(body.remote),
        }

    result = evaluate_candidate_job_match(
        candidate_id=user_id,
        profile=enriched_profile,
        job=job_payload,
        raw_text=raw_text,
        action_verb_count=action_verb_count,
        metric_count=metric_count,
    )

    match_id = f"match_{uuid.uuid4().hex[:16]}"
    result["match_id"] = match_id
    result["user_id"] = user_id

    await db.match_results.insert_one(dict(result))
    result.pop("_id", None)
    return result


@router.get("")
async def list_my_matches_v1(current_user: Dict[str, Any] = Depends(get_current_user)):
    user_id = str(current_user["sub"])
    items = await db.match_results.find({"user_id": user_id}, sort=[("created_at", -1)], limit=50)
    for item in items:
        item.pop("_id", None)
    return {"matches": items}


@router.get("/{match_id}")
async def get_match_v1(
    match_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    match_doc = await db.match_results.find_one({"match_id": match_id})
    if not match_doc:
        raise HTTPException(status_code=404, detail="Match result not found.")
    assert_owner(current_user, match_doc.get("user_id", ""))
    match_doc.pop("_id", None)
    return match_doc
