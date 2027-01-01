import os
import re
import uuid
from typing import Dict, Any, List, Optional
from datetime import datetime
from fastapi import APIRouter, UploadFile, File, Form, HTTPException, Depends
from pydantic import BaseModel

from app.core.security import get_current_user, assert_owner
from app.database.connection import db
from app.services.resume_parser import parse_complete_resume
from app.services.skill_inference import skill_engine
from app.services.matching_engine import matching_engine
from app.models.schemas import JobCreate, ScoringWeightsConfig, ContactInfo, SkillProvenance
from ml.rag_retriever import job_rag_retriever

router = APIRouter(prefix="/api/candidates", tags=["candidates"])

class TargetJobMatchRequest(BaseModel):
    user_id: Optional[str] = None
    job_title: str
    job_description: str
    required_skills: Optional[List[str]] = None

class DynamicRoadmapRequest(BaseModel):
    user_id: Optional[str] = None
    target_role: Optional[str] = None
    target_level: Optional[str] = "SDE1"

class ProfileUpdateRequest(BaseModel):
    name: Optional[str] = None
    location: Optional[str] = None
    experience_years: Optional[float] = None
    skills: Optional[List[str]] = None
    certifications: Optional[List[str]] = None
    recommended_role: Optional[str] = None

ALLOWED_APP_STATUSES = {"Saved", "Applied", "Assessment", "Interview", "Offer", "Rejected", "Withdrawn"}

class ApplicationCreateRequest(BaseModel):
    user_id: Optional[str] = None
    title: str
    company: str
    location: Optional[str] = "Remote"
    original_url: Optional[str] = None
    source: Optional[str] = "Manual / Live Search"
    status: str = "Saved"
    notes: Optional[str] = ""

class ApplicationUpdateRequest(BaseModel):
    status: Optional[str] = None
    notes: Optional[str] = None

def _extract_certifications(raw_text: str) -> List[str]:
    cert_patterns = [
        r"AWS Certified[^,\n]{0,60}",
        r"Google Cloud[^,\n]{0,60}Certified[^,\n]{0,40}",
        r"Microsoft Certified[^,\n]{0,60}",
        r"Certified Kubernetes[^,\n]{0,50}",
        r"TensorFlow Developer Certificate",
        r"NPTEL[^,\n]{0,60}",
        r"DeepLearning\.AI[^,\n]{0,60}",
    ]
    found = []
    for pat in cert_patterns:
        for m in re.findall(pat, raw_text, flags=re.IGNORECASE):
            clean = m.strip(" .,-•")
            if clean and clean.lower() not in {f.lower() for f in found}:
                found.append(clean)
    return found[:8]

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB

@router.post("/upload")
async def upload_candidate_resume(
    file: UploadFile = File(...),
    user_id: Optional[str] = Form(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    auth_user_id = assert_owner(current_user, user_id) if user_id else str(current_user["sub"])
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file provided.")

    lower_name = file.filename.lower()
    if not (lower_name.endswith(".pdf") or lower_name.endswith(".docx") or lower_name.endswith(".txt")):
        raise HTTPException(status_code=400, detail="Only PDF, DOCX, and TXT files are supported.")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File exceeds the 10 MB upload limit.")

    # 1. Parse structured resume
    parsed = parse_complete_resume(content, file.filename)
    if not parsed.raw_text.strip():
        raise HTTPException(status_code=400, detail="Could not extract text from the file.")

    # 2. Retrieve matching jobs from 2000-job market database
    matching_market_jobs = job_rag_retriever.retrieve_matching_jobs(parsed.raw_text, top_k=6)
    stats = job_rag_retriever.get_role_statistics(matching_market_jobs)

    recommended_role = stats["recommended_role"]
    predicted_salary_lpa = stats["avg_salary_lpa"]
    salary_range_lpa = stats["salary_range_lpa"]

    # Level prediction heuristic based on experience
    exp_years = parsed.total_experience_years
    if exp_years < 1.0:
        predicted_level = "Fresher" if exp_years >= 0.5 else "Intern"
    elif exp_years < 3.0:
        predicted_level = "SDE1"
    elif exp_years < 6.0:
        predicted_level = "SDE2"
    else:
        predicted_level = "Senior"

    # Identify missing market skills
    market_required_skills = set()
    for job in matching_market_jobs:
        for s in job.get("skills_required", []):
            if s:
                market_required_skills.add(skill_engine.normalize_skill(s))
    
    cand_skill_set = {s.lower() for s in parsed.explicit_skills}
    missing_skills = [
        s for s in sorted(list(market_required_skills))
        if s.lower() not in cand_skill_set
    ][:6]

    # Calculate actual overlap percentage against matched market postings (no artificial 45% floor)
    matched_market = [s for s in market_required_skills if s.lower() in cand_skill_set]
    match_percentage = int(round((len(matched_market) / max(len(market_required_skills), 1)) * 100)) if market_required_skills else 0

    suggested_companies = list({j["company_name"] for j in matching_market_jobs if j.get("company_name")})[:5]
    certifications = _extract_certifications(parsed.raw_text)

    extraction_provenance = {
        "extraction_method": "PyPDF2 / python-docx + spaCy NER + Regex + Skill Taxonomy",
        "verified_by_user": False,
        "fields": {
            "contact": {"confidence": "high" if (parsed.contact.email or parsed.contact.phone) else "low", "source": "header"},
            "skills": {"confidence": "high" if parsed.explicit_skills else "low", "source": "taxonomy_match"},
            "experience_years": {"confidence": "medium" if parsed.total_experience_years > 0 else "low", "source": "date_range_heuristic"},
            "education": {"confidence": "medium" if parsed.education else "low", "source": "section_parser"},
            "certifications": {"confidence": "medium" if certifications else "low", "source": "keyword_pattern"},
        }
    }

    profile_doc = {
        "user_id": auth_user_id,
        "filename": file.filename,
        "name": parsed.contact.name,
        "email": parsed.contact.email,
        "phone": parsed.contact.phone,
        "location": parsed.contact.location,
        "github_url": parsed.contact.github_url,
        "linkedin_url": parsed.contact.linkedin_url,
        "skills": parsed.explicit_skills,
        "certifications": certifications,
        "inferred_skills": [inf.model_dump() for inf in parsed.inferred_skills],
        "transferable_skills": [t.model_dump() for t in parsed.transferable_skills],
        "experience_years": parsed.total_experience_years,
        "education": [e.model_dump() for e in parsed.education],
        "projects": [p.model_dump() for p in parsed.projects],
        "extraction_provenance": extraction_provenance,
        "predicted_level": predicted_level,
        "predicted_salary": predicted_salary_lpa,
        "recommended_role": recommended_role,
        "resume_score": parsed.content_quality_score,
        "ats_score": parsed.ats_formatting_score,
        "salary_range_lpa": salary_range_lpa,
        "missing_skills": missing_skills,
        "match_percentage": match_percentage,
        "suggested_companies": suggested_companies,
        "matching_jobs": matching_market_jobs,
        "resume_text": parsed.raw_text,
        "file_hash": parsed.file_hash,
        "timestamp": datetime.utcnow().isoformat()
    }

    await db.profiles.insert_one(profile_doc)
    profile_doc.pop("_id", None)

    return {
        "message": "Resume successfully analyzed by Career Intelligence Engine.",
        "profile": profile_doc
    }

@router.get("/profile/{user_id}")
async def get_candidate_profile(
    user_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    auth_user_id = assert_owner(current_user, user_id)
    profile = await db.profiles.find_one({"user_id": auth_user_id}, sort=[("timestamp", -1)])
    if not profile:
        raise HTTPException(status_code=404, detail="No profile found for this user.")
    profile.pop("_id", None)
    return profile

@router.get("/history/{user_id}")
async def get_candidate_history(
    user_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    auth_user_id = assert_owner(current_user, user_id)
    records = await db.profiles.find({"user_id": auth_user_id}, sort=[("timestamp", -1)], limit=10)
    history = []
    for rec in records:
        history.append({
            "filename": rec.get("filename"),
            "recommended_role": rec.get("recommended_role"),
            "predicted_level": rec.get("predicted_level"),
            "resume_score": rec.get("resume_score"),
            "ats_score": rec.get("ats_score"),
            "match_percentage": rec.get("match_percentage"),
            "skills_count": len(rec.get("skills", [])),
            "timestamp": rec.get("timestamp")
        })
    return {"history": history}

@router.delete("/profile/{user_id}")
async def delete_candidate_profile(
    user_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    auth_user_id = assert_owner(current_user, user_id)
    existing = await db.profiles.find_one({"user_id": auth_user_id})
    if not existing:
        raise HTTPException(status_code=404, detail="No profile found to remove.")
    await db.profiles.delete_one({"user_id": auth_user_id})
    return {"message": "Latest profile analysis removed."}

@router.put("/profile/{user_id}")
async def update_candidate_profile(
    user_id: str,
    updates: ProfileUpdateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    auth_user_id = assert_owner(current_user, user_id)
    profile = await db.profiles.find_one({"user_id": auth_user_id}, sort=[("timestamp", -1)])
    if not profile:
        raise HTTPException(status_code=404, detail="No profile found to update.")

    update_fields: Dict[str, Any] = {}
    if updates.name is not None:
        update_fields["name"] = updates.name.strip()
    if updates.location is not None:
        update_fields["location"] = updates.location.strip()
    if updates.experience_years is not None:
        update_fields["experience_years"] = max(0.0, float(updates.experience_years))
    if updates.skills is not None:
        cleaned = [skill_engine.normalize_skill(s.strip()) for s in updates.skills if s.strip()]
        update_fields["skills"] = list(dict.fromkeys(cleaned))
    if updates.certifications is not None:
        update_fields["certifications"] = [c.strip() for c in updates.certifications if c.strip()]
    if updates.recommended_role is not None:
        update_fields["recommended_role"] = updates.recommended_role.strip()

    prov = profile.get("extraction_provenance") or {}
    prov["verified_by_user"] = True
    prov["verified_at"] = datetime.utcnow().isoformat()
    update_fields["extraction_provenance"] = prov
    update_fields["updated_at"] = datetime.utcnow().isoformat()

    # Recalculate matching jobs & missing skills in real-time when skills/role change
    active_skills = update_fields.get("skills", profile.get("skills", []))
    active_role = update_fields.get("recommended_role", profile.get("recommended_role", "Software Engineer"))
    query_str = f"{active_role} {' '.join(active_skills)}"
    refreshed_jobs = job_rag_retriever.retrieve_matching_jobs(query_str, top_k=6)
    market_req = {
        skill_engine.normalize_skill(s)
        for j in refreshed_jobs
        for s in j.get("skills_required", [])
        if s
    }
    cand_lower = {s.lower() for s in active_skills}
    update_fields["matching_jobs"] = refreshed_jobs
    update_fields["missing_skills"] = [s for s in sorted(market_req) if s.lower() not in cand_lower][:6]
    matched_cnt = len([s for s in market_req if s.lower() in cand_lower])
    update_fields["match_percentage"] = int(round((matched_cnt / max(len(market_req), 1)) * 100)) if market_req else 0
    update_fields["model_version"] = "hybrid-gb-v1.0"

    await db.profiles.update_one(
        {"user_id": auth_user_id, "timestamp": profile["timestamp"]},
        {"$set": update_fields}
    )
    updated = await db.profiles.find_one({"user_id": auth_user_id}, sort=[("timestamp", -1)])
    if updated:
        updated.pop("_id", None)
    return {"message": "Profile verified and saved.", "profile": updated}

@router.post("/applications")
async def create_application(
    req: ApplicationCreateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    auth_user_id = assert_owner(current_user, req.user_id) if req.user_id else str(current_user["sub"])
    if req.status not in ALLOWED_APP_STATUSES:
        raise HTTPException(status_code=400, detail=f"Invalid status. Allowed: {sorted(ALLOWED_APP_STATUSES)}")
    app_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    doc = {
        "app_id": app_id,
        "user_id": auth_user_id,
        "title": req.title.strip(),
        "company": req.company.strip(),
        "location": (req.location or "Remote").strip(),
        "original_url": req.original_url,
        "source": req.source or "Manual",
        "status": req.status,
        "notes": (req.notes or "").strip(),
        "created_at": now,
        "updated_at": now,
    }
    await db.applications.insert_one(doc)
    doc.pop("_id", None)
    return doc

@router.get("/applications/{user_id}")
async def list_applications(
    user_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    auth_user_id = assert_owner(current_user, user_id)
    items = await db.applications.find({"user_id": auth_user_id}, sort=[("updated_at", -1)])
    for item in items:
        item.pop("_id", None)
    return {"applications": items}

@router.patch("/applications/{app_id}")
async def update_application(
    app_id: str,
    req: ApplicationUpdateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    existing = await db.applications.find_one({"app_id": app_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Application record not found.")
    assert_owner(current_user, existing.get("user_id", ""))
    updates: Dict[str, Any] = {"updated_at": datetime.utcnow().isoformat()}
    if req.status is not None:
        if req.status not in ALLOWED_APP_STATUSES:
            raise HTTPException(status_code=400, detail=f"Invalid status. Allowed: {sorted(ALLOWED_APP_STATUSES)}")
        updates["status"] = req.status
    if req.notes is not None:
        updates["notes"] = req.notes.strip()
    await db.applications.update_one({"app_id": app_id}, {"$set": updates})
    updated = await db.applications.find_one({"app_id": app_id})
    if updated:
        updated.pop("_id", None)
    return updated

@router.delete("/applications/{app_id}")
async def delete_application(
    app_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    existing = await db.applications.find_one({"app_id": app_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Application record not found.")
    assert_owner(current_user, existing.get("user_id", ""))
    await db.applications.delete_one({"app_id": app_id})
    return {"message": "Application removed."}

@router.post("/analyze-job-match")
async def analyze_specific_job_match(
    request: TargetJobMatchRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    auth_user_id = assert_owner(current_user, request.user_id) if request.user_id else str(current_user["sub"])
    profile = await db.profiles.find_one({"user_id": auth_user_id}, sort=[("timestamp", -1)])
    if not profile:
        raise HTTPException(status_code=404, detail="Upload a resume first to evaluate job match.")

    # Reconstitute parsed resume
    contact = ContactInfo(
        name=profile.get("name"),
        email=profile.get("email"),
        phone=profile.get("phone"),
        location=profile.get("location"),
        github_url=profile.get("github_url"),
        linkedin_url=profile.get("linkedin_url")
    )
    parsed = parse_complete_resume(profile.get("resume_text", "").encode("utf-8"), "resume.txt")
    # Apply user-verified/edited profile overrides so matching reflects verified skills & experience
    if isinstance(profile.get("skills"), list):
        parsed.explicit_skills = list(profile["skills"])
    if isinstance(profile.get("experience_years"), (int, float)):
        parsed.total_experience_years = float(profile["experience_years"])
    if profile.get("name"):
        parsed.contact.name = profile["name"]
    if profile.get("location"):
        parsed.contact.location = profile["location"]

    # Extract required skills if not supplied
    req_skills = request.required_skills
    if not req_skills:
        extracted = skill_engine.extract_explicit_skills(request.job_description)
        req_skills = extracted[:6]

    target_job = JobCreate(
        title=request.job_title,
        description=request.job_description,
        required_skills=req_skills,
        preferred_skills=[],
        min_experience_years=float(profile.get("experience_years", 1.0))
    )

    match_result = matching_engine.calculate_match(
        parsed, target_job, auth_user_id, "ad_hoc_job"
    )

    return match_result.model_dump()

@router.get("/discover-roles/{user_id}")
async def discover_roles(
    user_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    auth_user_id = assert_owner(current_user, user_id)
    profile = await db.profiles.find_one({"user_id": auth_user_id}, sort=[("timestamp", -1)])
    if not profile:
        raise HTTPException(status_code=404, detail="No profile found.")

    resume_text = profile.get("resume_text", "")
    top_jobs = job_rag_retriever.retrieve_matching_jobs(resume_text, top_k=5)
    
    cand_skills = {s.lower() for s in profile.get("skills", [])}
    roles = []
    
    for j in top_jobs:
        req = j.get("skills_required", [])
        matched = [r for r in req if r.lower() in cand_skills]
        missing = [r for r in req if r.lower() not in cand_skills]
        
        sim = j.get("similarity_score", 0.5)
        fit_score = int(min(max(sim * 100, 50), 96))
        
        diff = "Low" if len(missing) <= 2 else ("Medium" if len(missing) <= 4 else "High")
        
        roles.append({
            "role_title": j.get("job_title"),
            "industry": j.get("industry"),
            "match_score": fit_score,
            "salary_range_usd": j.get("salary_range_usd"),
            "skills_present": matched,
            "missing_skills": missing,
            "transition_difficulty": diff,
            "experience_level": j.get("experience_level")
        })

    return {"recommended_roles": roles}

@router.post("/roadmap")
async def generate_personalized_roadmap(
    request: DynamicRoadmapRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    auth_user_id = assert_owner(current_user, request.user_id) if request.user_id else str(current_user["sub"])
    profile = await db.profiles.find_one({"user_id": auth_user_id}, sort=[("timestamp", -1)])
    if not profile:
        raise HTTPException(status_code=404, detail="No profile found.")

    target_role = request.target_role or profile.get("recommended_role", "Backend Engineer")
    missing = profile.get("missing_skills", ["Docker", "Kubernetes", "PostgreSQL", "CI/CD"])
    if not missing:
        missing = ["System Design", "Microservices", "Cloud Architecture"]

    p1 = missing[0] if len(missing) > 0 else "Advanced System Design"
    p2 = missing[1] if len(missing) > 1 else "Cloud Infrastructure (AWS/GCP)"
    p3 = missing[2] if len(missing) > 2 else "Production CI/CD & Testing"
    p4 = missing[3] if len(missing) > 3 else "Distributed Data Systems"

    roadmap = {
        "target_role": target_role,
        "target_level": request.target_level or profile.get("predicted_level", "SDE1"),
        "phases": [
            {
                "phase": "Day 1 - 30: Core Fundamentals",
                "priority_skill": p1,
                "learning_goals": [
                    f"Master core architecture & design patterns for {p1}",
                    f"Build hands-on playground projects demonstrating {p1} integration",
                    "Understand error handling, edge cases, and logging"
                ],
                "practical_project": f"Production-ready service implementing {p1} with automated unit tests.",
                "resources": ["Official Documentation", "Interactive Coding Labs", "System Architecture Blueprints"]
            },
            {
                "phase": "Day 31 - 60: System Depth & Scalability",
                "priority_skill": p2,
                "learning_goals": [
                    f"Integrate {p2} with backend database and caching layers",
                    "Profile latency bottlenecks, indexing, and connection pooling",
                    "Implement observability with metrics and dashboards"
                ],
                "practical_project": f"High-throughput pipeline processing async workloads using {p2}.",
                "resources": ["High Performance Architecture Patterns", "Hands-on Cloud Labs"]
            },
            {
                "phase": "Day 61 - 90: Enterprise Production Readiness",
                "priority_skill": f"{p3} & {p4}",
                "learning_goals": [
                    "Implement end-to-end CI/CD delivery pipelines",
                    "Containerize application and deploy with health probes",
                    "Conduct mock technical system design reviews"
                ],
                "practical_project": "Complete portfolio capstone project with live demo URL and GitHub CI workflow.",
                "resources": ["Cloud Native Best Practices", "Engineering Interview Playbook"]
            }
        ]
    }
    return roadmap

