import os
import sys
import unittest

repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
for p in (repo_root, backend_dir):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.services.resume_parser import parse_complete_resume
from app.services.matching_engine import matching_engine
from app.models.schemas import JobCreate

PROFILES = {
    "fresh_grad_py_react": b"Rohan Patel\nrohan@example.com\nEducation: B.Tech Computer Science\nSkills: Python, React, JavaScript, Git\nProjects: Task Manager built with React and Flask.",
    "senior_backend": b"Ananya Iyer\nananya@example.com\nExperience: Senior Backend Engineer at CloudScale (2019-2025).\nArchitected microservices in Python, FastAPI, PostgreSQL, Docker, Kubernetes, AWS. Reduced p95 latency by 42%.",
    "data_scientist": b"Vikram Rao\nvikram@example.com\nExperience: Data Scientist (2021-2025).\nSkills: Python, SQL, Pandas, Scikit-learn, Machine Learning, Statistics.",
    "ai_engineer_rag": b"Meera Nair\nmeera@example.com\nExperience: AI Engineer (2022-2025).\nBuilt RAG pipelines with LangChain, Vector Databases, FAISS, PyTorch, FastAPI, Python.",
    "frontend_no_ml": b"Karan Shah\nkaran@example.com\nExperience: Frontend Developer (2021-2025).\nSkills: React, TypeScript, Next.js, Tailwind CSS, HTML5, CSS3, JavaScript.",
    "career_switcher": b"Neha Gupta\nneha@example.com\nExperience: Operations Analyst (2018-2024).\nSkills: Excel, SQL, Python, Git\nProjects: Automated inventory reporting scripts.",
    "missing_dates": b"Arjun Mehta\narjun@example.com\nExperience: Software Developer at FinTech Co.\nSkills: Java, Spring Boot, SQL, Docker.",
    "weakly_structured": b"dev guy knows python docker sql maybe react worked on apis",
    "strong_skills_unrelated_edu": b"Sana Khan\nsana@example.com\nEducation: B.A. History\nExperience: Staff Backend Engineer (2018-2025).\nSkills: Go, Python, Kubernetes, AWS, PostgreSQL, Microservices.",
    "overqualified_backend": b"Devendra Verma\ndev@example.com\nExperience: Principal Engineer (2012-2025).\nSkills: Python, FastAPI, PostgreSQL, Docker, Kubernetes, AWS, System Design, Redis.",
}

JOB_AI_ENG = JobCreate(
    title="AI Engineer",
    department="AI",
    description="Build LLM and RAG pipelines using Python, PyTorch, LangChain, Vector Databases, and FastAPI.",
    required_skills=["Python", "Machine Learning", "RAG", "Vector Databases", "FastAPI"],
    preferred_skills=["PyTorch", "Docker"],
    min_experience_years=2.0,
)

JOB_FRONTEND = JobCreate(
    title="Frontend Engineer",
    department="Web",
    description="Build responsive web interfaces with React, TypeScript, Tailwind CSS, and Next.js.",
    required_skills=["React", "TypeScript", "JavaScript", "Tailwind CSS"],
    preferred_skills=["Next.js"],
    min_experience_years=2.0,
)


class TestIntelligenceRegression(unittest.TestCase):
    def test_scenario_a_different_resumes_produce_different_skills_and_scores(self):
        parsed_fe = parse_complete_resume(PROFILES["frontend_no_ml"], "fe.txt")
        parsed_ai = parse_complete_resume(PROFILES["ai_engineer_rag"], "ai.txt")

        self.assertIn("React", parsed_fe.explicit_skills)
        self.assertNotIn("PyTorch", parsed_fe.explicit_skills)
        self.assertIn("PyTorch", parsed_ai.explicit_skills)
        self.assertNotIn("React", parsed_ai.explicit_skills)

        res_fe_on_ai = matching_engine.calculate_match(parsed_fe, JOB_AI_ENG, "c_fe", "j_ai")
        res_ai_on_ai = matching_engine.calculate_match(parsed_ai, JOB_AI_ENG, "c_ai", "j_ai")

        self.assertGreater(res_ai_on_ai.overall_fit_score, res_fe_on_ai.overall_fit_score)
        self.assertFalse(res_fe_on_ai.mandatory_skills_met)
        self.assertGreater(len(res_fe_on_ai.missing_requirements), 2)

    def test_scenario_b_same_resume_against_two_different_jobs(self):
        parsed_fe = parse_complete_resume(PROFILES["frontend_no_ml"], "fe.txt")
        match_fe = matching_engine.calculate_match(parsed_fe, JOB_FRONTEND, "c1", "j_fe")
        match_ai = matching_engine.calculate_match(parsed_fe, JOB_AI_ENG, "c1", "j_ai")

        self.assertGreater(match_fe.overall_fit_score, match_ai.overall_fit_score)
        self.assertTrue(match_fe.mandatory_skills_met)
        self.assertFalse(match_ai.mandatory_skills_met)
        self.assertNotEqual(match_fe.missing_requirements, match_ai.missing_requirements)

    def test_all_ten_profiles_parse_and_score_with_no_silent_fallbacks(self):
        for name, raw in PROFILES.items():
            parsed = parse_complete_resume(raw, f"{name}.txt")
            match = matching_engine.calculate_match(parsed, JOB_AI_ENG, name, "j_ai")
            self.assertEqual(match.calculation_status, "ok", f"Failed on {name}")
            self.assertIsInstance(match.overall_fit_score, int)
            self.assertIsInstance(match.limitations, list)

        # Missing dates profile should report limitation instead of fabricating years
        parsed_nodates = parse_complete_resume(PROFILES["missing_dates"], "missing_dates.txt")
        match_nodates = matching_engine.calculate_match(parsed_nodates, JOB_AI_ENG, "nodates", "j_ai")
        self.assertTrue(any("employment date" in lim.lower() for lim in match_nodates.limitations))

    def test_empty_resume_does_not_return_silent_05_similarity(self):
        empty_parsed = parse_complete_resume(b"", "empty.txt")
        res = matching_engine.calculate_match(empty_parsed, JOB_AI_ENG, "empty", "j_ai")
        self.assertEqual(res.calculation_status, "insufficient_text")
        self.assertEqual(res.category_scores.semantic_relevance, 0.0)
        self.assertEqual(res.confidence, "low")


if __name__ == "__main__":
    unittest.main()
