import os
import sys
import unittest
import uuid
from unittest.mock import MagicMock, patch

os.environ.setdefault("USE_LOCAL_DB", "true")
os.environ.setdefault("ENVIRONMENT", "development")

repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
for p in (repo_root, backend_dir):
    if p not in sys.path:
        sys.path.insert(0, p)

from fastapi.testclient import TestClient
from backend.main import app


class TestStage4StudioAndAgent(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def _register_and_upload(self, name: str):
        email = f"stage4_{uuid.uuid4().hex[:8]}@example.com"
        reg = self.client.post(
            "/api/v1/auth/register",
            json={"name": name, "email": email, "password": "StrongPassword123!", "role": "candidate"},
        )
        self.assertEqual(reg.status_code, 200)
        headers = {"Authorization": f"Bearer {reg.json()['token']}"}
        resume_bytes = (
            b"Stage Four Candidate\n"
            b"stage4@example.com\n"
            b"Location: Bangalore, India\n"
            b"Education: B.Tech Computer Science\n"
            b"Experience: Backend Engineer (2022-2025)\n"
            b"- Built Python FastAPI services reducing p95 latency by 35%\n"
            b"Skills: Python, FastAPI, PostgreSQL\n"
        )
        up = self.client.post(
            "/api/v1/resumes",
            files={"file": ("resume.txt", resume_bytes, "text/plain")},
            headers=headers,
        )
        self.assertEqual(up.status_code, 200)
        return headers

    def test_resume_studio_grounded_generation_versioning_and_export(self):
        h_a = self._register_and_upload("Candidate A")
        h_b = self._register_and_upload("Candidate B")

        gen1 = self.client.post(
            "/api/v1/resume-studio/generate",
            json={
                "job_title": "Backend Platform Engineer",
                "company": "Acme Cloud",
                "required_skills": ["Python", "FastAPI", "Kubernetes"],
                "preferred_skills": ["Docker"],
            },
            headers=h_a,
        )
        self.assertEqual(gen1.status_code, 200)
        d1 = gen1.json()
        self.assertEqual(d1["version"], 1)
        self.assertFalse(d1["approved_by_candidate"])
        self.assertIn("Python", d1["ats_keyword_suggestions"]["grounded_in_experience"])
        self.assertIn("Kubernetes", d1["ats_keyword_suggestions"]["missing_from_profile_do_not_fabricate"])
        self.assertNotIn("Kubernetes", d1["resume_markdown"])
        self.assertIn("35%", d1["resume_markdown"])

        # Cross-user approval rejected
        self.assertEqual(
            self.client.post(f"/api/v1/resume-studio/versions/{d1['doc_id']}/approve", json={}, headers=h_b).status_code,
            403,
        )

        # Candidate approves v1 and exports PDF/DOCX
        app_v1 = self.client.post(
            f"/api/v1/resume-studio/versions/{d1['doc_id']}/approve",
            json={"approval_notes": "Verified bullets"},
            headers=h_a,
        )
        self.assertEqual(app_v1.status_code, 200)
        self.assertTrue(app_v1.json()["document"]["approved_by_candidate"])

        pdf_res = self.client.get(f"/api/v1/resume-studio/versions/{d1['doc_id']}/export?format=pdf", headers=h_a)
        self.assertEqual(pdf_res.status_code, 200)
        self.assertTrue(pdf_res.content.startswith(b"%PDF"))

        docx_res = self.client.get(f"/api/v1/resume-studio/versions/{d1['doc_id']}/export?format=docx", headers=h_a)
        self.assertEqual(docx_res.status_code, 200)
        self.assertGreater(len(docx_res.content), 100)

        # Generate v2 and compare
        gen2 = self.client.post(
            "/api/v1/resume-studio/generate",
            json={"job_title": "Senior Python Engineer", "company": "Beta AI", "required_skills": ["Python"]},
            headers=h_a,
        )
        self.assertEqual(gen2.status_code, 200)
        d2 = gen2.json()
        self.assertEqual(d2["version"], 2)

        cmp_res = self.client.get(
            f"/api/v1/resume-studio/versions/{d2['doc_id']}/compare?base_doc_id={d1['doc_id']}",
            headers=h_a,
        )
        self.assertEqual(cmp_res.status_code, 200)
        self.assertEqual(cmp_res.json()["base_version"], 1)
        self.assertEqual(cmp_res.json()["target_version"], 2)

    def test_sensitive_fields_pause_manual_handoff_and_cross_user(self):
        h_a = self._register_and_upload("Candidate A")
        h_b = self._register_and_upload("Candidate B")

        prep = self.client.post(
            "/api/v1/applications/prepare",
            json={
                "job_id": "ext_job_1",
                "job_title": "Backend Engineer",
                "company": "Manual Corp",
                "original_url": "https://careers.manualcorp.example/jobs/1",
                "provider": "unsupported_board",
                "questions": [
                    {"id": "q1", "type": "work_authorisation", "label": "Are you authorized to work in India?"}
                ],
            },
            headers=h_a,
        )
        self.assertEqual(prep.status_code, 200)
        app_data = prep.json()
        app_id = app_data["app_id"]
        self.assertEqual(app_data["status"], "PAUSED")
        self.assertEqual(len(app_data["sensitive_fields_pending"]), 1)

        # Cannot submit while sensitive fields are pending
        sub_blocked = self.client.post(f"/api/v1/applications/{app_id}/submit", headers=h_a)
        self.assertEqual(sub_blocked.status_code, 409)

        # Cross-user approve/submit denied
        self.assertEqual(self.client.post(f"/api/v1/applications/{app_id}/approve", json={}, headers=h_b).status_code, 403)
        self.assertEqual(self.client.post(f"/api/v1/applications/{app_id}/submit", headers=h_b).status_code, 403)

        # Candidate approves and submits -> unsupported provider transitions to MANUAL_HANDOFF
        appr = self.client.post(
            f"/api/v1/applications/{app_id}/approve",
            json={"personal_attestation": True, "sensitive_field_answers": {"q1": "Yes"}},
            headers=h_a,
        )
        self.assertEqual(appr.status_code, 200)
        self.assertEqual(appr.json()["status"], "APPROVED")

        sub_ok = self.client.post(f"/api/v1/applications/{app_id}/submit", headers=h_a)
        self.assertEqual(sub_ok.status_code, 200)
        self.assertEqual(sub_ok.json()["status"], "MANUAL_HANDOFF")
        self.assertEqual(sub_ok.json()["handoff_url"], "https://careers.manualcorp.example/jobs/1")

    def test_rules_mode_limits_revocation_lever_and_duplicate_prevention(self):
        h_a = self._register_and_upload("Candidate Rules")

        # Configure rules_based policy with max 1/day
        pol = self.client.post(
            "/api/v1/automation/policies",
            json={
                "enabled": True,
                "mode": "rules_based",
                "target_roles": ["Backend Engineer"],
                "countries": ["IN"],
                "employment_types": ["Full-time"],
                "minimum_match_score": 75,
                "max_applications_per_day": 1,
            },
            headers=h_a,
        )
        self.assertEqual(pol.status_code, 200)

        # Prepare eligible Lever application
        prep1 = self.client.post(
            "/api/v1/applications/prepare",
            json={
                "job_id": "lever_job_100",
                "job_title": "Backend Engineer",
                "company": "Lever Demo Co",
                "location": "Bangalore, India",
                "country_code": "IN",
                "employment_type": "Full-time",
                "provider": "lever",
                "lever_site": "leverdemo",
                "lever_posting_id": "post_100",
                "match_score": 85,
                "idempotency_key": "idem_lever_100",
            },
            headers=h_a,
        )
        self.assertEqual(prep1.status_code, 200)
        app1_id = prep1.json()["app_id"]

        # Mock Lever API 200 OK
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.content = b'{"applicationId": "lever_app_999"}'
        mock_resp.json.return_value = {"applicationId": "lever_app_999"}

        old_key = os.environ.get("LEVER_APPLY_API_KEY")
        os.environ["LEVER_APPLY_API_KEY"] = "test_lever_key"
        try:
            with patch("app.domains.automation.ats_adapters.httpx.Client") as mock_client:
                mock_client.return_value.__enter__.return_value.post.return_value = mock_resp
                sub1 = self.client.post(f"/api/v1/applications/{app1_id}/submit", headers=h_a)
                self.assertEqual(sub1.status_code, 200)
                self.assertEqual(sub1.json()["status"], "SUBMITTED")
                self.assertEqual(sub1.json()["confirmation_id"], "lever_app_999")
        finally:
            if old_key is None:
                os.environ.pop("LEVER_APPLY_API_KEY", None)
            else:
                os.environ["LEVER_APPLY_API_KEY"] = old_key

        # Duplicate submission on same application -> 409
        dup1 = self.client.post(f"/api/v1/applications/{app1_id}/submit", headers=h_a)
        self.assertEqual(dup1.status_code, 409)

        # Second application with same job_id -> 409 duplicate prevented
        prep_dup = self.client.post(
            "/api/v1/applications/prepare",
            json={
                "job_id": "lever_job_100",
                "job_title": "Backend Engineer",
                "company": "Lever Demo Co",
                "country_code": "IN",
                "match_score": 85,
            },
            headers=h_a,
        )
        self.assertEqual(
            self.client.post(f"/api/v1/applications/{prep_dup.json()['app_id']}/submit", headers=h_a).status_code,
            409,
        )

        # Different job -> blocked by daily limit (1/1) -> 403
        prep2 = self.client.post(
            "/api/v1/applications/prepare",
            json={
                "job_id": "lever_job_200",
                "job_title": "Backend Engineer",
                "company": "Second Co",
                "country_code": "IN",
                "match_score": 90,
            },
            headers=h_a,
        )
        self.assertEqual(
            self.client.post(f"/api/v1/applications/{prep2.json()['app_id']}/submit", headers=h_a).status_code,
            403,
        )

        # Revoke policy -> blocked -> 403
        rev = self.client.post("/api/v1/automation/policies/revoke", headers=h_a)
        self.assertEqual(rev.status_code, 200)
        self.assertFalse(rev.json()["enabled"])

        # Provider failure test (Lever returns 500) -> status FAILED, never faked as SUBMITTED
        prep3 = self.client.post(
            "/api/v1/applications/prepare",
            json={
                "job_id": "lever_job_300",
                "job_title": "Backend Engineer",
                "company": "Failing Lever Co",
                "provider": "lever",
                "lever_site": "failco",
                "lever_posting_id": "post_300",
            },
            headers=h_a,
        )
        app3_id = prep3.json()["app_id"]
        self.client.post(f"/api/v1/applications/{app3_id}/approve", json={"personal_attestation": True}, headers=h_a)

        mock_fail = MagicMock()
        mock_fail.status_code = 500
        mock_fail.text = "Internal Server Error"
        os.environ["LEVER_APPLY_API_KEY"] = "test_lever_key"
        try:
            with patch("app.domains.automation.ats_adapters.httpx.Client") as mock_client:
                mock_client.return_value.__enter__.return_value.post.return_value = mock_fail
                sub_fail = self.client.post(f"/api/v1/applications/{app3_id}/submit", headers=h_a)
                self.assertEqual(sub_fail.status_code, 200)
                self.assertEqual(sub_fail.json()["status"], "FAILED")
        finally:
            os.environ.pop("LEVER_APPLY_API_KEY", None)

        # Audit events recorded
        events_res = self.client.get("/api/v1/automation/events", headers=h_a)
        self.assertEqual(events_res.status_code, 200)
        self.assertGreaterEqual(len(events_res.json()["events"]), 4)


if __name__ == "__main__":
    unittest.main()
