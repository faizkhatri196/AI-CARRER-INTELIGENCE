from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, Query

from app.core.security import require_recruiter
from app.database.connection import db
from app.domains.jobs.ingestion import is_listing_expired, job_ingestion_service
from app.domains.jobs.providers import COUNTRY_CURRENCY_MAP, normalize_country_code

router = APIRouter(prefix="/api/v1", tags=["v1-jobs-market"])


@router.get("/jobs/search")
async def search_jobs_v1(
    q: str = Query("", description="Role, skill, or keyword query"),
    country: Optional[str] = Query(None, description="Country name or ISO-2 code (e.g. IN, US, DE, India)"),
    location: str = Query("", description="City or region filter"),
    remote: bool = Query(False, description="Filter remote roles only"),
    employment_type: str = Query("", description="Employment type filter"),
    refresh: bool = Query(False, description="Bypass cache and fetch fresh listings"),
    limit: int = Query(24, ge=1, le=50),
):
    return await job_ingestion_service.search_live_jobs(
        query=q,
        country=country,
        location=location,
        remote_only=remote,
        employment_type=employment_type,
        refresh=refresh,
        limit=limit,
    )


@router.post("/jobs/ingest")
async def trigger_job_ingestion_v1(
    q: str = Query("", description="Optional seed query"),
    country: Optional[str] = Query(None, description="Optional country code"),
    current_user: Dict[str, Any] = Depends(require_recruiter),
):
    return await job_ingestion_service.ingest_from_providers(query=q, country=country)


@router.get("/market/insights")
async def get_market_insights_v1(
    role: str = Query("Software Engineer"),
    country: Optional[str] = Query(None, description="Country name or ISO-2 code"),
):
    country_code = normalize_country_code(country)
    now_dt = datetime.now(timezone.utc)
    listings = await db.job_listings.find({}, sort=[("last_verified_at", -1)], limit=200)

    role_lower = role.strip().lower()
    matching: List[Dict[str, Any]] = []
    skill_counts: Dict[str, int] = {}
    observed_salaries: List[Dict[str, Any]] = []

    for job in listings:
        if is_listing_expired(job, now_dt):
            continue
        if country_code and country_code != "GLOBAL":
            if (job.get("country_code") or "GLOBAL").upper() not in (country_code, "GLOBAL"):
                continue
        text_blob = f"{job.get('title', '')} {' '.join(job.get('skills', []))}".lower()
        if role_lower and role_lower not in text_blob:
            continue
        matching.append(job)
        for s in job.get("skills", []):
            if s:
                skill_counts[s] = skill_counts.get(s, 0) + 1
        if job.get("salary_min") and job.get("salary_max"):
            observed_salaries.append({
                "min": job["salary_min"],
                "max": job["salary_max"],
                "currency": job.get("currency") or COUNTRY_CURRENCY_MAP.get(country_code or "GLOBAL", "USD"),
                "source": job.get("source"),
            })

    top_skills = [
        {"skill": k, "demand_count": v}
        for k, v in sorted(skill_counts.items(), key=lambda item: item[1], reverse=True)[:10]
    ]

    snapshot = {
        "role": role,
        "country_code": country_code or "GLOBAL",
        "observed_active_listings": len(matching),
        "top_skills": top_skills,
        "salary_observations_count": len(observed_salaries),
        "salary_samples": observed_salaries[:5],
        "salary_status": "observed_from_live_providers" if observed_salaries else "insufficient_licensed_salary_data",
        "applicant_competition_status": "unavailable_from_source",
        "observation_date": now_dt.isoformat(),
        "data_provenance": "persisted_live_job_listings",
    }

    await db.market_snapshots.insert_one(dict(snapshot))
    return snapshot
