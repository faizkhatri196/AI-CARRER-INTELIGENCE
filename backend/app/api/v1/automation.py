import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from app.core.security import assert_owner, get_current_user
from app.database.connection import db
from app.domains.automation.agent import (
    DEFAULT_SENSITIVE_FIELDS,
    check_policy_eligibility,
    detect_sensitive_fields,
)
from app.domains.automation.ats_adapters import get_ats_adapter
from app.domains.studio.resume_studio_v1 import generate_tailored_documents
from app.services.resume_studio import resume_studio

router = APIRouter(prefix="/api/v1", tags=["v1-automation"])


class AutomationPolicyRequest(BaseModel):
    enabled: bool = True
    mode: Literal["review", "rules_based"] = "review"
    target_roles: List[str] = []
    countries: List[str] = []
    employment_types: List[str] = []
    minimum_match_score: int = Field(default=75, ge=0, le=100)
    max_applications_per_day: int = Field(default=5, ge=1, le=25)
    require_approval_for: List[str] = Field(default_factory=lambda: list(DEFAULT_SENSITIVE_FIELDS))


class PrepareApplicationRequest(BaseModel):
    job_id: Optional[str] = None
    job_title: str
    company: str
    location: str = "Remote"
    country_code: Optional[str] = None
    employment_type: str = "Full-time"
    original_url: Optional[str] = None
    provider: str = "manual"
    lever_site: Optional[str] = None
    lever_posting_id: Optional[str] = None
    job_description: str = ""
    required_skills: List[str] = []
    preferred_skills: List[str] = []
    match_score: Optional[int] = Field(default=None, ge=0, le=100)
    studio_doc_id: Optional[str] = None
    questions: List[Dict[str, Any]] = []
    idempotency_key: Optional[str] = None


class ApproveApplicationRequest(BaseModel):
    personal_attestation: bool = True
    sensitive_field_answers: Dict[str, Any] = {}
    notes: Optional[str] = None


class SubmitApplicationRequest(BaseModel):
    idempotency_key: Optional[str] = None


async def _log_event(
    user_id: str,
    event_type: str,
    details: Dict[str, Any],
    app_id: Optional[str] = None,
) -> None:
    await db.application_events.insert_one({
        "event_id": f"evt_{uuid.uuid4().hex[:16]}",
        "user_id": user_id,
        "app_id": app_id,
        "event_type": event_type,
        "details": details,
        "created_at": datetime.now(timezone.utc).isoformat(),
    })


@router.post("/automation/policies")
async def upsert_automation_policy_v1(
    body: AutomationPolicyRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    user_id = str(current_user["sub"])
    now = datetime.now(timezone.utc).isoformat()
    policy_doc = {
        "policy_id": f"pol_{uuid.uuid4().hex[:12]}",
        "user_id": user_id,
        "enabled": body.enabled,
        "mode": body.mode,
        "target_roles": body.target_roles,
        "countries": body.countries,
        "employment_types": body.employment_types,
        "minimum_match_score": body.minimum_match_score,
        "max_applications_per_day": body.max_applications_per_day,
        "require_approval_for": list(dict.fromkeys(body.require_approval_for or DEFAULT_SENSITIVE_FIELDS)),
        "revoked_at": None,
        "updated_at": now,
    }
    await db.automation_policies.update_one(
        {"user_id": user_id},
        {"$set": policy_doc},
        upsert=True,
    )
    await _log_event(user_id, "policy_updated", {"mode": body.mode, "enabled": body.enabled, "max_per_day": body.max_applications_per_day})
    return {"message": "Automation policy saved.", "policy": policy_doc}


@router.get("/automation/policies")
async def get_automation_policy_v1(current_user: Dict[str, Any] = Depends(get_current_user)):
    user_id = str(current_user["sub"])
    policy = await db.automation_policies.find_one({"user_id": user_id})
    if not policy:
        return {
            "policy": {
                "user_id": user_id,
                "enabled": False,
                "mode": "review",
                "require_approval_for": list(DEFAULT_SENSITIVE_FIELDS),
            }
        }
    policy.pop("_id", None)
    return {"policy": policy}


@router.post("/automation/policies/revoke")
async def revoke_automation_policy_v1(current_user: Dict[str, Any] = Depends(get_current_user)):
    user_id = str(current_user["sub"])
    now = datetime.now(timezone.utc).isoformat()
    await db.automation_policies.update_one(
        {"user_id": user_id},
        {"$set": {"enabled": False, "revoked_at": now, "updated_at": now}},
        upsert=True,
    )
    await _log_event(user_id, "policy_revoked", {"revoked_at": now})
    return {"message": "Automation permissions revoked.", "enabled": False, "revoked_at": now}


@router.post("/applications/prepare")
async def prepare_application_v1(
    body: PrepareApplicationRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    user_id = str(current_user["sub"])
    profile = await db.candidate_profiles.find_one({"user_id": user_id})
    if not profile:
        legacy = await db.profiles.find_one({"user_id": user_id}, sort=[("timestamp", -1)])
        if not legacy:
            raise HTTPException(
                status_code=404,
                detail="Upload a resume or complete your candidate profile before preparing an application.",
            )
        profile = dict(legacy)

    policy = await db.automation_policies.find_one({"user_id": user_id})
    require_approval_for = (policy or {}).get("require_approval_for") or list(DEFAULT_SENSITIVE_FIELDS)

    # Resolve or generate immutable document snapshot for this application
    if body.studio_doc_id:
        studio_doc = await db.application_documents.find_one({"doc_id": body.studio_doc_id})
        if not studio_doc:
            raise HTTPException(status_code=404, detail="Referenced studio_doc_id not found.")
        assert_owner(current_user, studio_doc.get("user_id", ""))
        resume_md = studio_doc.get("resume_markdown", "")
        cover_md = studio_doc.get("cover_letter_markdown", "")
    else:
        extraction = await db.resume_extractions.find_one({"user_id": user_id}, sort=[("created_at", -1)])
        raw_text = (extraction or {}).get("raw_text") or profile.get("resume_text") or ""
        generated = generate_tailored_documents(
            profile=profile,
            raw_text=raw_text,
            job_title=body.job_title,
            company=body.company,
            job_description=body.job_description,
            required_skills=body.required_skills,
            preferred_skills=body.preferred_skills,
        )
        resume_md = generated["resume_markdown"]
        cover_md = generated["cover_letter_markdown"]

    now = datetime.now(timezone.utc).isoformat()
    app_id = f"app_{uuid.uuid4().hex[:16]}"
    snapshot_doc_id = f"snap_{uuid.uuid4().hex[:16]}"

    await db.application_documents.insert_one({
        "doc_id": snapshot_doc_id,
        "user_id": user_id,
        "app_id": app_id,
        "doc_type": "submission_snapshot",
        "resume_markdown": resume_md,
        "cover_letter_markdown": cover_md,
        "created_at": now,
    })

    sensitive_pending = detect_sensitive_fields(body.questions, require_approval_for)
    initial_status = "PAUSED" if sensitive_pending else "AWAITING_APPROVAL"

    app_doc = {
        "app_id": app_id,
        "user_id": user_id,
        "job_id": body.job_id or f"job_{uuid.uuid4().hex[:10]}",
        "title": body.job_title,
        "company": body.company,
        "location": body.location,
        "country_code": body.country_code,
        "employment_type": body.employment_type,
        "original_url": body.original_url,
        "provider": body.provider,
        "lever_site": body.lever_site,
        "lever_posting_id": body.lever_posting_id,
        "match_score": body.match_score,
        "document_id": snapshot_doc_id,
        "candidate_name": profile.get("name") or current_user.get("name"),
        "candidate_email": profile.get("email"),
        "candidate_phone": profile.get("phone"),
        "sensitive_fields_pending": sensitive_pending,
        "idempotency_key": body.idempotency_key or f"idem_{app_id}",
        "status": initial_status,
        "confirmation_id": None,
        "handoff_url": None,
        "created_at": now,
        "updated_at": now,
    }
    await db.applications.insert_one(dict(app_doc))
    await _log_event(
        user_id,
        "application_prepared",
        {
            "status": initial_status,
            "sensitive_fields_count": len(sensitive_pending),
            "provider": body.provider,
        },
        app_id=app_id,
    )
    app_doc.pop("_id", None)
    return app_doc


@router.post("/applications/{app_id}/approve")
async def approve_application_v1(
    app_id: str,
    body: ApproveApplicationRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    app_doc = await db.applications.find_one({"app_id": app_id})
    if not app_doc:
        raise HTTPException(status_code=404, detail="Application not found.")
    user_id = assert_owner(current_user, app_doc.get("user_id", ""))

    if app_doc.get("status") in ("SUBMITTED", "CONFIRMED"):
        raise HTTPException(status_code=409, detail="Application has already been submitted.")

    if app_doc.get("sensitive_fields_pending") and not body.personal_attestation:
        raise HTTPException(
            status_code=400,
            detail="Personal candidate attestation is required to approve sensitive fields.",
        )

    now = datetime.now(timezone.utc).isoformat()
    await db.applications.update_one(
        {"app_id": app_id},
        {
            "$set": {
                "status": "APPROVED",
                "approved_at": now,
                "sensitive_fields_pending": [],
                "sensitive_field_answers": body.sensitive_field_answers,
                "approval_notes": (body.notes or "").strip(),
                "updated_at": now,
            }
        },
    )
    await _log_event(
        user_id,
        "application_approved",
        {"personal_attestation": body.personal_attestation},
        app_id=app_id,
    )
    updated = await db.applications.find_one({"app_id": app_id})
    if updated:
        updated.pop("_id", None)
    return updated


@router.post("/applications/{app_id}/submit")
async def submit_application_v1(
    app_id: str,
    body: Optional[SubmitApplicationRequest] = None,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    app_doc = await db.applications.find_one({"app_id": app_id})
    if not app_doc:
        raise HTTPException(status_code=404, detail="Application not found.")
    user_id = assert_owner(current_user, app_doc.get("user_id", ""))

    # 1. Duplicate & idempotency guard
    if app_doc.get("status") in ("SUBMITTED", "CONFIRMED"):
        raise HTTPException(status_code=409, detail="Duplicate submission prevented: application already submitted.")

    req_idem = (body.idempotency_key if body else None) or idempotency_key or app_doc.get("idempotency_key")
    user_apps = await db.applications.find({"user_id": user_id})
    for existing in user_apps:
        if existing.get("app_id") == app_id:
            continue
        if existing.get("status") in ("SUBMITTED", "CONFIRMED"):
            same_idem = req_idem and existing.get("idempotency_key") == req_idem
            same_job = app_doc.get("job_id") and existing.get("job_id") == app_doc.get("job_id")
            if same_idem or same_job:
                raise HTTPException(
                    status_code=409,
                    detail="Duplicate submission prevented: matching application already submitted.",
                )

    # 2. Sensitive fields must never be bypassed
    if app_doc.get("sensitive_fields_pending"):
        raise HTTPException(
            status_code=409,
            detail="Application paused: sensitive fields require personal candidate approval before submission.",
        )

    # 3. Authorization check: either explicitly APPROVED by candidate, or eligible under active rules_based policy
    if app_doc.get("status") != "APPROVED":
        policy = await db.automation_policies.find_one({"user_id": user_id})
        today_prefix = datetime.now(timezone.utc).date().isoformat()
        apps_today = sum(
            1
            for a in user_apps
            if a.get("status") in ("SUBMITTED", "CONFIRMED", "MANUAL_HANDOFF")
            and str(a.get("submitted_at") or "").startswith(today_prefix)
        )
        eligible, reasons = check_policy_eligibility(
            policy=policy,
            job=app_doc,
            match_score=app_doc.get("match_score"),
            applications_today_count=apps_today,
        )
        if not eligible:
            await _log_event(user_id, "submission_blocked_by_policy", {"reasons": reasons}, app_id=app_id)
            raise HTTPException(status_code=403, detail="; ".join(reasons))

    # 4. Load exact immutable document snapshot
    snap = await db.application_documents.find_one({"doc_id": app_doc.get("document_id")})
    resume_md = (snap or {}).get("resume_markdown") or "# Candidate Resume"
    cover_md = (snap or {}).get("cover_letter_markdown") or ""
    resume_pdf = resume_studio.generate_pdf_from_markdown(resume_md, "Modern Professional")

    adapter = get_ats_adapter(app_doc.get("provider"))
    result = adapter.submit_application(
        application=app_doc,
        resume_bytes=resume_pdf,
        resume_filename=f"resume_{app_id}.pdf",
        cover_letter_text=cover_md,
    )

    now = datetime.now(timezone.utc).isoformat()
    status_map = {
        "submitted": "SUBMITTED",
        "manual_handoff": "MANUAL_HANDOFF",
        "failed": "FAILED",
    }
    new_status = status_map.get(result.status, "FAILED")

    await db.applications.update_one(
        {"app_id": app_id},
        {
            "$set": {
                "status": new_status,
                "idempotency_key": req_idem,
                "confirmation_id": result.confirmation_id,
                "handoff_url": result.handoff_url,
                "submission_message": result.message,
                "submitted_at": now if new_status in ("SUBMITTED", "MANUAL_HANDOFF") else None,
                "updated_at": now,
            }
        },
    )
    await _log_event(
        user_id,
        f"application_{result.status}",
        {
            "provider": result.provider,
            "confirmation_id": result.confirmation_id,
            "handoff_url": result.handoff_url,
            "message": result.message,
        },
        app_id=app_id,
    )

    updated = await db.applications.find_one({"app_id": app_id})
    if updated:
        updated.pop("_id", None)
    return updated


@router.get("/applications")
async def list_applications_v1(current_user: Dict[str, Any] = Depends(get_current_user)):
    user_id = str(current_user["sub"])
    items = await db.applications.find({"user_id": user_id}, sort=[("updated_at", -1)], limit=100)
    for item in items:
        item.pop("_id", None)
    return {"applications": items}


@router.get("/automation/events")
async def list_automation_events_v1(current_user: Dict[str, Any] = Depends(get_current_user)):
    user_id = str(current_user["sub"])
    events = await db.application_events.find({"user_id": user_id}, sort=[("created_at", -1)], limit=100)
    for ev in events:
        ev.pop("_id", None)
    return {"events": events}
