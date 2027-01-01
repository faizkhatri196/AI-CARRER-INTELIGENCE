import asyncio
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone

os.environ.setdefault("USE_LOCAL_DB", "true")
os.environ.setdefault("ENVIRONMENT", "development")

repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
for p in (repo_root, backend_dir):
    if p not in sys.path:
        sys.path.insert(0, p)

from fastapi.testclient import TestClient
from backend.main import app
from app.database.connection import db
from app.domains.jobs.ingestion import JobIngestionService, deduplicate_listings, is_listing_expired
from app.domains.jobs.providers import AdzunaAdapter, JobProvider, ProviderResult, normalize_country_code


class _MockSuccessProvider(JobProvider):
    provider_id = "mock_live"
    display_name = "Mock Live Provider"
    licence_status = "licensed_api"
    attribution_required = True
    supported_countries = ("IN", "US", "DE")

    def search(self, query="", country_code=None, location="", page=1, limit=20):
        now = datetime.now(timezone.utc)
        cc = country_code or "IN"
        return ProviderResult(
            self.provider_id,
            [
                {
                    "provider": self.provider_id,
                    "external_id": f"mock_{cc}_1",
                    "title": "Backend Engineer",
                    "company": "Acme Cloud",
                    "country_code": cc,
                    "location": cc,
                    "remote": False,
                    "employment_type": "Full-time",
                    "salary": None,
                    "salary_min": 120000 if cc == "US" else 2400000,
                    "salary_max": 160000 if cc == "US" else 3200000,
                    "currency": "USD" if cc == "US" else ("EUR" if cc == "DE" else "INR"),
                    "salary_source": "employer_provided",
                    "applicant_count": None,
                    "applicant_count_status": "unavailable_from_source",
                    "skills": ["Python", "FastAPI"],
                    "description": "Build scalable APIs",
                    "original_url": f"https://example.com/jobs/{cc}/1",
                    "source": self.display_name,
                    "licence_status": self.licence_status,
                    "published_at": now.isoformat(),
                    "last_seen_at": now.isoformat(),
                    "last_verified_at": now.isoformat(),
                    "expires_at": (now + timedelta(days=7)).isoformat(),
                    "freshness_status": "active",
                },
                {
                    "provider": self.provider_id,
                    "external_id": f"mock_{cc}_expired",
                    "title": "Expired Role",
                    "company": "Old Corp",
                    "country_code": cc,
                    "location": cc,
                    "remote": False,
                    "employment_type": "Full-time",
                    "skills": ["Python"],
                    "original_url": "https://example.com/jobs/expired",
                    "source": self.display_name,
                    "licence_status": self.licence_status,
                    "expires_at": (now - timedelta(days=1)).isoformat(),
                    "freshness_status": "active",
                },
            ],
            status="ok",
        )


class _MockFailingProvider(JobProvider):
    provider_id = "mock_offline"
    display_name = "Offline Provider"
    licence_status = "licensed_api"

    def search(self, query="", country_code=None, location="", page=1, limit=20):
        return ProviderResult(self.provider_id, [], status="error", warning="Connection timed out")


class TestStage2JobMarket(unittest.TestCase):
    def test_country_normalization_and_adzuna_unsupported_region(self):
        self.assertEqual(normalize_country_code("India"), "IN")
        self.assertEqual(normalize_country_code("United States"), "US")
        self.assertEqual(normalize_country_code("Germany"), "DE")

        old_id = os.environ.get("ADZUNA_APP_ID")
        old_key = os.environ.get("ADZUNA_APP_KEY")
        os.environ["ADZUNA_APP_ID"] = "test_id"
        os.environ["ADZUNA_APP_KEY"] = "test_key"
        try:
            adapter = AdzunaAdapter()
            res = adapter.search(query="python", country_code="BR")
            self.assertEqual(res.status, "unsupported_region")
            self.assertEqual(res.jobs, [])
            self.assertIn("not supported", res.warning)
        finally:
            if old_id is None:
                os.environ.pop("ADZUNA_APP_ID", None)
            else:
                os.environ["ADZUNA_APP_ID"] = old_id
            if old_key is None:
                os.environ.pop("ADZUNA_APP_KEY", None)
            else:
                os.environ["ADZUNA_APP_KEY"] = old_key

    def test_deduplication_and_expiry_filtering(self):
        now = datetime.now(timezone.utc)
        jobs = [
            {"provider": "a", "external_id": "1", "title": "AI Engineer", "company": "Beta", "country_code": "US"},
            {"provider": "b", "external_id": "2", "title": "ai engineer", "company": "beta", "country_code": "US"},
        ]
        deduped = deduplicate_listings(jobs)
        self.assertEqual(len(deduped), 1)
        self.assertTrue(is_listing_expired({"expires_at": (now - timedelta(hours=1)).isoformat()}, now))
        self.assertFalse(is_listing_expired({"expires_at": (now + timedelta(hours=1)).isoformat()}, now))

    def test_provider_offline_returns_partial_warning_and_no_csv_fallback(self):
        asyncio.run(db.job_listings.delete_many({}))
        svc = JobIngestionService(providers=[_MockFailingProvider()])
        res = asyncio.run(svc.search_live_jobs(query="python", country="India", refresh=True))
        self.assertTrue(res["partial_results"])
        self.assertEqual(res["jobs"], [])
        self.assertTrue(any("Connection timed out" in w for w in res["provider_warnings"]))
        self.assertNotIn("Dataset Archive (ai_job_market.csv)", res["sources"])

    def test_country_search_excludes_expired_and_persists_active(self):
        asyncio.run(db.job_listings.delete_many({}))
        svc = JobIngestionService(providers=[_MockSuccessProvider(), _MockFailingProvider()])

        res_in = asyncio.run(svc.search_live_jobs(query="Backend", country="India", refresh=True))
        self.assertEqual(res_in["country_code"], "IN")
        self.assertTrue(res_in["partial_results"])
        self.assertEqual(len(res_in["jobs"]), 1)
        self.assertEqual(res_in["jobs"][0]["currency"], "INR")
        self.assertEqual(res_in["jobs"][0]["applicant_count_status"], "unavailable_from_source")

        res_de = asyncio.run(svc.search_live_jobs(query="Backend", country="Germany", refresh=True))
        self.assertEqual(res_de["country_code"], "DE")
        self.assertEqual(len(res_de["jobs"]), 1)
        self.assertEqual(res_de["jobs"][0]["currency"], "EUR")

        # Market insights endpoint reflects persisted live data with provenance
        client = TestClient(app)
        insights = client.get("/api/v1/market/insights?role=Backend&country=Germany")
        self.assertEqual(insights.status_code, 200)
        body = insights.json()
        self.assertEqual(body["country_code"], "DE")
        self.assertEqual(body["observed_active_listings"], 1)
        self.assertEqual(body["applicant_competition_status"], "unavailable_from_source")


if __name__ == "__main__":
    unittest.main()
