import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel

from app.core.security import assert_owner, get_current_user
from app.database.connection import db
from app.domains.studio.resume_studio_v1 import (
    compare_document_versions,
    generate_tailored_documents,
)
from app.services.resume_studio import resume_studio

router = APIRouter(prefix="/api/v1/resume-studio", tags=["v1-resume-studio"])


class StudioGenerateRequest(BaseModel):
    job_id: Optional[str] = None
    job_title: str = "Target Role"
    company: str = ""
    job_description: str = ""
    required_skills: List[str] = []
    preferred_skills: List[str] = []


class StudioApproveRequest(BaseModel):
    resume_markdown: Optional[str] = None
    cover_letter_markdown: Optional[str] = None
    approval_notes: Optional[str] = None


@router.post("/generate")
async def generate_studio_documents_v1(
    body: StudioGenerateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    user_id = str(current_user["sub"])
    profile = await db.candidate_profiles.find_one({"user_id": user_id})
    if not profile:
        legacy = await db.profiles.find_one({"user_id": user_id}, sort=[("timestamp", -1)])
        if not legacy:
            raise HTTPException(
                status_code=404,
                detail="Upload a resume or complete your candidate profile before generating tailored documents.",
            )
        profile = dict(legacy)

    extraction = None
    if profile.get("latest_resume_id"):
        extraction = await db.resume_extractions.find_one({"resume_id": profile["latest_resume_id"]})
    if not extraction:
        extraction = await db.resume_extractions.find_one({"user_id": user_id}, sort=[("created_at", -1)])

    enriched_profile = dict(profile)
    raw_text = ""
    if extraction:
        if not enriched_profile.get("education") and extraction.get("education"):
            enriched_profile["education"] = extraction["education"]
        raw_text = extraction.get("raw_text") or ""
    if not raw_text:
        raw_text = profile.get("resume_text") or ""

    generated = generate_tailored_documents(
        profile=enriched_profile,
        raw_text=raw_text,
        job_title=body.job_title,
        company=body.company,
        job_description=body.job_description,
        required_skills=body.required_skills,
        preferred_skills=body.preferred_skills,
    )

    existing_docs = await db.application_documents.find({"user_id": user_id, "doc_type": "studio_bundle"})
    version = len(existing_docs) + 1
    doc_id = f"doc_{uuid.uuid4().hex[:16]}"
    now = datetime.now(timezone.utc).isoformat()

    doc_record = {
        "doc_id": doc_id,
        "user_id": user_id,
        "doc_type": "studio_bundle",
        "version": version,
        "job_id": body.job_id,
        "job_title": body.job_title,
        "company": body.company,
        "status": "draft",
        "approved_by_candidate": False,
        "resume_markdown": generated["resume_markdown"],
        "cover_letter_markdown": generated["cover_letter_markdown"],
        "ats_keyword_suggestions": generated["ats_keyword_suggestions"],
        "preserved_bullets": generated["preserved_bullets"],
        "source_facts_only": True,
        "created_at": now,
        "updated_at": now,
    }
    await db.application_documents.insert_one(dict(doc_record))
    doc_record.pop("_id", None)
    return doc_record


@router.get("/versions")
async def list_studio_versions_v1(current_user: Dict[str, Any] = Depends(get_current_user)):
    user_id = str(current_user["sub"])
    docs = await db.application_documents.find(
        {"user_id": user_id, "doc_type": "studio_bundle"},
        sort=[("created_at", -1)],
        limit=50,
    )
    for d in docs:
        d.pop("_id", None)
    return {"versions": docs}


@router.post("/versions/{doc_id}/approve")
async def approve_studio_version_v1(
    doc_id: str,
    body: StudioApproveRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    doc = await db.application_documents.find_one({"doc_id": doc_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Generated document version not found.")
    assert_owner(current_user, doc.get("user_id", ""))

    now = datetime.now(timezone.utc).isoformat()
    updates: Dict[str, Any] = {
        "status": "approved",
        "approved_by_candidate": True,
        "approved_at": now,
        "updated_at": now,
    }
    if body.resume_markdown is not None:
        updates["resume_markdown"] = body.resume_markdown
    if body.cover_letter_markdown is not None:
        updates["cover_letter_markdown"] = body.cover_letter_markdown
    if body.approval_notes is not None:
        updates["approval_notes"] = body.approval_notes.strip()

    await db.application_documents.update_one({"doc_id": doc_id}, {"$set": updates})
    updated = await db.application_documents.find_one({"doc_id": doc_id})
    if updated:
        updated.pop("_id", None)
    return {"message": "Document version approved and saved.", "document": updated}


@router.get("/versions/{doc_id}/compare")
async def compare_studio_versions_v1(
    doc_id: str,
    base_doc_id: str = Query(..., description="Base doc_id to compare against"),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    doc_b = await db.application_documents.find_one({"doc_id": doc_id})
    doc_a = await db.application_documents.find_one({"doc_id": base_doc_id})
    if not doc_a or not doc_b:
        raise HTTPException(status_code=404, detail="One or both document versions not found.")
    assert_owner(current_user, doc_a.get("user_id", ""))
    assert_owner(current_user, doc_b.get("user_id", ""))
    return compare_document_versions(doc_a, doc_b)


@router.get("/versions/{doc_id}/export")
async def export_studio_version_v1(
    doc_id: str,
    format: str = Query("pdf", pattern="^(pdf|docx)$"),
    doc_part: str = Query("resume", pattern="^(resume|cover_letter)$"),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    doc = await db.application_documents.find_one({"doc_id": doc_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Generated document version not found.")
    assert_owner(current_user, doc.get("user_id", ""))

    md_text = (
        doc.get("cover_letter_markdown", "")
        if doc_part == "cover_letter"
        else doc.get("resume_markdown", "")
    )
    if format == "pdf":
        data = resume_studio.generate_pdf_from_markdown(md_text, "Modern Professional")
        return Response(
            content=data,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{doc_id}_{doc_part}.pdf"'},
        )
    data = resume_studio.generate_docx_from_markdown(md_text, "Modern Professional")
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{doc_id}_{doc_part}.docx"'},
    )
