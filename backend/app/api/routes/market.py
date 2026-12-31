from typing import Optional
from fastapi import APIRouter, Query
from app.services.job_market_service import job_market_service
from ml.rag_retriever import job_rag_retriever

router = APIRouter(prefix="/api/market", tags=["market"])


@router.get("/jobs")
async def search_live_jobs(
    q: str = Query("", description="Role, skill, or keyword query"),
    location: str = Query("", description="Location filter"),
    remote: bool = Query(False, description="Filter remote roles only"),
    employment_type: str = Query("", description="Employment type filter"),
    refresh: bool = Query(False, description="Bypass cache and fetch fresh listings"),
    limit: int = Query(24, ge=1, le=50),
):
    return job_market_service.search_jobs(
        query=q,
        location=location,
        remote_only=remote,
        employment_type=employment_type,
        refresh=refresh,
        limit=limit,
    )


@router.get("/salary")
async def get_salary_intelligence(
    role: str = Query("Software Engineer"),
):
    matches = job_rag_retriever.retrieve_matching_jobs(role, top_k=10)
    stats = job_rag_retriever.get_role_statistics(matches)
    return {
        "role": role,
        "recommended_role": stats.get("recommended_role", role),
        "estimated_avg_lpa": stats.get("avg_salary_lpa"),
        "salary_range_lpa": stats.get("salary_range_lpa"),
        "sample_size": len(matches),
        "data_source": "ai_job_market.csv (2,000-row dataset archive)",
        "provenance_note": "Dataset-derived statistical range, not an individual employer offer.",
    }
