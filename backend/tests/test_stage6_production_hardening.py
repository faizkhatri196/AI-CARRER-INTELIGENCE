import os
import sys
import unittest
import uuid

os.environ.setdefault("USE_LOCAL_DB", "true")
os.environ.setdefault("ENVIRONMENT", "development")

repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
for p in (repo_root, backend_dir):
    if p not in sys.path:
        sys.path.insert(0, p)

from fastapi import FastAPI
from fastapi.testclient import TestClient
from backend.main import app
from app.core.middleware import RateLimitMiddleware


class TestStage6ProductionHardening(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_observability_request_id_header_present(self):
        res = self.client.get("/health")
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.headers.get("X-Request-ID", "").startswith("req_"))

    def test_rate_limiter_enforces_429_on_protected_prefix(self):
        mini_app = FastAPI()
        mini_app.add_middleware(RateLimitMiddleware, max_requests=3, window_seconds=60)

        @mini_app.get("/api/v1/jobs/search")
        def dummy_search():
            return {"ok": True}

        mini_client = TestClient(mini_app)
        for _ in range(3):
            self.assertEqual(mini_client.get("/api/v1/jobs/search").status_code, 200)
        blocked = mini_client.get("/api/v1/jobs/search")
        self.assertEqual(blocked.status_code, 429)
        self.assertIn("Retry-After", blocked.headers)

    def test_full_end_to_end_candidate_journey_v1(self):
        email = f"e2e_{uuid.uuid4().hex[:8]}@example.com"
        password = "E2EPassword123!"

        # 1. Register
        reg = self.client.post(
            "/api/v1/auth/register",
            json={"name": "Global Candidate", "email": email, "password": password, "role": "candidate"},
        )
        self.assertEqual(reg.status_code, 200)
        headers = {"Authorization": f"Bearer {reg.json()['token']}"}

        # 2. Record consent
        con = self.client.post(
            "/api/v1/privacy/consents",
            json={"consent_type": "data_processing", "granted": True, "policy_version": "2027-01-v1"},
            headers=headers,
        )
        self.assertEqual(con.status_code, 200)

        # 3. Upload & verify resume
        up = self.client.post(
            "/api/v1/resumes",
            files={
                "file": (
                    "cv.txt",
                    b"Global Candidate\n"
                    b"global@example.com\n"
                    b"Location: Berlin, Germany\n"
                    b"Education: M.Sc. Computer Science\n"
                    b"Experience: Backend Engineer (2021-2025)\n"
                    b"- Reduced API latency by 45% using Python and FastAPI\n"
                    b"Skills: Python, FastAPI, Docker\n",
                    "text/plain",
                )
            },
            headers=headers,
        )
        self.assertEqual(up.status_code, 200)
        resume_id = up.json()["resume"]["resume_id"]

        ver = self.client.post(
            f"/api/v1/resumes/{resume_id}/verify",
            json={"skills": ["Python", "FastAPI", "Docker", "PostgreSQL"], "experience_years": 4.0},
            headers=headers,
        )
        self.assertEqual(ver.status_code, 200)

        # 4. Run match
        match = self.client.post(
            "/api/v1/matches",
            json={
                "job_title": "Backend Engineer",
                "job_description": "Python FastAPI PostgreSQL Kubernetes",
                "required_skills": ["Python", "FastAPI", "PostgreSQL", "Kubernetes"],
                "min_experience_years": 3.0,
                "location": "Berlin, Germany",
                "country_code": "DE",
            },
            headers=headers,
        )
        self.assertEqual(match.status_code, 200)
        self.assertIn("Kubernetes", match.json()["skills_gap"]["missing_required_skills"])

        # 5. Generate & approve tailored studio bundle
        gen = self.client.post(
            "/api/v1/resume-studio/generate",
            json={
                "job_title": "Backend Engineer",
                "company": "Berlin Tech",
                "required_skills": ["Python", "FastAPI", "Kubernetes"],
            },
            headers=headers,
        )
        self.assertEqual(gen.status_code, 200)
        doc_id = gen.json()["doc_id"]

        # 6. Prepare, approve, and submit application (manual handoff)
        prep = self.client.post(
            "/api/v1/applications/prepare",
            json={
                "job_id": "e2e_job_1",
                "job_title": "Backend Engineer",
                "company": "Berlin Tech",
                "original_url": "https://berlintech.example/jobs/1",
                "studio_doc_id": doc_id,
            },
            headers=headers,
        )
        self.assertEqual(prep.status_code, 200)
        app_id = prep.json()["app_id"]

        appr = self.client.post(
            f"/api/v1/applications/{app_id}/approve",
            json={"personal_attestation": True},
            headers=headers,
        )
        self.assertEqual(appr.status_code, 200)

        sub = self.client.post(f"/api/v1/applications/{app_id}/submit", headers=headers)
        self.assertEqual(sub.status_code, 200)
        self.assertEqual(sub.json()["status"], "MANUAL_HANDOFF")

        # 7. Export & delete account
        exp = self.client.get("/api/v1/account/export", headers=headers)
        self.assertEqual(exp.status_code, 200)
        self.assertEqual(len(exp.json()["applications"]), 1)

        dele = self.client.delete("/api/v1/account", headers=headers)
        self.assertEqual(dele.status_code, 200)


if __name__ == "__main__":
    unittest.main()
