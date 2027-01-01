import logging
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.database.connection import db
from app.domains.jobs.providers import (
    AdzunaAdapter,
    ArbeitnowAdapter,
    JobProvider,
    LeverPublicAdapter,
    RemotiveAdapter,
    normalize_country_code,
)

logger = logging.getLogger("domains.jobs.ingestion")

CACHE_TTL_SECONDS = 600


def is_listing_expired(job: Dict[str, Any], now: Optional[datetime] = None) -> bool:
    if job.get("freshness_status") == "expired" or job.get("status") == "closed":
        return True
    expires_at = job.get("expires_at")
    if isinstance(expires_at, str) and expires_at:
        try:
            exp_dt = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
            ref = now or datetime.now(timezone.utc)
            if exp_dt.tzinfo is None:
                exp_dt = exp_dt.replace(tzinfo=timezone.utc)
            return exp_dt <= ref
        except Exception:
            return False
    return False


def deduplicate_listings(jobs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen_ext = set()
    seen_canonical = set()
    deduped: List[Dict[str, Any]] = []
    for item in jobs:
        ext_key = (item.get("provider", ""), item.get("external_id", ""))
        canonical_key = (
            (item.get("title") or "").strip().lower(),
            (item.get("company") or "").strip().lower(),
            (item.get("country_code") or "GLOBAL").strip().upper(),
        )
        if ext_key[1] and ext_key in seen_ext:
            continue
        if canonical_key in seen_canonical:
            continue
        if ext_key[1]:
            seen_ext.add(ext_key)
        seen_canonical.add(canonical_key)
        deduped.append(item)
    return deduped


class JobIngestionService:
    def __init__(self, providers: Optional[List[JobProvider]] = None) -> None:
        self.providers: List[JobProvider] = providers or [
            AdzunaAdapter(),
            RemotiveAdapter(),
            ArbeitnowAdapter(),
            LeverPublicAdapter(),
        ]
        self._cache: Dict[str, Dict[str, Any]] = {}

    async def ingest_from_providers(
        self,
        query: str = "",
        country: Optional[str] = None,
        location: str = "",
        limit_per_provider: int = 20,
    ) -> Dict[str, Any]:
        country_code = normalize_country_code(country) or normalize_country_code(location)
        now_dt = datetime.now(timezone.utc)
        now_iso = now_dt.isoformat()
        raw_jobs: List[Dict[str, Any]] = []
        active_sources: List[str] = []
        warnings: List[str] = []
        had_provider_error = False

        for provider in self.providers:
            run_id = f"sync_{uuid.uuid4().hex[:14]}"
            started_at = datetime.now(timezone.utc).isoformat()
            result = provider.search(
                query=query,
                country_code=country_code,
                location=location,
                limit=limit_per_provider,
            )
            if result.status == "error":
                had_provider_error = True
            if result.warning:
                warnings.append(f"{provider.display_name}: {result.warning}")
            if result.jobs:
                raw_jobs.extend(result.jobs)
                active_sources.append(provider.display_name)

            try:
                await db.provider_sync_runs.insert_one({
                    "run_id": run_id,
                    "provider": provider.provider_id,
                    "query": query,
                    "country_code": country_code,
                    "status": result.status,
                    "fetched_count": len(result.jobs),
                    "warning": result.warning,
                    "started_at": started_at,
                    "completed_at": datetime.now(timezone.utc).isoformat(),
                })
            except Exception as exc:
                logger.warning(f"Could not persist provider_sync_run: {exc}")

        deduped = deduplicate_listings(raw_jobs)
        active_only = [j for j in deduped if not is_listing_expired(j, now_dt)]

        # Persist active normalized listings in db.job_listings
        for job in active_only:
            ext_id = job.get("external_id")
            if not ext_id:
                continue
            try:
                await db.job_listings.update_one(
                    {"external_id": ext_id},
                    {"$set": job},
                    upsert=True,
                )
            except Exception as exc:
                logger.warning(f"Could not persist job listing {ext_id}: {exc}")

        partial_results = had_provider_error or len(active_only) == 0
        return {
            "jobs": active_only,
            "sources": active_sources,
            "provider_warnings": warnings,
            "partial_results": partial_results,
            "country_code": country_code,
            "fetched_at": now_iso,
        }

    async def search_live_jobs(
        self,
        query: str = "",
        country: Optional[str] = None,
        location: str = "",
        remote_only: bool = False,
        employment_type: str = "",
        refresh: bool = False,
        limit: int = 24,
    ) -> Dict[str, Any]:
        country_code = normalize_country_code(country) or normalize_country_code(location)
        cache_key = f"{query.strip().lower()}|{country_code or ''}"
        now_ts = time.time()

        cached = self._cache.get(cache_key)
        if not refresh and cached and (now_ts - cached["ts"]) < CACHE_TTL_SECONDS:
            payload = dict(cached["payload"])
        else:
            payload = await self.ingest_from_providers(
                query=query,
                country=country,
                location=location,
                limit_per_provider=max(limit, 20),
            )
            if payload["jobs"]:
                self._cache[cache_key] = {"ts": now_ts, "payload": payload}

        now_dt = datetime.now(timezone.utc)
        loc_lower = (location or "").strip().lower()
        emp_lower = (employment_type or "").strip().lower()

        filtered: List[Dict[str, Any]] = []
        for job in payload["jobs"]:
            if is_listing_expired(job, now_dt):
                continue
            if remote_only and not job.get("remote"):
                continue
            if country_code and country_code != "GLOBAL":
                job_cc = (job.get("country_code") or "GLOBAL").upper()
                if job_cc not in (country_code, "GLOBAL"):
                    continue
            if loc_lower and loc_lower not in (job.get("location") or "").lower() and loc_lower not in (job.get("country_code") or "").lower():
                continue
            if emp_lower and emp_lower not in (job.get("employment_type") or "").lower():
                continue
            filtered.append(job)

        # Include persisted non-expired listings if live fetch returned nothing and persisted exist
        if not filtered:
            try:
                persisted = await db.job_listings.find({}, sort=[("last_verified_at", -1)], limit=100)
                for job in persisted:
                    job.pop("_id", None)
                    if is_listing_expired(job, now_dt):
                        continue
                    if query and query.strip().lower() not in (job.get("title", "") + " " + " ".join(job.get("skills", []))).lower():
                        continue
                    if remote_only and not job.get("remote"):
                        continue
                    if country_code and country_code != "GLOBAL" and (job.get("country_code") or "GLOBAL").upper() not in (country_code, "GLOBAL"):
                        continue
                    if loc_lower and loc_lower not in (job.get("location") or "").lower():
                        continue
                    filtered.append(job)
            except Exception as exc:
                logger.warning(f"Failed reading persisted job_listings: {exc}")

        return {
            "jobs": filtered[:limit],
            "total": len(filtered),
            "sources": payload["sources"],
            "country_code": country_code,
            "partial_results": payload["partial_results"],
            "provider_warnings": payload["provider_warnings"],
            "fetched_at": payload["fetched_at"],
        }


job_ingestion_service = JobIngestionService()
