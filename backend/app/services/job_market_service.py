import os
import time
import logging
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
import urllib.request
import urllib.parse
import json

from ml.rag_retriever import job_rag_retriever

logger = logging.getLogger("job_market")

CACHE_TTL_SECONDS = 600  # 10 minutes


class LiveJobMarketService:
    """
    Aggregates live job postings from documented public APIs (Remotive, Arbeitnow,
    and optional Adzuna when ADZUNA_APP_ID / ADZUNA_APP_KEY are configured),
    with deduplication, freshness tracking, and transparent fallback to
    ai_job_market.csv when external APIs are unreachable.
    """

    def __init__(self):
        self._cache: Dict[str, Any] = {"ts": 0.0, "jobs": [], "sources": []}

    def _http_get_json(self, url: str, timeout: int = 8) -> Optional[Dict[str, Any]]:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "CareerLens-AI/2.0 (Educational/Recruitment Platform)"}
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                return None
            return json.loads(resp.read().decode("utf-8", errors="ignore"))

    def _fetch_remotive(self, query: str = "", limit: int = 20) -> List[Dict[str, Any]]:
        now_iso = datetime.now(timezone.utc).isoformat()
        params = {"limit": str(limit)}
        if query:
            params["search"] = query
        url = f"https://remotive.com/api/remote-jobs?{urllib.parse.urlencode(params)}"
        data = self._http_get_json(url)
        if not data or "jobs" not in data:
            return []

        results = []
        for j in data["jobs"][:limit]:
            results.append({
                "external_id": f"remotive_{j.get('id')}",
                "title": j.get("title", "Software Role"),
                "company": j.get("company_name", "Unknown Company"),
                "location": j.get("candidate_required_location") or "Remote",
                "remote": True,
                "employment_type": (j.get("job_type") or "full_time").replace("_", " ").title(),
                "salary": j.get("salary") or None,
                "salary_source": "employer_provided" if j.get("salary") else None,
                "skills": [t for t in (j.get("tags") or [])[:8] if t],
                "description": (j.get("description") or "")[:400],
                "original_url": j.get("url"),
                "source": "Remotive Public API",
                "published_at": j.get("publication_date"),
                "last_fetched": now_iso,
                "freshness_status": "live_verified",
            })
        return results

    def _fetch_arbeitnow(self, query: str = "", limit: int = 20) -> List[Dict[str, Any]]:
        now_iso = datetime.now(timezone.utc).isoformat()
        url = "https://www.arbeitnow.com/api/job-board-api"
        data = self._http_get_json(url)
        if not data or "data" not in data:
            return []

        q_lower = (query or "").strip().lower()
        results = []
        for j in data["data"]:
            title = j.get("title", "")
            tags = j.get("tags") or []
            if q_lower and q_lower not in title.lower() and not any(q_lower in t.lower() for t in tags):
                continue
            results.append({
                "external_id": f"arbeitnow_{j.get('slug')}",
                "title": title or "Engineering Role",
                "company": j.get("company_name", "Unknown Company"),
                "location": j.get("location") or ("Remote" if j.get("remote") else "Global"),
                "remote": bool(j.get("remote")),
                "employment_type": ", ".join(j.get("job_types") or ["Full-time"]),
                "salary": None,
                "salary_source": None,
                "skills": [t for t in tags[:8] if t],
                "description": (j.get("description") or "")[:400],
                "original_url": j.get("url"),
                "source": "Arbeitnow Public API",
                "published_at": (
                    datetime.fromtimestamp(j["created_at"], tz=timezone.utc).isoformat()
                    if isinstance(j.get("created_at"), (int, float))
                    else None
                ),
                "last_fetched": now_iso,
                "freshness_status": "live_verified",
            })
            if len(results) >= limit:
                break
        return results

    def _fetch_adzuna(self, query: str = "", location: str = "in", limit: int = 15) -> List[Dict[str, Any]]:
        app_id = os.environ.get("ADZUNA_APP_ID", "").strip()
        app_key = os.environ.get("ADZUNA_APP_KEY", "").strip()
        if not app_id or not app_key:
            return []

        country = "in" if "india" in (location or "india").lower() or location == "in" else "us"
        now_iso = datetime.now(timezone.utc).isoformat()
        params = urllib.parse.urlencode({
            "app_id": app_id,
            "app_key": app_key,
            "results_per_page": str(limit),
            "what": query or "software engineer",
        })
        url = f"https://api.adzuna.com/v1/api/jobs/{country}/search/1?{params}"
        data = self._http_get_json(url)
        if not data or "results" not in data:
            return []

        results = []
        for j in data["results"]:
            sal_min = j.get("salary_min")
            sal_max = j.get("salary_max")
            sal_str = f"{int(sal_min):,} - {int(sal_max):,}" if sal_min and sal_max else None
            results.append({
                "external_id": f"adzuna_{j.get('id')}",
                "title": j.get("title", "Role"),
                "company": (j.get("company") or {}).get("display_name", "Unknown"),
                "location": (j.get("location") or {}).get("display_name", country.upper()),
                "remote": "remote" in (j.get("title", "") + j.get("description", "")).lower(),
                "employment_type": j.get("contract_time") or "Full-time",
                "salary": sal_str,
                "salary_source": "provider_or_employer" if sal_str else None,
                "skills": [],
                "description": (j.get("description") or "")[:400],
                "original_url": j.get("redirect_url"),
                "source": f"Adzuna API ({country.upper()})",
                "published_at": j.get("created"),
                "last_fetched": now_iso,
                "freshness_status": "live_verified",
            })
        return results

    def _fallback_dataset_jobs(self, query: str = "", limit: int = 12) -> List[Dict[str, Any]]:
        now_iso = datetime.now(timezone.utc).isoformat()
        matches = job_rag_retriever.retrieve_matching_jobs(query or "software engineer python", top_k=limit)
        results = []
        for j in matches:
            results.append({
                "external_id": f"dataset_{j.get('job_id')}",
                "title": j.get("job_title", "Software Engineer"),
                "company": j.get("company_name", "Dataset Company"),
                "location": j.get("location", "Various"),
                "remote": "remote" in str(j.get("employment_type", "")).lower(),
                "employment_type": j.get("employment_type", "Full-time"),
                "salary": f"${j.get('salary_range_usd')} USD" if j.get("salary_range_usd") else None,
                "salary_source": "dataset_archive",
                "skills": j.get("skills_required", []),
                "description": f"Industry: {j.get('industry', 'Tech')} | Level: {j.get('experience_level', 'Mid')}",
                "original_url": None,
                "source": "Dataset Archive (ai_job_market.csv)",
                "published_at": None,
                "last_fetched": now_iso,
                "freshness_status": "archive_fallback",
            })
        return results

    def search_jobs(
        self,
        query: str = "",
        location: str = "",
        remote_only: bool = False,
        employment_type: str = "",
        refresh: bool = False,
        limit: int = 24,
    ) -> Dict[str, Any]:
        now = time.time()
        use_cache = (
            not refresh
            and not query
            and (now - self._cache["ts"]) < CACHE_TTL_SECONDS
            and len(self._cache["jobs"]) > 0
        )

        if use_cache:
            raw_jobs = list(self._cache["jobs"])
            active_sources = list(self._cache["sources"])
        else:
            raw_jobs = []
            active_sources = []
            for fetcher, label in [
                (lambda: self._fetch_adzuna(query=query, location=location), "Adzuna API"),
                (lambda: self._fetch_remotive(query=query), "Remotive Public API"),
                (lambda: self._fetch_arbeitnow(query=query), "Arbeitnow Public API"),
            ]:
                try:
                    items = fetcher()
                    if items:
                        raw_jobs.extend(items)
                        active_sources.append(label)
                except Exception as e:
                    logger.warning(f"{label} fetch failed: {e}")

            if not raw_jobs:
                raw_jobs = self._fallback_dataset_jobs(query=query, limit=limit)
                active_sources = ["Dataset Archive (ai_job_market.csv)"]

            # Deduplicate by normalized (title, company)
            seen = set()
            deduped = []
            for item in raw_jobs:
                key = (item.get("title", "").strip().lower(), item.get("company", "").strip().lower())
                if key not in seen:
                    seen.add(key)
                    deduped.append(item)
            raw_jobs = deduped

            if not query:
                self._cache = {"ts": now, "jobs": raw_jobs, "sources": active_sources}

        # Apply filters
        loc_lower = (location or "").strip().lower()
        emp_lower = (employment_type or "").strip().lower()
        filtered = []
        for job in raw_jobs:
            if remote_only and not job.get("remote"):
                continue
            if loc_lower and loc_lower not in (job.get("location") or "").lower():
                continue
            if emp_lower and emp_lower not in (job.get("employment_type") or "").lower():
                continue
            filtered.append(job)

        return {
            "jobs": filtered[:limit],
            "total": len(filtered),
            "sources": active_sources,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }


job_market_service = LiveJobMarketService()
