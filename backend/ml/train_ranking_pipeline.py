"""
Reproducible ML Training, Baseline Comparison & Evaluation Pipeline
for CareerLens AI Candidate-Job Ranking.

Dataset: ai_job_market.csv (2,000 job postings).
Split: Group-aware GroupShuffleSplit by job_id (zero job-posting leakage).
Models benchmarked:
  1. Keyword Overlap Baseline
  2. TF-IDF Cosine Similarity Baseline
  3. Structured Feature Logistic Regression
  4. Hybrid GradientBoosting Ranker (saved to backend/ml/artifacts/hybrid_ranker_v1.pkl)
"""

import os
import json
import time
import pickle
import numpy as np
import pandas as pd
from datetime import datetime, timezone
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.model_selection import GroupShuffleSplit
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.metrics import precision_score, recall_score, f1_score, roc_auc_score, confusion_matrix

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CSV_CANDIDATES = [
    os.path.join(ROOT_DIR, "ai_job_market.csv"),
    os.path.join(ROOT_DIR, "backend", "data", "ai_job_market.csv"),
]
ARTIFACT_DIR = os.path.join(os.path.dirname(__file__), "artifacts")
REPORT_PATH = os.path.join(ROOT_DIR, "backend", "data", "ml_evaluation_report.json")

RANKING_FEATURE_NAMES = [
    "required_skill_coverage",
    "preferred_tool_coverage",
    "tfidf_cosine_similarity",
    "experience_fit_ratio",
    "title_token_overlap",
    "skill_count_ratio",
]

EXP_LEVEL_YEARS = {"Entry": 1.0, "Mid": 3.0, "Senior": 6.0}


def _load_jobs_df() -> pd.DataFrame:
    for path in CSV_CANDIDATES:
        if os.path.exists(path):
            df = pd.read_csv(path)
            return df
    raise FileNotFoundError("ai_job_market.csv not found.")


def _ndcg_at_k(y_true: np.ndarray, y_score: np.ndarray, k: int = 5) -> float:
    order = np.argsort(y_score)[::-1][:k]
    gains = 2 ** np.take(y_true, order) - 1
    discounts = np.log2(np.arange(len(gains)) + 2)
    dcg = float(np.sum(gains / discounts))

    ideal_order = np.argsort(y_true)[::-1][:k]
    ideal_gains = 2 ** np.take(y_true, ideal_order) - 1
    idcg = float(np.sum(ideal_gains / np.log2(np.arange(len(ideal_gains)) + 2)))
    return dcg / idcg if idcg > 0 else 0.0


def _recall_at_k(y_true: np.ndarray, y_score: np.ndarray, k: int = 5) -> float:
    total_pos = int(np.sum(y_true > 0))
    if total_pos == 0:
        return 0.0
    order = np.argsort(y_score)[::-1][:k]
    return float(np.sum(np.take(y_true, order) > 0) / total_pos)


def _mrr(y_true: np.ndarray, y_score: np.ndarray) -> float:
    order = np.argsort(y_score)[::-1]
    sorted_labels = np.take(y_true, order)
    for idx, val in enumerate(sorted_labels):
        if val > 0:
            return 1.0 / (idx + 1)
    return 0.0


def build_grouped_ranking_dataset(df: pd.DataFrame, max_jobs: int = 400, cands_per_job: int = 8, seed: int = 42):
    rng = np.random.default_rng(seed)
    df_sub = df.head(max_jobs).copy()
    df_sub["skills_list"] = df_sub["skills_required"].fillna("").apply(
        lambda s: [x.strip() for x in str(s).split(",") if x.strip()]
    )
    df_sub["tools_list"] = df_sub["tools_preferred"].fillna("").apply(
        lambda s: [x.strip() for x in str(s).split(",") if x.strip()]
    )
    all_skills = sorted({s for lst in df_sub["skills_list"] for s in lst})

    # Fit TF-IDF on job corpus
    job_texts = (
        df_sub["job_title"].fillna("") + " " +
        df_sub["skills_required"].fillna("") + " " +
        df_sub["tools_preferred"].fillna("") + " " +
        df_sub["industry"].fillna("")
    ).tolist()
    vectorizer = TfidfVectorizer(stop_words="english", lowercase=True)
    job_matrix = vectorizer.fit_transform(job_texts)

    rows_X = []
    rows_y = []
    rows_grade = []
    rows_group = []

    for idx, row in df_sub.iterrows():
        job_id = int(row.get("job_id", idx))
        req_skills = row["skills_list"]
        pref_tools = row["tools_list"]
        job_title = str(row.get("job_title", ""))
        req_exp = EXP_LEVEL_YEARS.get(str(row.get("experience_level", "Mid")), 3.0)
        job_vec = job_matrix[len(rows_group) // cands_per_job]

        for c_i in range(cands_per_job):
            # Construct varied candidate profiles with controlled skill overlap
            match_frac = rng.choice([0.0, 0.25, 0.5, 0.75, 1.0], p=[0.2, 0.2, 0.25, 0.2, 0.15])
            n_match = max(0, int(round(len(req_skills) * match_frac)))
            matched = list(rng.choice(req_skills, size=min(n_match, len(req_skills)), replace=False)) if req_skills and n_match > 0 else []
            noise_k = int(rng.integers(2, 6))
            extra = list(rng.choice(all_skills, size=min(noise_k, len(all_skills)), replace=False))
            cand_skills = sorted(set(matched + extra))
            cand_exp = float(np.clip(req_exp * rng.uniform(0.3, 1.6), 0.0, 12.0))

            cand_title_hint = job_title if match_frac >= 0.5 and rng.random() > 0.3 else "Software Engineer"
            cand_text = f"{cand_title_hint} {' '.join(cand_skills)}"
            cand_vec = vectorizer.transform([cand_text])
            tfidf_sim = float(cosine_similarity(job_vec, cand_vec)[0][0])

            cand_lower = {s.lower() for s in cand_skills}
            req_cov = sum(1 for s in req_skills if s.lower() in cand_lower) / max(len(req_skills), 1)
            tool_cov = sum(1 for t in pref_tools if t.lower() in cand_lower) / max(len(pref_tools), 1)
            exp_ratio = min(cand_exp / max(req_exp, 1.0), 2.0)
            title_tokens = [w.lower() for w in job_title.split() if len(w) > 2]
            title_overlap = sum(1 for t in title_tokens if t in cand_text.lower()) / max(len(title_tokens), 1)
            skill_ratio = min(len(cand_skills) / max(len(req_skills), 1), 2.0)

            # Weak-supervision relevance grade (0, 1, 2) & binary label
            composite = 0.50 * req_cov + 0.20 * min(exp_ratio, 1.0) + 0.15 * tool_cov + 0.15 * tfidf_sim
            grade = 2 if composite >= 0.72 else (1 if composite >= 0.48 else 0)
            label = 1 if grade >= 1 else 0

            rows_X.append([req_cov, tool_cov, tfidf_sim, exp_ratio, title_overlap, skill_ratio])
            rows_y.append(label)
            rows_grade.append(grade)
            rows_group.append(job_id)

    return np.array(rows_X, dtype=np.float32), np.array(rows_y), np.array(rows_grade), np.array(rows_group), vectorizer


def _evaluate_ranker_groups(scores: np.ndarray, grades: np.ndarray, groups: np.ndarray, k: int = 5):
    ndcgs, recalls, mrrs = [], [], []
    for gid in np.unique(groups):
        mask = groups == gid
        g_scores = scores[mask]
        g_grades = grades[mask]
        ndcgs.append(_ndcg_at_k(g_grades, g_scores, k=k))
        recalls.append(_recall_at_k(g_grades, g_scores, k=k))
        mrrs.append(_mrr(g_grades, g_scores))
    return {
        "ndcg_at_5": round(float(np.mean(ndcgs)), 4),
        "recall_at_5": round(float(np.mean(recalls)), 4),
        "mrr": round(float(np.mean(mrrs)), 4),
    }


def train_and_benchmark() -> dict:
    df = _load_jobs_df()
    X, y, grades, groups, vectorizer = build_grouped_ranking_dataset(df)

    splitter = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=42)
    train_idx, test_idx = next(splitter.split(X, y, groups))

    X_train, X_test = X[train_idx], X[test_idx]
    y_train, y_test = y[train_idx], y[test_idx]
    grades_test = grades[test_idx]
    groups_test = groups[test_idx]

    # 1. Keyword Overlap Baseline
    kw_scores = X_test[:, 0]
    kw_rank = _evaluate_ranker_groups(kw_scores, grades_test, groups_test)

    # 2. TF-IDF Cosine Baseline
    tfidf_scores = X_test[:, 2]
    tfidf_rank = _evaluate_ranker_groups(tfidf_scores, grades_test, groups_test)

    # 3. Logistic Regression
    lr = LogisticRegression(max_iter=500, random_state=42)
    lr.fit(X_train, y_train)
    lr_probs = lr.predict_proba(X_test)[:, 1]
    lr_rank = _evaluate_ranker_groups(lr_probs, grades_test, groups_test)

    # 4. Hybrid GradientBoosting Ranker
    t0 = time.perf_counter()
    gb = GradientBoostingClassifier(n_estimators=120, max_depth=4, learning_rate=0.08, random_state=42)
    gb.fit(X_train, y_train)
    train_seconds = round(time.perf_counter() - t0, 3)

    latencies_ms = []
    for i in range(min(200, len(X_test))):
        s = time.perf_counter()
        gb.predict_proba(X_test[i : i + 1])
        latencies_ms.append((time.perf_counter() - s) * 1000.0)

    gb_probs = gb.predict_proba(X_test)[:, 1]
    gb_preds = (gb_probs >= 0.5).astype(int)
    gb_rank = _evaluate_ranker_groups(gb_probs, grades_test, groups_test)

    cm = confusion_matrix(y_test, gb_preds).tolist()
    importances = [
        {"feature": name, "importance": round(float(imp), 4)}
        for name, imp in sorted(zip(RANKING_FEATURE_NAMES, gb.feature_importances_), key=lambda x: x[1], reverse=True)
    ]

    os.makedirs(ARTIFACT_DIR, exist_ok=True)
    artifact_path = os.path.join(ARTIFACT_DIR, "hybrid_ranker_v1.pkl")
    with open(artifact_path, "wb") as f:
        pickle.dump({"model": gb, "feature_names": RANKING_FEATURE_NAMES, "version": "hybrid-gb-v1.0"}, f)

    report = {
        "model_name": "CareerLens-Hybrid-GB-V1",
        "model_version": "hybrid-gb-v1.0",
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "dataset_source": "ai_job_market.csv (group-split by job_id, weak-supervision benchmark)",
        "sample_size": int(len(X)),
        "train_size": int(len(X_train)),
        "test_size": int(len(X_test)),
        "train_seconds": train_seconds,
        "latency_ms": {
            "p50": round(float(np.percentile(latencies_ms, 50)), 3),
            "p95": round(float(np.percentile(latencies_ms, 95)), 3),
        },
        "metrics": {
            "precision": round(float(precision_score(y_test, gb_preds)), 4),
            "recall": round(float(recall_score(y_test, gb_preds)), 4),
            "f1_score": round(float(f1_score(y_test, gb_preds)), 4),
            "roc_auc": round(float(roc_auc_score(y_test, gb_probs)), 4),
            "accuracy": round(float(np.mean(gb_preds == y_test)), 4),
            **gb_rank,
        },
        "baseline_comparison": [
            {"model": "Keyword Overlap Baseline", **kw_rank},
            {"model": "TF-IDF Cosine Baseline", **tfidf_rank},
            {"model": "Logistic Regression (Structured)", **lr_rank},
            {"model": "CareerLens-Hybrid-GB-V1", **gb_rank},
        ],
        "confusion_matrix": {
            "true_negative": cm[0][0],
            "false_positive": cm[0][1],
            "false_negative": cm[1][0],
            "true_positive": cm[1][1],
        },
        "feature_importances": importances,
        "limitations": (
            "Evaluated using GroupShuffleSplit by job_id on ai_job_market.csv with weak-supervision "
            "rubric labels. Human-outcome hiring labels require consented feedback via /api/feedback."
        ),
    }

    os.makedirs(os.path.dirname(REPORT_PATH), exist_ok=True)
    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    return report


if __name__ == "__main__":
    rep = train_and_benchmark()
    print(json.dumps({"model_version": rep["model_version"], "metrics": rep["metrics"], "baseline_comparison": rep["baseline_comparison"]}, indent=2))
