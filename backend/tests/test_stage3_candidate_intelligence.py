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

from fastapi.testclient import TestClient
from backend.main import app
from app.domains.intelligence.matching import evaluate_candidate_job_match


class TestStage3CandidateIntelligence(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def _register_and_upload(self, name: str, resume_bytes: bytes):
        email = f"stage3_{uuid.uuid4().hex[:8]}@example.com"
        reg = self.client.post(
            "/api/v1/auth/register",
            json={"name": name, "email": email, "password": "StrongPassword123!", "role": "candidate"},
        )
        self.assertEqual(reg.status_code, 200)
        headers = {"Authorization": f"Bearer {reg.json()['token']}"}
        up = self.client.post(
            "/api/v1/resumes",
            files={"file": ("resume.txt", resume_bytes, "text/plain")},
            headers=headers,
        )
        self.assertEqual(up.status_code, 200)
        return headers, up.json()["resume"]["resume_id"]

    def test_different_resumes_and_different_jobs_and_verification_effect(self):
        backend_resume = (
            b"Ananya Iyer\nananya@example.com\nLocation: Bangalore, India\n"
            b"Education: B.Tech Computer Science\n"
            b"Experience: Senior Backend Engineer (2020-2025)\n"
            b"- Architected Python and FastAPI microservices reducing latency by 40%\n"
            b"Skills: Python, FastAPI, PostgreSQL, Docker\n"
        )
        frontend_resume = (
            b"Karan Shah\nkaran@example.com\nLocation: Mumbai, India\n"
            b"Education: B.E. Information Technology\n"
            b"Experience: Frontend Developer (2021-2025)\n"
            b"- Built React and TypeScript UI components\n"
            b"Skills: React, TypeScript, JavaScript, Tailwind CSS\n"
        )

        h_be, res_be_id = self._register_and_upload("Ananya Iyer", backend_resume)
        h_fe, _ = self._register_and_upload("Karan Shah", frontend_resume)

        backend_job = {
            "job_title": "Backend Platform Engineer",
            "job_description": "Build scalable Python FastAPI microservices with Kubernetes and PostgreSQL.",
            "required_skills": ["Python", "FastAPI", "PostgreSQL", "Kubernetes"],
            "preferred_skills": ["Docker", "Redis"],
            "min_experience_years": 3.0,
            "location": "India",
            "country_code": "IN",
        }
        frontend_job = {
            "job_title": "Frontend Engineer",
            "job_description": "Build responsive web applications with React, TypeScript, and Tailwind CSS.",
            "required_skills": ["React", "TypeScript", "Tailwind CSS"],
            "preferred_skills": ["Next.js"],
            "min_experience_years": 2.0,
            "location": "India",
            "country_code": "IN",
        }

        # 1. Different resumes against same backend job
        m_be = self.client.post("/api/v1/matches", json=backend_job, headers=h_be)
        m_fe = self.client.post("/api/v1/matches", json=backend_job, headers=h_fe)
        self.assertEqual(m_be.status_code, 200)
        self.assertEqual(m_fe.status_code, 200)
        d_be = m_be.json()
        d_fe = m_fe.json()
        self.assertGreater(d_be["match_score"], d_fe["match_score"])
        self.assertEqual(d_be["score_type"], "deterministic_compatibility")
        self.assertIsNone(d_be["interview_probability"])
        self.assertEqual(d_be["probability_status"], "insufficient_validated_outcome_data")
        self.assertIn("Kubernetes", d_be["skills_gap"]["missing_required_skills"])
        self.assertTrue(len(d_be["evidence"]) >= 2)

        # 2. Same resume (frontend) against two different jobs
        m_fe_on_fe = self.client.post("/api/v1/matches", json=frontend_job, headers=h_fe).json()
        self.assertGreater(m_fe_on_fe["match_score"], d_fe["match_score"])
        self.assertGreater(
            m_fe_on_fe["ats_readiness"]["keyword_coverage_pct"],
            d_fe["ats_readiness"]["keyword_coverage_pct"],
        )

        # 3. Candidate corrects/verifies extracted skills -> subsequent match updates
        verify_res = self.client.post(
            f"/api/v1/resumes/{res_be_id}/verify",
            json={"skills": ["Python", "FastAPI", "PostgreSQL", "Docker", "Kubernetes"]},
            headers=h_be,
        )
        self.assertEqual(verify_res.status_code, 200)
        m_be_after = self.client.post("/api/v1/matches", json=backend_job, headers=h_be).json()
        self.assertGreater(m_be_after["match_score"], d_be["match_score"])
        self.assertEqual(m_be_after["skills_gap"]["missing_required_skills"], [])

        # 4. Cross-user access & unauthenticated checks
        match_id = d_be["match_id"]
        self.assertEqual(self.client.get(f"/api/v1/matches/{match_id}").status_code, 401)
        self.assertEqual(self.client.get(f"/api/v1/matches/{match_id}", headers=h_fe).status_code, 403)
        self.assertEqual(self.client.get(f"/api/v1/matches/{match_id}", headers=h_be).status_code, 200)

    def test_missing_information_reported_as_unavailable_and_reproducible(self):
        minimal_profile = {
            "skills": ["Python"],
            "experience_years": 0.0,
            "education": [],
            "location": "",
            "email": None,
            "phone": None,
        }
        job = {
            "title": "Backend Engineer",
            "description": "Python FastAPI engineer",
            "required_skills": ["Python", "FastAPI"],
            "min_experience_years": 2.0,
            "location": "Berlin, Germany",
            "country_code": "DE",
        }
        r1 = evaluate_candidate_job_match("cand_1", minimal_profile, job, raw_text="")
        r2 = evaluate_candidate_job_match("cand_1", minimal_profile, job, raw_text="")

        self.assertEqual(r1["match_score"], r2["match_score"])
        self.assertEqual(r1["components"], r2["components"])
        self.assertEqual(r1["components"]["experience"]["status"], "unavailable")
        self.assertEqual(r1["components"]["education"]["status"], "unavailable")
        self.assertEqual(r1["components"]["location"]["status"], "unavailable")
        self.assertEqual(r1["ats_readiness"]["score"], 0)
        self.assertTrue(len(r1["limitations"]) >= 3)


if __name__ == "__main__":
    unittest.main()
