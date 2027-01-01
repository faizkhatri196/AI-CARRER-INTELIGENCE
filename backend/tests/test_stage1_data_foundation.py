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
from app.services.storage_service import object_storage


class TestStage1DataFoundation(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_end_to_end_candidate_lifecycle_and_deletion(self):
        email = f"stage1_{uuid.uuid4().hex[:8]}@example.com"
        password = "StrongPassword123!"

        # 1. Register user via v1
        reg_res = self.client.post(
            "/api/v1/auth/register",
            json={
                "name": "Stage One Candidate",
                "email": email,
                "password": password,
                "role": "candidate",
            },
        )
        self.assertEqual(reg_res.status_code, 200)
        token = reg_res.json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        me_res = self.client.get("/api/v1/auth/me", headers=headers)
        self.assertEqual(me_res.status_code, 200)

        # 2. Check default consents (model_training_opt_in must default to False)
        consents_res = self.client.get("/api/v1/privacy/consents", headers=headers)
        self.assertEqual(consents_res.status_code, 200)
        self.assertFalse(consents_res.json()["effective_consents"]["model_training_opt_in"])

        grant_res = self.client.post(
            "/api/v1/privacy/consents",
            json={"consent_type": "data_processing", "granted": True, "policy_version": "2027-01-v1"},
            headers=headers,
        )
        self.assertEqual(grant_res.status_code, 200)

        # 3. Upload resume v1 -> stored in private object storage + versioned + task tracked
        resume_bytes_v1 = (
            b"Stage One Candidate\n"
            b"stage1@example.com\n"
            b"Experience: Backend Engineer (2022-2025)\n"
            b"Skills: Python, FastAPI, Docker, PostgreSQL\n"
        )
        up1 = self.client.post(
            "/api/v1/resumes",
            files={"file": ("resume_v1.txt", resume_bytes_v1, "text/plain")},
            headers=headers,
        )
        self.assertEqual(up1.status_code, 200)
        up1_data = up1.json()
        resume_id_1 = up1_data["resume"]["resume_id"]
        object_key_1 = up1_data["resume"]["object_key"]
        task_id_1 = up1_data["task_id"]
        self.assertEqual(up1_data["resume"]["version"], 1)
        self.assertIsNotNone(object_storage.get_object(object_key_1))

        # Check task status
        task_res = self.client.get(f"/api/v1/tasks/{task_id_1}", headers=headers)
        self.assertEqual(task_res.status_code, 200)
        self.assertEqual(task_res.json()["status"], "completed")

        # 4. Upload resume v2
        up2 = self.client.post(
            "/api/v1/resumes",
            files={"file": ("resume_v2.txt", resume_bytes_v1 + b"Kubernetes, Redis\n", "text/plain")},
            headers=headers,
        )
        self.assertEqual(up2.status_code, 200)
        self.assertEqual(up2.json()["resume"]["version"], 2)

        list_res = self.client.get("/api/v1/resumes", headers=headers)
        self.assertEqual(list_res.status_code, 200)
        self.assertEqual(len(list_res.json()["resumes"]), 2)

        # 5. Verify and correct extracted fields
        verify_res = self.client.post(
            f"/api/v1/resumes/{resume_id_1}/verify",
            json={
                "skills": ["Python", "FastAPI", "Kubernetes"],
                "experience_years": 4.0,
                "recommended_role": "Senior Backend Engineer",
            },
            headers=headers,
        )
        self.assertEqual(verify_res.status_code, 200)
        self.assertTrue(verify_res.json()["extraction"]["verified_by_user"])

        prof_res = self.client.get("/api/v1/candidate/me", headers=headers)
        self.assertEqual(prof_res.status_code, 200)
        self.assertTrue(prof_res.json()["profile"]["verified_by_user"])
        self.assertIn("Kubernetes", prof_res.json()["profile"]["skills"])

        # 6. Cross-user isolation check on resume & task
        other_reg = self.client.post(
            "/api/v1/auth/register",
            json={
                "name": "Other User",
                "email": f"other_{uuid.uuid4().hex[:8]}@example.com",
                "password": password,
                "role": "candidate",
            },
        )
        other_headers = {"Authorization": f"Bearer {other_reg.json()['token']}"}
        self.assertEqual(self.client.get(f"/api/v1/resumes/{resume_id_1}", headers=other_headers).status_code, 403)
        self.assertEqual(self.client.get(f"/api/v1/tasks/{task_id_1}", headers=other_headers).status_code, 403)

        # 7. Export account data
        export_res = self.client.get("/api/v1/account/export", headers=headers)
        self.assertEqual(export_res.status_code, 200)
        self.assertEqual(len(export_res.json()["resume_versions"]), 2)

        # 8. Delete account -> files removed from storage and login fails
        del_res = self.client.delete("/api/v1/account", headers=headers)
        self.assertEqual(del_res.status_code, 200)
        self.assertEqual(del_res.json()["deleted_files"], 2)
        self.assertIsNone(object_storage.get_object(object_key_1))

        login_after = self.client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": password},
        )
        self.assertEqual(login_after.status_code, 401)


if __name__ == "__main__":
    unittest.main()
