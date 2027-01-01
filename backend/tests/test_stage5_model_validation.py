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
from app.core.security import create_access_token
from app.domains.ml.validation_pipeline import (
    evaluate_outcome_dataset,
    evaluate_ranking_dataset,
    group_split_records,
)


class TestStage5ModelValidation(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.recruiter_headers = {
            "Authorization": f"Bearer {create_access_token({'sub': 'rec_stage5', 'name': 'ML Lead', 'role': 'recruiter', 'organization': 'CareerLens'})}"
        }
        self.candidate_headers = {
            "Authorization": f"Bearer {create_access_token({'sub': 'cand_stage5', 'name': 'Cand', 'role': 'candidate', 'organization': 'Independent'})}"
        }

    def test_group_split_prevents_candidate_leakage(self):
        records = [
            {"candidate_id": f"cand_{i // 3}", "job_id": f"job_{i}", "consent_for_eval": True}
            for i in range(60)
        ]
        train, test = group_split_records(records, group_key="candidate_id", test_ratio=0.25)
        train_cands = {r["candidate_id"] for r in train}
        test_cands = {r["candidate_id"] for r in test}
        self.assertEqual(train_cands & test_cands, set())
        self.assertEqual(len(train) + len(test), 60)

    def test_ranking_evaluation_filters_non_consented_and_compares_baseline(self):
        records = []
        for i in range(40):
            cid = f"cand_{i // 4}"
            # Non-consented noise should be excluded
            records.append({
                "candidate_id": cid,
                "consent_for_eval": False,
                "relevant": True,
                "model_score": 0.1,
                "baseline_score": 0.9,
            })
            # Consented records where model outperforms baseline
            for j in range(4):
                rel = 1 if j == 0 else 0
                records.append({
                    "candidate_id": cid,
                    "consent_for_eval": True,
                    "relevant": bool(rel),
                    "model_score": 0.95 if rel else 0.2,
                    "baseline_score": 0.3 if rel else 0.8,
                })

        rep = evaluate_ranking_dataset(records, dataset_provenance="test_consented_feedback_v1")
        self.assertEqual(rep["status"], "evaluated")
        self.assertEqual(rep["sample_counts"]["consented"], 160)
        self.assertGreater(rep["metrics"]["model"]["ndcg_at_5"], rep["metrics"]["baseline"]["ndcg_at_5"])
        self.assertTrue(rep["eligible_for_production"])

    def test_outcome_calibration_gate_rejects_insufficient_or_uncalibrated(self):
        small_records = [
            {
                "candidate_id": f"c_{i}",
                "consent_for_eval": True,
                "interview_invitation_within_30_days": i % 2 == 0,
                "predicted_probability": 0.8 if i % 2 == 0 else 0.2,
            }
            for i in range(25)
        ]
        rep_small = evaluate_outcome_dataset(small_records, dataset_provenance="small_outcomes")
        self.assertEqual(rep_small["status"], "insufficient_validated_outcome_data")
        self.assertFalse(rep_small["eligible_for_production"])

        # Uncalibrated dataset (ECE > 0.10) -> rejected by calibration gate
        uncalibrated_records = []
        for i in range(240):
            positive = i % 3 == 0
            uncalibrated_records.append({
                "candidate_id": f"c_{i}",
                "consent_for_eval": True,
                "country_code": "IN" if i % 2 == 0 else "US",
                "interview_invitation_within_30_days": positive,
                "predicted_probability": 0.82 if positive else 0.15,
            })
        rep_uncal = evaluate_outcome_dataset(uncalibrated_records, dataset_provenance="uncalibrated_v1")
        self.assertEqual(rep_uncal["status"], "evaluated")
        self.assertFalse(rep_uncal["eligible_for_production"])

        # Large well-calibrated dataset (ECE <= 0.10, ROC-AUC >= 0.65) -> eligible
        calibrated_records = []
        for i in range(240):
            positive = i % 3 == 0
            calibrated_records.append({
                "candidate_id": f"c_{i}",
                "consent_for_eval": True,
                "country_code": "IN" if i % 2 == 0 else "US",
                "interview_invitation_within_30_days": positive,
                "predicted_probability": 0.95 if positive else 0.05,
            })
        rep_ok = evaluate_outcome_dataset(calibrated_records, dataset_provenance="verified_outcomes_v1")
        self.assertEqual(rep_ok["status"], "evaluated")
        self.assertTrue(rep_ok["eligible_for_production"])
        self.assertLessEqual(rep_ok["metrics"]["ece"], 0.10)
        self.assertGreaterEqual(rep_ok["metrics"]["roc_auc"], 0.65)
        self.assertIn("IN", rep_ok["metrics"]["subgroups"])

    def test_model_registry_evaluate_and_rollback_api(self):
        # Candidate forbidden
        r_forbid = self.client.post(
            "/api/v1/models/evaluate",
            json={
                "model_version": "ranker-v1",
                "task_type": "ranking",
                "dataset_provenance": "test",
                "records": [],
            },
            headers=self.candidate_headers,
        )
        self.assertEqual(r_forbid.status_code, 403)

        records = [
            {
                "candidate_id": f"cand_{i // 4}",
                "consent_for_eval": True,
                "relevant": (i % 4 == 0),
                "model_score": 0.9 if (i % 4 == 0) else 0.1,
                "baseline_score": 0.4 if (i % 4 == 0) else 0.6,
            }
            for i in range(120)
        ]

        v1 = f"ranker-v1-{uuid.uuid4().hex[:6]}"
        v2 = f"ranker-v2-{uuid.uuid4().hex[:6]}"

        res1 = self.client.post(
            "/api/v1/models/evaluate",
            json={
                "model_version": v1,
                "task_type": "ranking",
                "dataset_provenance": "consented_eval_set_1",
                "records": records,
                "promote_if_eligible": True,
            },
            headers=self.recruiter_headers,
        )
        self.assertEqual(res1.status_code, 200)
        self.assertEqual(res1.json()["status"], "active")

        res2 = self.client.post(
            "/api/v1/models/evaluate",
            json={
                "model_version": v2,
                "task_type": "ranking",
                "dataset_provenance": "consented_eval_set_2",
                "records": records,
                "promote_if_eligible": True,
            },
            headers=self.recruiter_headers,
        )
        self.assertEqual(res2.status_code, 200)
        self.assertEqual(res2.json()["status"], "active")

        # Rollback back to v1
        rb = self.client.post(f"/api/v1/models/{v1}/rollback", headers=self.recruiter_headers)
        self.assertEqual(rb.status_code, 200)
        self.assertEqual(rb.json()["model"]["status"], "active")

        listing = self.client.get("/api/v1/models", headers=self.recruiter_headers)
        self.assertEqual(listing.status_code, 200)
        self.assertGreaterEqual(len(listing.json()["models"]), 2)


if __name__ == "__main__":
    unittest.main()
