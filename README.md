# CareerLens AI — Talent Screening & Career Intelligence

> **Enterprise AI, ML, and NLP Platform for Candidate Career Intelligence, Skills-Gap Analysis, and Multi-Resume Talent Screening.**

[![CI/CD Pipeline](https://github.com/faizkhatri196/AI-CARRER-INTELIGENCE/actions/workflows/ci-cd.yml/badge.svg)](https://github.com/faizkhatri196/AI-CARRER-INTELIGENCE/actions)
[![Live Demo](https://img.shields.io/badge/Live_Demo-Vercel-blue)](https://ai-carrer-inteligence.vercel.app/)
[![Python](https://img.shields.io/badge/Python-3.10-green)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Backend-teal)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18-blue)](https://react.dev/)

---

## Overview

**CareerLens AI** (`AI Career & Recruitment Intelligence`) is a dual-sided talent intelligence and recruitment screening platform:

1. **Candidate Career Intelligence:** Parses uploaded resumes (PDF, DOCX, TXT) using spaCy NER and structured regex extraction, compares LinkedIn profiles against resumes to detect positioning discrepancies, extracts 20+ profile and job-fit features, matches candidates against a 2,000-row job market dataset (`ai_job_market.csv`) via TF-IDF cosine similarity, predicts job roles and compensation levels, identifies missing skills for a target role, and generates a prioritized 30/60/90-day learning roadmap plus ATS-ready resume rewrites (Markdown, ReportLab PDF, python-docx).
2. **Recruiter Recruitment Intelligence:** Enables hiring teams to define structured job requisitions with configurable scoring weights, bulk-ingest up to 250 resumes asynchronously with SHA-256 deduplication, rank applicants across an 8-dimension deterministic scoring rubric (100 points), run anonymized fair screening with audit trails, compare candidates side-by-side, and export analytics in CSV and PDF formats.

---

## Reported Results & Model Evaluation

### Project Benchmark Summary
- **82%** — Reported job-role prediction accuracy
- **10,000+** — Training & evaluation dataset samples in the full ML pipeline
- **20+** — Engineered profile and job-alignment analysis features

### In-Repository Reproducible Evaluation (`/api/ml/evaluation`)
To keep API responses deterministic and self-contained without requiring external training datasets at runtime, `backend/app/ml/evaluation.py` (`MLEvaluationService`) also ships a reproducible 20-feature Random Forest benchmark (`CareerIntelligence-RF-V2`) evaluated on a 1,200-sample synthetic split (960 train / 240 test) and persisted to `backend/data/ml_evaluation_report.json`. That endpoint exposes tree-based feature importances, confusion matrix counts, and regression/classification diagnostics directly to the Recruiter ML Evaluation view.

---

## System Architecture

```
Resume / LinkedIn Input (PDF, DOCX, TXT, or Profile Text)
        │
        ▼
Document Extraction (PyPDF2 · python-docx · UTF-8 + SHA-256 Dedup)
        │
        ▼
Text Preprocessing & Section Segmentation
        │
        ▼
NER & Structured Entity Extraction (spaCy en_core_web_sm / blank('en') + Regex)
        │
        ▼
Feature Engineering (20+ Features: Skill Coverage, Experience Ratio, Metrics, ATS)
        │
        ▼
TF-IDF Vectorization & Cosine Similarity (scikit-learn · ai_job_market.csv)
        │
        ▼
Job-Role & Compensation Prediction (TF-IDF RAG + RandomForestRegressor/Classifier)
        │
        ▼
Candidate Intelligence & 8-Dimension Scoring Engine
        │
        ▼
Skills-Gap Analysis (Explicit, Inferred & Transferable Skills vs. Target Role)
        │
        ▼
Personalized 30/60/90-Day Learning Recommendations & Resume Studio
```

### Application Stack

```
┌──────────────────────────────────────────────────────────────────┐
│                 Frontend: React 18 + Vite + Tailwind             │
│        Candidate Dashboard  │  Recruiter Dashboard  │  Auth      │
└───────────────────────────────┬──────────────────────────────────┘
                                │ REST API (Axios / Vercel Proxy)
                                ▼
┌──────────────────────────────────────────────────────────────────┐
│                   Backend: FastAPI + Uvicorn                     │
├──────────────────────────────────────────────────────────────────┤
│ • Auth & RBAC (JWT + bcrypt)                                     │
│ • Resume Parser (PyPDF2, python-docx, spaCy NER, SHA-256)        │
│ • Skill Inference Engine (Taxonomy, Synonyms, Context Rules)     │
│ • LinkedIn vs. Resume Discrepancy Analyzer                       │
│ • 20-Feature Extractor & TF-IDF Job Market RAG Retriever         │
│ • 8-Dimension Deterministic Job Matching Engine                  │
│ • Async Batch Queue Worker (up to 250 resumes) & Fairness Audit  │
│ • Resume Studio (Google X-Y-Z Optimizer, ReportLab PDF, DOCX)    │
│ • Grounded Career Chatbot (LangChain + Groq w/ Offline Fallback) │
├───────────────────────────────┬──────────────────────────────────┤
│ MongoDB Atlas (Motor)         │ Datasets & ML Artifacts          │
│ + Automatic Local JSON        │ • ai_job_market.csv (2,000 rows) │
│   Fallback (ResilientDB)      │ • salary_data.csv                │
│                               │ • ml_evaluation_report.json      │
└───────────────────────────────┴──────────────────────────────────┘
```

---

## 20 Engineered Features (`backend/app/ml/feature_engineering.py`)

| # | Feature | Description |
| :--- | :--- | :--- |
| 1 | `required_skill_coverage` | Ratio of required job skills matched (explicit + inferred) |
| 2 | `preferred_skill_coverage` | Ratio of preferred/bonus skills matched |
| 3 | `tfidf_similarity` | TF-IDF cosine similarity between job description and resume text |
| 4 | `total_experience_years` | Extracted total years of professional experience |
| 5 | `experience_requirement_ratio` | Candidate experience divided by job minimum (capped at 2.0) |
| 6 | `project_count` | Number of parsed technical projects |
| 7 | `project_with_metrics_ratio` | Share of projects containing quantified impact metrics |
| 8 | `action_verb_count` | Count of strong engineering action verbs |
| 9 | `quantified_metric_count` | Count of numeric business/system metrics (`%`, `$`, scale) |
| 10 | `ats_formatting_score` | Structural ATS compatibility score (normalized 0–1) |
| 11 | `content_quality_score` | Resume content richness score (normalized 0–1) |
| 12 | `degree_level_code` | Encoded education level (1 = Bachelor, 2 = Master, 3 = PhD) |
| 13 | `cs_field_relevance` | Binary indicator for CS / Data / AI / IT academic background |
| 14 | `inferred_skills_count` | Capabilities inferred from project & architecture context |
| 15 | `transferable_skills_count` | Cross-domain transferable capabilities identified |
| 16 | `domain_title_overlap` | Token overlap between target job title and resume text |
| 17 | `has_github` | Presence of GitHub profile URL |
| 18 | `has_linkedin` | Presence of LinkedIn profile URL |
| 19 | `has_contact_details` | Completeness of email and phone contact details |
| 20 | `evidence_density_score` | Density of verbs, metrics, and inferred skills per 100 words |

---

## 8-Dimension Explainable Scoring Rubric (`backend/app/services/matching_engine.py`)

Candidate fit is evaluated deterministically across configurable weights (defaulting to 100 points):

1. **Required Technical Skills (25 pts):** Match coverage against mandatory requirements (explicit + inferred).
2. **Semantic Skill Relevance (15 pts):** TF-IDF cosine similarity between candidate profile and job description.
3. **Experience Alignment (15 pts):** Verified duration against role minimums.
4. **Project & Practical Evidence (15 pts):** Project count and quantified project metrics.
5. **Responsibility Match (10 pts):** Density of engineering action verbs.
6. **Domain Relevance (10 pts):** Alignment with job title and department keywords.
7. **Preferred Skills & Certifications (5 pts):** Coverage of preferred tools and frameworks.
8. **Quantified Impact & Metrics (5 pts):** Verified numeric outcomes across the resume.

---

## API Endpoints

### Core & Health
- `GET /` — API status and active database mode
- `GET /health` — Deployment health probe
- `GET /ready` — Database connection and readiness status

### Authentication
- `POST /api/auth/register` — Register Candidate or Recruiter
- `POST /api/auth/login` — Sign in and issue JWT

### Candidate Career Intelligence & Skills-Gap Analysis
- `POST /api/candidates/upload` — Parse resume (PDF/DOCX/TXT), match against `ai_job_market.csv`, predict role/level/salary, and identify missing skills
- `GET /api/candidates/profile/{user_id}` — Retrieve latest candidate assessment profile
- `POST /api/candidates/analyze-job-match` — Evaluate candidate against a specific target job description
- `GET /api/candidates/discover-roles/{user_id}` — Discover matching roles, present/missing skills, and transition difficulty
- `POST /api/candidates/roadmap` — Generate a prioritized 30/60/90-day learning roadmap
- `POST /api/linkedin/analyze` — Compare LinkedIn profile text against resume for skill & metric discrepancies

### Recruiter & Multi-Resume Screening
- `POST /api/jobs` / `GET /api/jobs` / `POST /api/jobs/extract` — Manage job openings and extract JD requirements
- `POST /api/screening/upload-batch` — Ingest up to 250 resumes asynchronously
- `GET /api/screening/batch/{batch_id}` — Poll batch processing progress
- `GET /api/screening/jobs/{job_id}/candidates` — Ranked candidate pool
- `POST /api/screening/candidates/{id}/shortlist` — Toggle candidate shortlist status
- `POST /api/screening/candidates/override` — Record human score override & audit note
- `POST /api/screening/compare` — Side-by-side candidate comparison
- `GET /api/screening/jobs/{job_id}/fairness-audit` — Anonymized screening & fairness audit
- `GET /api/screening/jobs/{job_id}/export/csv` & `/export/pdf` — Export candidate reports

### Resume Studio, Analytics, Chatbot & ML Metrics
- `POST /api/resume/improve` / `/rewrite` / `/download/pdf` / `/download/docx` — Resume optimization and export
- `GET /api/analytics/recruiter/{job_id}` — Score & experience distributions
- `POST /api/chat` — Grounded career & recruitment assistant
- `GET /api/ml/evaluation` — Reproducible model benchmark report and feature importances

---

## Local Setup & Installation

### Prerequisites
- Python 3.10+
- Node.js 18+

### 1. Backend Setup
```bash
cd backend
python -m venv venv
# Windows:
venv\Scripts\activate
# macOS/Linux:
source venv/bin/activate

pip install -r requirements.txt
python -m spacy download en_core_web_sm
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

### 2. Frontend Setup
```bash
cd frontend
npm install
npm run dev
```

### 3. Running Tests
```bash
# Backend ML pipeline tests
cd backend
pytest tests/test_ml_pipeline.py -v

# Full backend suite (with requirements.txt installed)
pytest -v

# Frontend unit tests
cd frontend
npm test
```

---

## Deployment Configuration

- **Frontend:** Deployed on Vercel ([ai-carrer-inteligence.vercel.app](https://ai-carrer-inteligence.vercel.app/)) with API proxy configuration in `frontend/vercel.json` and `frontend/.env.production`.
- **Backend:** Deployed on Render via `render.yaml` (`uvicorn main:app --host 0.0.0.0 --port ${PORT:-10000}`, health check `/health`).
- **Database:** MongoDB Atlas via Motor with automatic zero-downtime fallback to local JSON storage (`ResilientDatabase`) when offline.
- **CI/CD:** GitHub Actions workflows in `.github/workflows/ci-cd.yml` and `.github/workflows/backend-ci.yml`.
