# Datasets, External APIs & Licensing Documentation

## 1. Bundled Datasets
| Dataset | Location | Rows | Purpose | Provenance / Notes |
| :--- | :--- | :---: | :--- | :--- |
| `ai_job_market.csv` | Repo root & `backend/data/` | 2,000 | TF-IDF job market retrieval, role discovery, and group-split ranking benchmark | Static job market dataset bundled in repository; used as archive fallback when live APIs are offline. |
| `salary_data.csv` | `backend/data/salary_data.csv` | 19 | Baseline `CareerPredictor` salary & level estimation | Small synthetic reference table (`experience_years`, `skills_count`, `projects_count` → `salary_lpa`); outputs are explicitly labeled as estimates. |

## 2. Live External Job Market APIs
| Provider | Endpoint | Auth Required | Attribution & Usage Notes |
| :--- | :--- | :---: | :--- |
| **Remotive Public API** | `https://remotive.com/api/remote-jobs` | None | Public remote jobs JSON feed; attributed as `"Remotive Public API"` with direct `original_url` links and 10-minute caching. |
| **Arbeitnow Public API** | `https://www.arbeitnow.com/api/job-board-api` | None | Public job board JSON feed; attributed as `"Arbeitnow Public API"` with direct `original_url` links. |
| **Adzuna API (Optional)** | `https://api.adzuna.com/v1/api/jobs/{country}/search/1` | `ADZUNA_APP_ID` + `ADZUNA_APP_KEY` | Optional regional integration (supports India `in` and US `us`) activated only when environment credentials are configured. |

## 3. Data Governance & Privacy
- Uploaded candidate resumes are **never** automatically added to public model training datasets.
- Consented relevance feedback is stored separately in `db.feedback` (`consent_for_eval` flag) with no protected demographic attributes.
