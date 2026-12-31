# Model Card: CareerLens Hybrid Ranking & Intelligence Pipeline

## Model Details
- **Model Name**: `CareerLens-Hybrid-GB-V1`
- **Model Version**: `hybrid-gb-v1.0`
- **Artifact**: `backend/ml/artifacts/hybrid_ranker_v1.pkl`
- **Training Script**: `backend/ml/train_ranking_pipeline.py`
- **Architecture**: Gradient Boosted Decision Trees (`GradientBoostingClassifier`, `n_estimators=120`, `max_depth=4`, `learning_rate=0.08`) over 6 structured candidate-job alignment features (`required_skill_coverage`, `preferred_tool_coverage`, `tfidf_cosine_similarity`, `experience_fit_ratio`, `title_token_overlap`, `skill_count_ratio`), paired with deterministic 8-dimension scoring (`JobMatchingEngine`) and TF-IDF job market retrieval (`JobMarketRAGEngine`).

## Intended Use & Scope
- **Primary Use**: Decision support for ranking candidate resumes against structured job openings and recommending target career roles.
- **Out-of-Scope**: Automated hiring/rejection without human recruiter review. Protected attributes (name, gender, age, location demographics) are excluded from ranking features.

## Dataset & Split Methodology
- **Job Corpus**: `ai_job_market.csv` (2,000 structured job postings).
- **Splitting**: Group-aware `GroupShuffleSplit` (`test_size=0.2`, `random_state=42`) grouped by `job_id` to prevent job-posting leakage between train (`2,560` pairs) and held-out test (`640` pairs) splits.

## Experimental Benchmark Results (Held-Out Group Split)

| Model | NDCG@5 | Recall@5 | MRR |
| :--- | :---: | :---: | :---: |
| Keyword Overlap Baseline | `0.9570` | `0.8965` | `1.0000` |
| TF-IDF Cosine Baseline | `0.9187` | `0.8744` | `0.9938` |
| Logistic Regression (Structured) | `0.9897` | `0.9103` | `1.0000` |
| **CareerLens-Hybrid-GB-V1** | `0.9434` | `0.9134` | `1.0000` |

- **Classification Diagnostics (`CareerLens-Hybrid-GB-V1`)**: Precision `0.9853`, Recall `0.9829`, F1 `0.9841`, ROC-AUC `0.9991`, Accuracy `0.9797`.
- **Inference Latency**: Measured per-sample latency recorded in `backend/data/ml_evaluation_report.json` (`latency_ms.p50`, `latency_ms.p95`).

## Limitations & Ethical Considerations
1. **Weak-Supervision Labels**: Because private human hiring outcome logs are not bundled in the repository, the benchmark derives relevance grades from structured skill/experience overlap on `ai_job_market.csv`. Because the rubric is linear, linear Logistic Regression achieves higher `NDCG@5` (`0.9897`) than Gradient Boosting (`0.9434`) on this benchmark.
2. **Feedback Loop**: Production relevance feedback can be collected with explicit user consent via `POST /api/feedback` (`consent_for_eval=true`) before retraining.
3. **Human-in-the-Loop**: AI scores and rankings are advisory only; recruiters remain responsible for all hiring decisions.
