import os
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from app.core.config import settings
from app.core.security import assert_owner, get_current_user
from app.database.connection import db
from app.models.v1_schemas import CandidateProfileUpdate, ResumeVerifyRequest
from app.services.resume_parser import parse_complete_resume
from app.services.skill_inference import skill_engine
from app.services.storage_service import (
    ALLOWED_RESUME_EXTENSIONS,
    object_storage,
    sanitize_filename,
)
from app.services.task_queue import task_queue

router = APIRouter(prefix="/api/v1", tags=["v1-candidates"])

MAX_UPLOAD_BYTES = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024


@router.get("/candidate/me")
async def get_my_candidate_profile(current_user: Dict[str, Any] = Depends(get_current_user)):
    user_id = str(current_user["sub"])
    profile = await db.candidate_profiles.find_one({"user_id": user_id})
    if not profile:
        # Fallback to latest legacy profile if not yet migrated
        legacy = await db.profiles.find_one({"user_id": user_id}, sort=[("timestamp", -1)])
        if legacy:
            legacy.pop("_id", None)
            return {"profile": legacy, "source": "legacy_profile"}
        return {
            "profile": {
                "user_id": user_id,
                "name": current_user.get("name"),
                "skills": [],
                "experience_years": 0.0,
                "verified_by_user": False,
                "latest_resume_id": None,
            },
            "source": "empty",
        }
    profile.pop("_id", None)
    return {"profile": profile, "source": "candidate_profiles"}


@router.put("/candidate/me")
async def update_my_candidate_profile(
    updates: CandidateProfileUpdate,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    user_id = str(current_user["sub"])
    now = datetime.now(timezone.utc).isoformat()
    existing = await db.candidate_profiles.find_one({"user_id": user_id})

    fields: Dict[str, Any] = {"user_id": user_id, "updated_at": now}
    if updates.name is not None:
        fields["name"] = updates.name.strip()
    if updates.location is not None:
        fields["location"] = updates.location.strip()
    if updates.phone is not None:
        fields["phone"] = updates.phone.strip()
    if updates.linkedin_url is not None:
        fields["linkedin_url"] = updates.linkedin_url.strip()
    if updates.github_url is not None:
        fields["github_url"] = updates.github_url.strip()
    if updates.portfolio_url is not None:
        fields["portfolio_url"] = updates.portfolio_url.strip()
    if updates.experience_years is not None:
        fields["experience_years"] = float(updates.experience_years)
    if updates.skills is not None:
        cleaned = [skill_engine.normalize_skill(s.strip()) for s in updates.skills if s.strip()]
        fields["skills"] = list(dict.fromkeys(cleaned))
    if updates.certifications is not None:
        fields["certifications"] = [c.strip() for c in updates.certifications if c.strip()]
    if updates.recommended_role is not None:
        fields["recommended_role"] = updates.recommended_role.strip()
    if updates.target_countries is not None:
        fields["target_countries"] = [c.strip() for c in updates.target_countries if c.strip()]
    if updates.employment_types is not None:
        fields["employment_types"] = [e.strip() for e in updates.employment_types if e.strip()]

    if not existing:
        fields["created_at"] = now
        fields["verified_by_user"] = True
        await db.candidate_profiles.insert_one(fields)
    else:
        await db.candidate_profiles.update_one({"user_id": user_id}, {"$set": fields})

    updated = await db.candidate_profiles.find_one({"user_id": user_id})
    if updated:
        updated.pop("_id", None)
    return {"message": "Candidate profile updated.", "profile": updated}


@router.post("/resumes")
async def upload_resume_v1(
    file: UploadFile = File(...),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file provided.")

    safe_name = sanitize_filename(file.filename)
    _, ext = os.path.splitext(safe_name.lower())
    if ext not in ALLOWED_RESUME_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Only PDF, DOCX, and TXT files are supported.")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds the {settings.MAX_UPLOAD_SIZE_MB} MB upload limit.",
        )

    user_id = str(current_user["sub"])
    resume_id = f"res_{uuid.uuid4().hex[:16]}"
    now = datetime.now(timezone.utc).isoformat()
    object_key = f"resumes/{user_id}/{resume_id}/{safe_name}"

    task = await task_queue.create_task(user_id, "resume_analysis", {"resume_id": resume_id})
    await task_queue.mark_processing(task["task_id"])

    try:
        stored = object_storage.put_object(object_key, content, content_type=file.content_type)
        parsed = parse_complete_resume(content, safe_name)
        if not parsed.raw_text.strip():
            raise HTTPException(status_code=400, detail="Could not extract text from the uploaded file.")

        existing_versions = await db.resume_versions.find({"user_id": user_id})
        version_number = len(existing_versions) + 1

        version_doc = {
            "resume_id": resume_id,
            "user_id": user_id,
            "version": version_number,
            "filename": safe_name,
            "object_key": stored["object_key"],
            "storage_backend": stored["storage_backend"],
            "size_bytes": stored["size_bytes"],
            "sha256": stored["sha256"],
            "verified_by_user": False,
            "created_at": now,
        }
        await db.resume_versions.insert_one(version_doc)

        evidence = [
            {
                "field": "contact",
                "source": "header",
                "confidence": 0.95 if (parsed.contact.email or parsed.contact.phone) else 0.4,
            },
            {
                "field": "skills",
                "source": "taxonomy_match",
                "confidence": 0.9 if parsed.explicit_skills else 0.3,
                "count": len(parsed.explicit_skills),
            },
            {
                "field": "experience_years",
                "source": "date_range_heuristic",
                "confidence": 0.8 if parsed.total_experience_years > 0 else 0.35,
            },
        ]

        extraction_doc = {
            "resume_id": resume_id,
            "user_id": user_id,
            "name": parsed.contact.name,
            "email": parsed.contact.email,
            "phone": parsed.contact.phone,
            "location": parsed.contact.location,
            "github_url": parsed.contact.github_url,
            "linkedin_url": parsed.contact.linkedin_url,
            "skills": parsed.explicit_skills,
            "inferred_skills": [inf.model_dump() for inf in parsed.inferred_skills],
            "transferable_skills": [t.model_dump() for t in parsed.transferable_skills],
            "experience_years": parsed.total_experience_years,
            "education": [e.model_dump() for e in parsed.education],
            "projects": [p.model_dump() for p in parsed.projects],
            "raw_text": parsed.raw_text,
            "action_verb_count": parsed.action_verb_count,
            "metric_count": parsed.metric_count,
            "ats_formatting_score": parsed.ats_formatting_score,
            "content_quality_score": parsed.content_quality_score,
            "evidence": evidence,
            "verified_by_user": False,
            "created_at": now,
            "updated_at": now,
        }
        await db.resume_extractions.insert_one(extraction_doc)

        profile_update = {
            "user_id": user_id,
            "latest_resume_id": resume_id,
            "name": parsed.contact.name or current_user.get("name"),
            "email": parsed.contact.email,
            "phone": parsed.contact.phone,
            "location": parsed.contact.location,
            "github_url": parsed.contact.github_url,
            "linkedin_url": parsed.contact.linkedin_url,
            "skills": parsed.explicit_skills,
            "experience_years": parsed.total_experience_years,
            "verified_by_user": False,
            "updated_at": now,
        }
        existing_profile = await db.candidate_profiles.find_one({"user_id": user_id})
        if existing_profile:
            await db.candidate_profiles.update_one({"user_id": user_id}, {"$set": profile_update})
        else:
            profile_update["created_at"] = now
            await db.candidate_profiles.insert_one(profile_update)

        await task_queue.mark_completed(task["task_id"], {"resume_id": resume_id, "version": version_number})

        version_doc.pop("_id", None)
        extraction_doc.pop("_id", None)
        return {
            "task_id": task["task_id"],
            "status": "completed",
            "resume": version_doc,
            "extraction": extraction_doc,
        }
    except HTTPException as exc:
        await task_queue.mark_failed(task["task_id"], str(exc.detail))
        raise
    except Exception as exc:
        await task_queue.mark_failed(task["task_id"], str(exc))
        raise HTTPException(status_code=500, detail="Failed to process uploaded resume.")


@router.get("/resumes")
async def list_my_resumes(current_user: Dict[str, Any] = Depends(get_current_user)):
    user_id = str(current_user["sub"])
    versions = await db.resume_versions.find({"user_id": user_id}, sort=[("created_at", -1)], limit=50)
    for v in versions:
        v.pop("_id", None)
    return {"resumes": versions}


@router.get("/resumes/{resume_id}")
async def get_resume_extraction(
    resume_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    version = await db.resume_versions.find_one({"resume_id": resume_id})
    if not version:
        raise HTTPException(status_code=404, detail="Resume not found.")
    assert_owner(current_user, version.get("user_id", ""))

    extraction = await db.resume_extractions.find_one({"resume_id": resume_id})
    version.pop("_id", None)
    if extraction:
        extraction.pop("_id", None)
    return {"resume": version, "extraction": extraction}


@router.post("/resumes/{resume_id}/verify")
async def verify_resume_extraction(
    resume_id: str,
    body: ResumeVerifyRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    version = await db.resume_versions.find_one({"resume_id": resume_id})
    if not version:
        raise HTTPException(status_code=404, detail="Resume not found.")
    user_id = assert_owner(current_user, version.get("user_id", ""))

    now = datetime.now(timezone.utc).isoformat()
    extraction_updates: Dict[str, Any] = {
        "verified_by_user": True,
        "verified_at": now,
        "updated_at": now,
    }
    profile_updates: Dict[str, Any] = {
        "verified_by_user": True,
        "verified_at": now,
        "updated_at": now,
    }

    if body.name is not None:
        extraction_updates["name"] = body.name.strip()
        profile_updates["name"] = body.name.strip()
    if body.location is not None:
        extraction_updates["location"] = body.location.strip()
        profile_updates["location"] = body.location.strip()
    if body.experience_years is not None:
        extraction_updates["experience_years"] = float(body.experience_years)
        profile_updates["experience_years"] = float(body.experience_years)
    if body.skills is not None:
        cleaned = list(dict.fromkeys(skill_engine.normalize_skill(s.strip()) for s in body.skills if s.strip()))
        extraction_updates["skills"] = cleaned
        profile_updates["skills"] = cleaned
    if body.certifications is not None:
        certs = [c.strip() for c in body.certifications if c.strip()]
        extraction_updates["certifications"] = certs
        profile_updates["certifications"] = certs
    if body.recommended_role is not None:
        profile_updates["recommended_role"] = body.recommended_role.strip()
    if body.verification_notes is not None:
        extraction_updates["verification_notes"] = body.verification_notes.strip()

    await db.resume_versions.update_one(
        {"resume_id": resume_id},
        {"$set": {"verified_by_user": True, "verified_at": now}},
    )
    await db.resume_extractions.update_one(
        {"resume_id": resume_id},
        {"$set": extraction_updates},
    )
    await db.candidate_profiles.update_one(
        {"user_id": user_id},
        {"$set": profile_updates},
        upsert=True,
    )

    extraction = await db.resume_extractions.find_one({"resume_id": resume_id})
    if extraction:
        extraction.pop("_id", None)
    return {"message": "Resume extraction verified.", "extraction": extraction}


@router.get("/tasks/{task_id}")
async def get_task_status(
    task_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    task = await task_queue.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")
    assert_owner(current_user, task.get("user_id", ""))
    return task
