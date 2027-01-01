import hashlib
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
from sklearn.metrics import brier_score_loss, roc_auc_score


MIN_OUTCOME_SAMPLES = 200


def compute_ndcg_at_k(y_true: List[float], y_score: List[float], k: int = 5) -> float:
    if not y_true:
        return 0.0
    yt = np.asarray(y_true, dtype=float)
    ys = np.asarray(y_score, dtype=float)
    order = np.argsort(ys)[::-1][:k]
    gains = (2.0 ** yt[order]) - 1.0
    discounts = np.log2(np.arange(len(order)) + 2.0)
    dcg = float(np.sum(gains / discounts))

    ideal_order = np.argsort(yt)[::-1][:k]
    ideal_gains = (2.0 ** yt[ideal_order]) - 1.0
    idcg = float(np.sum(ideal_gains / discounts[: len(ideal_order)]))
    return round(dcg / idcg, 4) if idcg > 0 else 0.0


def compute_recall_at_k(y_true: List[int], y_score: List[float], k: int = 5) -> float:
    positives = sum(1 for y in y_true if y > 0)
    if positives == 0:
        return 0.0
    order = np.argsort(np.asarray(y_score, dtype=float))[::-1][:k]
    hits = sum(1 for idx in order if y_true[int(idx)] > 0)
    return round(hits / positives, 4)


def compute_mrr(y_true: List[int], y_score: List[float]) -> float:
    order = np.argsort(np.asarray(y_score, dtype=float))[::-1]
    for rank, idx in enumerate(order, start=1):
        if y_true[int(idx)] > 0:
            return round(1.0 / rank, 4)
    return 0.0


def compute_ece(y_true: List[int], y_prob: List[float], n_bins: int = 5) -> float:
    if not y_true:
        return 1.0
    yt = np.asarray(y_true, dtype=float)
    yp = np.clip(np.asarray(y_prob, dtype=float), 0.0, 1.0)
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    n = len(yt)
    for i in range(n_bins):
        low, high = bins[i], bins[i + 1]
        if i == n_bins - 1:
            mask = (yp >= low) & (yp <= high)
        else:
            mask = (yp >= low) & (yp < high)
        if np.any(mask):
            acc = float(np.mean(yt[mask]))
            conf = float(np.mean(yp[mask]))
            ece += (float(np.sum(mask)) / n) * abs(acc - conf)
    return round(ece, 4)


def group_split_records(
    records: List[Dict[str, Any]],
    group_key: str = "candidate_id",
    test_ratio: float = 0.25,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Deterministic group-aware split preventing candidate/job leakage across train and test.
    """
    train: List[Dict[str, Any]] = []
    test: List[Dict[str, Any]] = []
    for rec in records:
        gid = str(rec.get(group_key) or rec.get("user_id") or "")
        digest = hashlib.sha256(gid.encode("utf-8")).hexdigest()
        bucket = int(digest[:8], 16) / 0xFFFFFFFF
        if bucket < test_ratio:
            test.append(rec)
        else:
            train.append(rec)
    return train, test


def evaluate_ranking_dataset(
    records: List[Dict[str, Any]],
    dataset_provenance: str,
    label_definition: str = "relevant_binary_or_graded_rating",
) -> Dict[str, Any]:
    """
    Evaluates consented ranking records grouped by candidate_id on held-out split,
    comparing candidate model_score against deterministic baseline_score.
    """
    consented = [r for r in records if r.get("consent_for_eval") is True]
    if not consented:
        return {
            "status": "insufficient_consented_data",
            "eligible_for_production": False,
            "sample_counts": {"total": len(records), "consented": 0, "train": 0, "test": 0},
            "dataset_provenance": dataset_provenance,
            "label_definition": label_definition,
            "limitations": ["No consented evaluation records available."],
        }

    train, test = group_split_records(consented, group_key="candidate_id", test_ratio=0.25)
    eval_split = test if test else consented

    groups: Dict[str, List[Dict[str, Any]]] = {}
    for rec in eval_split:
        gid = str(rec.get("candidate_id") or rec.get("user_id") or "default")
        groups.setdefault(gid, []).append(rec)

    ndcg5_m, ndcg10_m, rec5_m, mrr_m = [], [], [], []
    ndcg5_b, rec5_b, mrr_b = [], [], []

    for items in groups.values():
        y_rel = [int(i.get("relevance", 1 if i.get("relevant") else 0)) for i in items]
        y_bin = [1 if r > 0 else 0 for r in y_rel]
        m_scores = [float(i.get("model_score", 0.0)) for i in items]
        b_scores = [float(i.get("baseline_score", 0.0)) for i in items]

        ndcg5_m.append(compute_ndcg_at_k(y_rel, m_scores, k=5))
        ndcg10_m.append(compute_ndcg_at_k(y_rel, m_scores, k=10))
        rec5_m.append(compute_recall_at_k(y_bin, m_scores, k=5))
        mrr_m.append(compute_mrr(y_bin, m_scores))

        ndcg5_b.append(compute_ndcg_at_k(y_rel, b_scores, k=5))
        rec5_b.append(compute_recall_at_k(y_bin, b_scores, k=5))
        mrr_b.append(compute_mrr(y_bin, b_scores))

    metrics = {
        "model": {
            "ndcg_at_5": round(float(np.mean(ndcg5_m)), 4),
            "ndcg_at_10": round(float(np.mean(ndcg10_m)), 4),
            "recall_at_5": round(float(np.mean(rec5_m)), 4),
            "mrr": round(float(np.mean(mrr_m)), 4),
        },
        "baseline": {
            "ndcg_at_5": round(float(np.mean(ndcg5_b)), 4),
            "recall_at_5": round(float(np.mean(rec5_b)), 4),
            "mrr": round(float(np.mean(mrr_b)), 4),
        },
    }

    return {
        "status": "evaluated",
        "eligible_for_production": len(eval_split) >= 20 and metrics["model"]["ndcg_at_5"] >= metrics["baseline"]["ndcg_at_5"],
        "sample_counts": {
            "total": len(records),
            "consented": len(consented),
            "train": len(train),
            "test": len(test),
            "evaluated_groups": len(groups),
        },
        "dataset_provenance": dataset_provenance,
        "label_definition": label_definition,
        "metrics": metrics,
        "limitations": (
            ["Test split empty; evaluated on consented pool."] if not test else []
        ),
    }


def evaluate_outcome_dataset(
    records: List[Dict[str, Any]],
    dataset_provenance: str,
    label_definition: str = "interview_invitation_within_30_days",
    min_samples: int = MIN_OUTCOME_SAMPLES,
) -> Dict[str, Any]:
    """
    Evaluates calibrated interview-outcome predictions on consented, verified outcomes.
    Refuses promotion if sample size, discrimination (ROC-AUC), or calibration (ECE)
    fails production thresholds.
    """
    consented = [r for r in records if r.get("consent_for_eval") is True]
    limitations: List[str] = []

    if len(consented) < min_samples:
        limitations.append(
            f"Insufficient consented outcome samples ({len(consented)} < {min_samples} required)."
        )
        return {
            "status": "insufficient_validated_outcome_data",
            "eligible_for_production": False,
            "sample_counts": {"total": len(records), "consented": len(consented), "train": 0, "test": 0},
            "dataset_provenance": dataset_provenance,
            "label_definition": label_definition,
            "metrics": None,
            "limitations": limitations,
        }

    train, test = group_split_records(consented, group_key="candidate_id", test_ratio=0.25)
    eval_split = test if len(test) >= 20 else consented

    y_true = [1 if r.get("interview_invitation_within_30_days") else 0 for r in eval_split]
    y_prob = [float(r.get("predicted_probability", 0.0)) for r in eval_split]

    if len(set(y_true)) < 2:
        limitations.append("Evaluation split contains only one outcome class; ROC-AUC undefined.")
        return {
            "status": "insufficient_class_diversity",
            "eligible_for_production": False,
            "sample_counts": {"total": len(records), "consented": len(consented), "train": len(train), "test": len(test)},
            "dataset_provenance": dataset_provenance,
            "label_definition": label_definition,
            "metrics": None,
            "limitations": limitations,
        }

    roc_auc = round(float(roc_auc_score(y_true, y_prob)), 4)
    brier = round(float(brier_score_loss(y_true, y_prob)), 4)
    ece = compute_ece(y_true, y_prob, n_bins=5)

    # Subgroup performance (e.g., by country/region)
    subgroups: Dict[str, Dict[str, Any]] = {}
    by_region: Dict[str, List[Tuple[int, float]]] = {}
    for rec, yt, yp in zip(eval_split, y_true, y_prob):
        reg = str(rec.get("country_code") or rec.get("region") or "unspecified")
        by_region.setdefault(reg, []).append((yt, yp))
    for reg, pairs in by_region.items():
        if len(pairs) >= 10 and len({p[0] for p in pairs}) == 2:
            subgroups[reg] = {
                "count": len(pairs),
                "roc_auc": round(float(roc_auc_score([p[0] for p in pairs], [p[1] for p in pairs])), 4),
                "brier_score": round(float(brier_score_loss([p[0] for p in pairs], [p[1] for p in pairs])), 4),
            }

    eligible = roc_auc >= 0.65 and ece <= 0.10
    if roc_auc < 0.65:
        limitations.append(f"Discrimination below threshold (ROC-AUC {roc_auc} < 0.65).")
    if ece > 0.10:
        limitations.append(f"Calibration error above threshold (ECE {ece} > 0.10).")

    return {
        "status": "evaluated",
        "eligible_for_production": eligible,
        "sample_counts": {
            "total": len(records),
            "consented": len(consented),
            "train": len(train),
            "test": len(test),
        },
        "dataset_provenance": dataset_provenance,
        "label_definition": label_definition,
        "metrics": {
            "roc_auc": roc_auc,
            "brier_score": brier,
            "ece": ece,
            "subgroups": subgroups,
        },
        "limitations": limitations,
    }
