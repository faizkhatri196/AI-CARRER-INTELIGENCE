import json
import os
import urllib.parse
import urllib.request
from abc import ABC, abstractmethod
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple


COUNTRY_ALIASES: Dict[str, str] = {
    "in": "IN",
    "india": "IN",
    "us": "US",
    "usa": "US",
    "united states": "US",
    "united states of america": "US",
    "de": "DE",
    "germany": "DE",
    "deutschland": "DE",
    "gb": "GB",
    "uk": "GB",
    "united kingdom": "GB",
    "ca": "CA",
    "canada": "CA",
    "au": "AU",
    "australia": "AU",
    "sg": "SG",
    "singapore": "SG",
    "nl": "NL",
    "netherlands": "NL",
    "fr": "FR",
    "france": "FR",
    "global": "GLOBAL",
    "remote": "GLOBAL",
}

COUNTRY_CURRENCY_MAP: Dict[str, str] = {
    "IN": "INR",
    "US": "USD",
    "DE": "EUR",
    "NL": "EUR",
    "FR": "EUR",
    "GB": "GBP",
    "CA": "CAD",
    "AU": "AUD",
    "SG": "SGD",
    "GLOBAL": "USD",
}

ADZUNA_SUPPORTED_COUNTRIES = {
    "IN": "in",
    "US": "us",
    "GB": "gb",
    "DE": "de",
    "CA": "ca",
    "AU": "au",
    "SG": "sg",
    "NL": "nl",
    "FR": "fr",
}


def normalize_country_code(country: Optional[str]) -> Optional[str]:
    if not country or not country.strip():
        return None
    cleaned = country.strip().lower()
    if cleaned in COUNTRY_ALIASES:
        return COUNTRY_ALIASES[cleaned]
    if len(cleaned) == 2 and cleaned.isalpha():
        return cleaned.upper()
    return None


class ProviderResult:
    def __init__(
        self,
        provider_id: str,
        jobs: List[Dict[str, Any]],
        status: str = "ok",
        warning: Optional[str] = None,
    ) -> None:
        self.provider_id = provider_id
        self.jobs = jobs
        self.status = status  # ok | skipped | unsupported_region | error
        self.warning = warning


class JobProvider(ABC):
    provider_id: str = "base"
    display_name: str = "Base Provider"
    licence_status: str = "unverified"
    attribution_required: bool = True
    supported_countries: Tuple[str, ...] = ("GLOBAL",)

    def _http_get_json(self, url: str, timeout: int = 8) -> Optional[Any]:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "CareerLens-AI/2.0 (Global Job Intelligence)"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                return None
            return json.loads(resp.read().decode("utf-8", errors="ignore"))

    @abstractmethod
    def search(
        self,
        query: str = "",
        country_code: Optional[str] = None,
        location: str = "",
        page: int = 1,
        limit: int = 20,
    ) -> ProviderResult:
        raise NotImplementedError


class AdzunaAdapter(JobProvider):
    provider_id = "adzuna"
    display_name = "Adzuna API"
    licence_status = "api_key_required_attribution"
    attribution_required = True
    supported_countries = tuple(sorted(ADZUNA_SUPPORTED_COUNTRIES.keys()))

    def search(
        self,
        query: str = "",
        country_code: Optional[str] = None,
        location: str = "",
        page: int = 1,
        limit: int = 20,
    ) -> ProviderResult:
        app_id = os.environ.get("ADZUNA_APP_ID", "").strip()
        app_key = os.environ.get("ADZUNA_APP_KEY", "").strip()
        if not app_id or not app_key:
            return ProviderResult(
                self.provider_id,
                [],
                status="skipped",
                warning="Adzuna credentials (ADZUNA_APP_ID / ADZUNA_APP_KEY) not configured.",
            )

        resolved_country = country_code or normalize_country_code(location)
        if not resolved_country or resolved_country == "GLOBAL":
            return ProviderResult(
                self.provider_id,
                [],
                status="unsupported_region",
                warning="Adzuna requires an explicit supported country code (e.g. IN, US, DE, GB).",
            )

        if resolved_country not in ADZUNA_SUPPORTED_COUNTRIES:
            return ProviderResult(
                self.provider_id,
                [],
                status="unsupported_region",
                warning=f"Country '{resolved_country}' is not supported by Adzuna adapter.",
            )

        adzuna_country = ADZUNA_SUPPORTED_COUNTRIES[resolved_country]
        now = datetime.now(timezone.utc)
        now_iso = now.isoformat()
        expires_iso = (now + timedelta(days=14)).isoformat()

        params: Dict[str, str] = {
            "app_id": app_id,
            "app_key": app_key,
            "results_per_page": str(min(max(limit, 1), 50)),
            "what": query or "software engineer",
        }
        if location and normalize_country_code(location) != resolved_country:
            params["where"] = location

        url = f"https://api.adzuna.com/v1/api/jobs/{adzuna_country}/search/{max(page, 1)}?{urllib.parse.urlencode(params)}"
        try:
            data = self._http_get_json(url)
        except Exception as exc:
            return ProviderResult(self.provider_id, [], status="error", warning=f"Adzuna error: {exc}")

        if not data or "results" not in data:
            return ProviderResult(self.provider_id, [], status="ok")

        currency = COUNTRY_CURRENCY_MAP.get(resolved_country, "USD")
        jobs: List[Dict[str, Any]] = []
        for j in data["results"]:
            sal_min = j.get("salary_min")
            sal_max = j.get("salary_max")
            sal_str = f"{currency} {int(sal_min):,} - {int(sal_max):,}" if sal_min and sal_max else None
            jobs.append({
                "provider": self.provider_id,
                "external_id": f"adzuna_{adzuna_country}_{j.get('id')}",
                "title": j.get("title", "Role"),
                "company": (j.get("company") or {}).get("display_name", "Unknown"),
                "country_code": resolved_country,
                "location": (j.get("location") or {}).get("display_name", resolved_country),
                "remote": "remote" in (j.get("title", "") + " " + j.get("description", "")).lower(),
                "employment_type": (j.get("contract_time") or "Full-time").replace("_", " ").title(),
                "salary": sal_str,
                "salary_min": sal_min,
                "salary_max": sal_max,
                "currency": currency,
                "salary_source": "provider_or_employer" if sal_str else None,
                "applicant_count": None,
                "applicant_count_status": "unavailable_from_source",
                "skills": [],
                "description": (j.get("description") or "")[:500],
                "original_url": j.get("redirect_url"),
                "source": f"{self.display_name} ({resolved_country})",
                "licence_status": self.licence_status,
                "attribution_required": self.attribution_required,
                "published_at": j.get("created"),
                "last_seen_at": now_iso,
                "last_verified_at": now_iso,
                "expires_at": expires_iso,
                "freshness_status": "active",
            })
        return ProviderResult(self.provider_id, jobs, status="ok")


class RemotiveAdapter(JobProvider):
    provider_id = "remotive"
    display_name = "Remotive Public API"
    licence_status = "public_feed_24h_delay_attribution_required"
    attribution_required = True
    supported_countries = ("GLOBAL", "US", "GB", "DE", "CA", "AU", "IN")

    def search(
        self,
        query: str = "",
        country_code: Optional[str] = None,
        location: str = "",
        page: int = 1,
        limit: int = 20,
    ) -> ProviderResult:
        now = datetime.now(timezone.utc)
        now_iso = now.isoformat()
        expires_iso = (now + timedelta(days=14)).isoformat()

        params = {"limit": str(min(max(limit, 1), 50))}
        if query:
            params["search"] = query
        url = f"https://remotive.com/api/remote-jobs?{urllib.parse.urlencode(params)}"
        try:
            data = self._http_get_json(url)
        except Exception as exc:
            return ProviderResult(self.provider_id, [], status="error", warning=f"Remotive error: {exc}")

        if not data or "jobs" not in data:
            return ProviderResult(self.provider_id, [], status="ok")

        jobs: List[Dict[str, Any]] = []
        for j in data["jobs"][:limit]:
            loc_str = j.get("candidate_required_location") or "Worldwide"
            inferred_cc = normalize_country_code(loc_str) or "GLOBAL"
            jobs.append({
                "provider": self.provider_id,
                "external_id": f"remotive_{j.get('id')}",
                "title": j.get("title", "Software Role"),
                "company": j.get("company_name", "Unknown Company"),
                "country_code": inferred_cc,
                "location": loc_str,
                "remote": True,
                "employment_type": (j.get("job_type") or "full_time").replace("_", " ").title(),
                "salary": j.get("salary") or None,
                "salary_min": None,
                "salary_max": None,
                "currency": COUNTRY_CURRENCY_MAP.get(inferred_cc, "USD"),
                "salary_source": "employer_provided" if j.get("salary") else None,
                "applicant_count": None,
                "applicant_count_status": "unavailable_from_source",
                "skills": [t for t in (j.get("tags") or [])[:8] if t],
                "description": (j.get("description") or "")[:500],
                "original_url": j.get("url"),
                "source": self.display_name,
                "licence_status": self.licence_status,
                "attribution_required": self.attribution_required,
                "published_at": j.get("publication_date"),
                "last_seen_at": now_iso,
                "last_verified_at": now_iso,
                "expires_at": expires_iso,
                "freshness_status": "active",
            })
        return ProviderResult(self.provider_id, jobs, status="ok")


class ArbeitnowAdapter(JobProvider):
    provider_id = "arbeitnow"
    display_name = "Arbeitnow Public API"
    licence_status = "public_feed_attribution_required"
    attribution_required = True
    supported_countries = ("DE", "NL", "GB", "FR", "GLOBAL")

    def search(
        self,
        query: str = "",
        country_code: Optional[str] = None,
        location: str = "",
        page: int = 1,
        limit: int = 20,
    ) -> ProviderResult:
        now = datetime.now(timezone.utc)
        now_iso = now.isoformat()
        expires_iso = (now + timedelta(days=14)).isoformat()

        url = f"https://www.arbeitnow.com/api/job-board-api?page={max(page, 1)}"
        try:
            data = self._http_get_json(url)
        except Exception as exc:
            return ProviderResult(self.provider_id, [], status="error", warning=f"Arbeitnow error: {exc}")

        if not data or "data" not in data:
            return ProviderResult(self.provider_id, [], status="ok")

        q_lower = (query or "").strip().lower()
        jobs: List[Dict[str, Any]] = []
        for j in data["data"]:
            title = j.get("title", "")
            tags = j.get("tags") or []
            if q_lower and q_lower not in title.lower() and not any(q_lower in t.lower() for t in tags):
                continue
            loc_str = j.get("location") or ("Remote" if j.get("remote") else "Europe")
            inferred_cc = normalize_country_code(loc_str) or ("DE" if "berlin" in loc_str.lower() or "munich" in loc_str.lower() else "GLOBAL")
            published = (
                datetime.fromtimestamp(j["created_at"], tz=timezone.utc).isoformat()
                if isinstance(j.get("created_at"), (int, float))
                else None
            )
            jobs.append({
                "provider": self.provider_id,
                "external_id": f"arbeitnow_{j.get('slug')}",
                "title": title or "Engineering Role",
                "company": j.get("company_name", "Unknown Company"),
                "country_code": inferred_cc,
                "location": loc_str,
                "remote": bool(j.get("remote")),
                "employment_type": ", ".join(j.get("job_types") or ["Full-time"]),
                "salary": None,
                "salary_min": None,
                "salary_max": None,
                "currency": COUNTRY_CURRENCY_MAP.get(inferred_cc, "EUR"),
                "salary_source": None,
                "applicant_count": None,
                "applicant_count_status": "unavailable_from_source",
                "skills": [t for t in tags[:8] if t],
                "description": (j.get("description") or "")[:500],
                "original_url": j.get("url"),
                "source": self.display_name,
                "licence_status": self.licence_status,
                "attribution_required": self.attribution_required,
                "published_at": published,
                "last_seen_at": now_iso,
                "last_verified_at": now_iso,
                "expires_at": expires_iso,
                "freshness_status": "active",
            })
            if len(jobs) >= limit:
                break
        return ProviderResult(self.provider_id, jobs, status="ok")


class LeverPublicAdapter(JobProvider):
    provider_id = "lever"
    display_name = "Lever Postings API"
    licence_status = "employer_public_postings_api"
    attribution_required = False
    supported_countries = ("GLOBAL", "US", "GB", "DE", "CA", "IN", "AU", "SG")

    def __init__(self, company_slugs: Optional[List[str]] = None) -> None:
        env_slugs = os.environ.get("LEVER_COMPANY_SLUGS", "").strip()
        self.company_slugs = company_slugs or [s.strip() for s in env_slugs.split(",") if s.strip()]

    def search(
        self,
        query: str = "",
        country_code: Optional[str] = None,
        location: str = "",
        page: int = 1,
        limit: int = 20,
    ) -> ProviderResult:
        if not self.company_slugs:
            return ProviderResult(self.provider_id, [], status="skipped", warning="No Lever company slugs configured.")

        now = datetime.now(timezone.utc)
        now_iso = now.isoformat()
        expires_iso = (now + timedelta(days=14)).isoformat()
        q_lower = (query or "").strip().lower()
        jobs: List[Dict[str, Any]] = []

        for slug in self.company_slugs[:5]:
            url = f"https://api.lever.co/v0/postings/{urllib.parse.quote(slug)}?mode=json"
            try:
                data = self._http_get_json(url)
            except Exception as exc:
                return ProviderResult(self.provider_id, jobs, status="error", warning=f"Lever ({slug}) error: {exc}")

            if not isinstance(data, list):
                continue

            for j in data:
                title = j.get("text", "")
                if q_lower and q_lower not in title.lower():
                    continue
                cats = j.get("categories") or {}
                loc_str = cats.get("location") or "Remote"
                inferred_cc = normalize_country_code(loc_str) or "GLOBAL"
                created_ms = j.get("createdAt")
                published = (
                    datetime.fromtimestamp(created_ms / 1000.0, tz=timezone.utc).isoformat()
                    if isinstance(created_ms, (int, float))
                    else None
                )
                jobs.append({
                    "provider": self.provider_id,
                    "external_id": f"lever_{slug}_{j.get('id')}",
                    "title": title or "Role",
                    "company": slug.replace("-", " ").title(),
                    "country_code": inferred_cc,
                    "location": loc_str,
                    "remote": "remote" in loc_str.lower(),
                    "employment_type": cats.get("commitment") or "Full-time",
                    "salary": None,
                    "salary_min": None,
                    "salary_max": None,
                    "currency": COUNTRY_CURRENCY_MAP.get(inferred_cc, "USD"),
                    "salary_source": None,
                    "applicant_count": None,
                    "applicant_count_status": "unavailable_from_source",
                    "skills": [],
                    "description": (j.get("descriptionPlain") or "")[:500],
                    "original_url": j.get("hostedUrl"),
                    "source": f"Lever ({slug})",
                    "licence_status": self.licence_status,
                    "attribution_required": self.attribution_required,
                    "published_at": published,
                    "last_seen_at": now_iso,
                    "last_verified_at": now_iso,
                    "expires_at": expires_iso,
                    "freshness_status": "active",
                })
                if len(jobs) >= limit:
                    break
        return ProviderResult(self.provider_id, jobs, status="ok")
