import uuid
from datetime import datetime, timezone
from typing import Any, Dict

from fastapi import APIRouter, Depends

from app.core.security import get_current_user
from app.database.connection import db
from app.models.v1_schemas import ConsentRecordRequest
from app.services.storage_service import object_storage

router = APIRouter(prefix="/api/v1", tags=["v1-privacy"])

DEFAULT_CONSENTS = {
    "terms_of_service": False,
    "data_processing": False,
    "model_training_opt_in": False,
    "auto_apply_authorization": False,
}


@router.get("/privacy/consents")
async def get_my_consents(current_user: Dict[str, Any] = Depends(get_current_user)):
    user_id = str(current_user["sub"])
    records = await db.consent_records.find({"user_id": user_id}, sort=[("created_at", -1)], limit=100)
    effective = dict(DEFAULT_CONSENTS)
    seen = set()
    history = []
    for rec in records:
        rec.pop("_id", None)
        history.append(rec)
        ctype = rec.get("consent_type")
        if ctype in effective and ctype not in seen:
            effective[ctype] = bool(rec.get("granted", False))
            seen.add(ctype)
    return {"effective_consents": effective, "history": history}


@router.post("/privacy/consents")
async def record_consent(
    body: ConsentRecordRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    user_id = str(current_user["sub"])
    now = datetime.now(timezone.utc).isoformat()
    doc = {
        "consent_id": f"con_{uuid.uuid4().hex[:16]}",
        "user_id": user_id,
        "consent_type": body.consent_type,
        "granted": body.granted,
        "policy_version": body.policy_version,
        "scope": body.scope,
        "created_at": now,
    }
    await db.consent_records.insert_one(doc)
    doc.pop("_id", None)
    return {"message": "Consent recorded.", "consent": doc}


@router.get("/account/export")
async def export_my_account_data(current_user: Dict[str, Any] = Depends(get_current_user)):
    user_id = str(current_user["sub"])

    def _clean(items):
        out = []
        for item in items:
            item.pop("_id", None)
            out.append(item)
        return out

    profile = await db.candidate_profiles.find_one({"user_id": user_id})
    if profile:
        profile.pop("_id", None)

    resumes = _clean(await db.resume_versions.find({"user_id": user_id}))
    extractions = _clean(await db.resume_extractions.find({"user_id": user_id}))
    applications = _clean(await db.applications.find({"user_id": user_id}))
    consents = _clean(await db.consent_records.find({"user_id": user_id}))
    feedback = _clean(await db.feedback.find({"user_id": user_id}))

    return {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "user": {
            "user_id": user_id,
            "name": current_user.get("name"),
            "role": current_user.get("role"),
            "organization": current_user.get("organization"),
        },
        "candidate_profile": profile,
        "resume_versions": resumes,
        "resume_extractions": extractions,
        "applications": applications,
        "consent_records": consents,
        "feedback": feedback,
    }


@router.delete("/account")
async def delete_my_account(current_user: Dict[str, Any] = Depends(get_current_user)):
    user_id = str(current_user["sub"])

    # 1. Delete stored resume files from private object storage
    versions = await db.resume_versions.find({"user_id": user_id})
    deleted_files = 0
    for v in versions:
        key = v.get("object_key")
        if key and object_storage.delete_object(key):
            deleted_files += 1

    # 2. Delete user-owned records across collections
    collections_to_purge = [
        db.candidate_profiles,
        db.profiles,
        db.resume_versions,
        db.resume_extractions,
        db.applications,
        db.application_documents,
        db.application_events,
        db.automation_policies,
        db.consent_records,
        db.feedback,
        db.feedback_events,
        db.chats,
        db.tasks,
    ]
    deleted_records = 0
    for coll in collections_to_purge:
        res = await coll.delete_many({"user_id": user_id})
        deleted_records += int(getattr(res, "deleted_count", 0))

    # Delete user identity record (handles both string _id in local mode and ObjectId/string in Mongo)
    await db.users.delete_many({"_id": user_id})
    try:
        from bson import ObjectId
        if ObjectId.is_valid(user_id):
            await db.users.delete_many({"_id": ObjectId(user_id)})
    except Exception:
        pass

    return {
        "message": "Account and associated personal data deleted.",
        "deleted_files": deleted_files,
        "deleted_records": deleted_records,
    }
