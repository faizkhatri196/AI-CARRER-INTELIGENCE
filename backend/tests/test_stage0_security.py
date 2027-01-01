import os
import sys
import unittest
from unittest.mock import AsyncMock

os.environ.setdefault("USE_LOCAL_DB", "true")
os.environ.setdefault("ENVIRONMENT", "development")

repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
for p in (repo_root, backend_dir):
    if p not in sys.path:
        sys.path.insert(0, p)

from fastapi.testclient import TestClient
from backend.main import app
from app.core.config import settings
from app.core.security import hash_password, verify_password, create_access_token
from app.database.connection import ResilientDatabase, DatabaseUnavailableError


class TestStage0Security(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.user_a_token = create_access_token({
            "sub": "user_a_123",
            "name": "Alice",
            "role": "candidate",
            "organization": "Independent",
        })
        self.user_b_token = create_access_token({
            "sub": "user_b_456",
            "name": "Bob",
            "role": "candidate",
            "organization": "Independent",
        })
        self.recruiter_org_a_token = create_access_token({
            "sub": "rec_a_1",
            "name": "Recruiter A",
            "role": "recruiter",
            "organization": "OrgAlpha",
        })
        self.recruiter_org_b_token = create_access_token({
            "sub": "rec_b_1",
            "name": "Recruiter B",
            "role": "recruiter",
            "organization": "OrgBeta",
        })

    def test_no_wildcard_cors_and_no_hardcoded_mongo_uri(self):
        self.assertNotIn("*", settings.CORS_ORIGINS)
        self.assertEqual(settings.MONGO_URI, os.environ.get("MONGO_URI", "").strip())

    def test_no_plaintext_password_fallback(self):
        self.assertFalse(verify_password("my_secret_pw", "my_secret_pw"))
        hashed = hash_password("my_secret_pw")
        self.assertTrue(verify_password("my_secret_pw", hashed))
        self.assertFalse(verify_password("wrong_pw", hashed))

    def test_unauthenticated_requests_rejected_401(self):
        r1 = self.client.get("/api/candidates/profile/user_a_123")
        self.assertEqual(r1.status_code, 401)

        r2 = self.client.post("/api/candidates/analyze-job-match", json={
            "user_id": "user_a_123",
            "job_title": "Backend Engineer",
            "job_description": "Python FastAPI",
        })
        self.assertEqual(r2.status_code, 401)

        r3 = self.client.get("/api/jobs")
        self.assertEqual(r3.status_code, 401)

        r4 = self.client.post("/api/feedback", json={
            "user_id": "user_a_123",
            "item_id": "job_1",
            "item_type": "job_match",
            "rating": 5,
            "relevant": True,
        })
        self.assertEqual(r4.status_code, 401)

    def test_cross_user_access_denied_403(self):
        headers_a = {"Authorization": f"Bearer {self.user_a_token}"}
        r_get = self.client.get("/api/candidates/profile/user_b_456", headers=headers_a)
        self.assertEqual(r_get.status_code, 403)

        r_put = self.client.put(
            "/api/candidates/profile/user_b_456",
            json={"name": "Hijacked"},
            headers=headers_a,
        )
        self.assertEqual(r_put.status_code, 403)

        r_del = self.client.delete("/api/candidates/profile/user_b_456", headers=headers_a)
        self.assertEqual(r_del.status_code, 403)

        r_apps = self.client.get("/api/candidates/applications/user_b_456", headers=headers_a)
        self.assertEqual(r_apps.status_code, 403)

    def test_candidate_cannot_access_recruiter_endpoints_403(self):
        headers_cand = {"Authorization": f"Bearer {self.user_a_token}"}
        r_create_job = self.client.post(
            "/api/jobs",
            json={
                "title": "AI Engineer",
                "description": "Build ML systems",
                "required_skills": ["Python"],
            },
            headers=headers_cand,
        )
        self.assertEqual(r_create_job.status_code, 403)

        r_analytics = self.client.get("/api/analytics/recruiter/some_job_id", headers=headers_cand)
        self.assertEqual(r_analytics.status_code, 403)

    def test_cross_organization_job_access_denied_403(self):
        headers_org_a = {"Authorization": f"Bearer {self.recruiter_org_a_token}"}
        headers_org_b = {"Authorization": f"Bearer {self.recruiter_org_b_token}"}

        create_res = self.client.post(
            "/api/jobs",
            json={
                "title": "Security Engineer",
                "description": "AppSec and cloud security",
                "required_skills": ["Python", "AWS"],
            },
            headers=headers_org_a,
        )
        self.assertEqual(create_res.status_code, 200)
        job_id = create_res.json()["id"]

        # Org B recruiter cannot view or modify Org A's job
        get_res = self.client.get(f"/api/jobs/{job_id}", headers=headers_org_b)
        self.assertEqual(get_res.status_code, 403)

        patch_res = self.client.patch(f"/api/jobs/{job_id}/status?status=closed", headers=headers_org_b)
        self.assertEqual(patch_res.status_code, 403)

    def test_no_silent_local_fallback_when_mongo_fails(self):
        old_use_local = os.environ.pop("USE_LOCAL_DB", None)
        try:
            broken_db = ResilientDatabase("mongodb://127.0.0.1:27017", "test_db")
            self.assertFalse(broken_db.use_local)

            class _FailingColl:
                async def count_documents(self, *args, **kwargs):
                    raise ConnectionError("MongoDB connection refused")

            broken_db.mongo_db = {"users": _FailingColl()}

            import asyncio
            with self.assertRaises(DatabaseUnavailableError):
                asyncio.run(broken_db.users.count_documents({}))

            self.assertFalse(broken_db.use_local)
        finally:
            if old_use_local is not None:
                os.environ["USE_LOCAL_DB"] = old_use_local


if __name__ == "__main__":
    unittest.main()
