import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core.security import get_current_user, require_recruiter
from app.database.connection import db
from app.domains.ml.validation_pipeline import (
    evaluate_outcome_dataset,
    evaluate_ranking_dataset,
)

router = APIRouter(prefix="/api/v1/models", tags=["v1-models"])


class ModelEvaluateRequest(BaseModel):
    model_version: str = Field(..., min_length=1, max_length=64)
    task_type: Literal["ranking", "outcome_prediction"]
    dataset_provenance: str = Field(..., min_length=1, max_length=256)
    label_definition: Optional[str] = None
    records: Optional[List[Dict[str, Any]]] = None
    promote_if_eligible: bool = False


@router.get("")
async def list_registered_models_v1(current_user: Dict[str, Any] = Depends(get_current_user)):
    items = await db.model_registry.find({}, sort=[("created_at", -1)], limit=50)
    for item in items:
        item.pop("_id", None)
    return {"models": items}


@router.post("/evaluate")
async def evaluate_and_register_model_v1(
    body: ModelEvaluateRequest,
    current_user: Dict[str, Any] = Depends(require_recruiter),
):
    records = body.records
    if records is None:
        # Collect only explicitly consented feedback/outcome events
        fb = await db.feedback.find({"consent_for_eval": True}, limit=500)
        fe = await db.feedback_events.find({"consent_for_eval": True}, limit=500)
        records = fb + fe

    if body.task_type == "ranking":
        report = evaluate_ranking_dataset(
            records=records,
            dataset_provenance=body.dataset_provenance,
            label_definition=body.label_definition or "relevant_binary_or_graded_rating",
        )
    else:
        report = evaluate_outcome_dataset(
            records=records,
            dataset_provenance=body.dataset_provenance,
            label_definition=body.label_definition or "interview_invitation_within_30_days",
        )

    now = datetime.now(timezone.utc).isoformat()
    eligible = bool(report.get("eligible_for_production", False))
    promoted = bool(body.promote_if_eligible and eligible)

    if promoted:
        existing_active = await db.model_registry.find({"task_type": body.task_type, "status": "active"})
        for m in existing_active:
            await db.model_registry.update_one(
                {"model_id": m.get("model_id")},
                {"$set": {"status": "superseded", "updated_at": now}},
            )

    model_doc = {
        "model_id": f"mdl_{uuid.uuid4().hex[:14]}",
        "model_version": body.model_version,
        "task_type": body.task_type,
        "status": "active" if promoted else ("candidate" if eligible else "not_eligible"),
        "eligible_for_production": eligible,
        "dataset_provenance": report.get("dataset_provenance"),
        "label_definition": report.get("label_definition"),
        "sample_counts": report.get("sample_counts"),
        "metrics": report.get("metrics"),
        "limitations": report.get("limitations", []),
        "evaluated_by": str(current_user.get("sub")),
        "created_at": now,
        "updated_at": now,
    }
    await db.model_registry.insert_one(dict(model_doc))
    model_doc.pop("_id", None)
    return model_doc


@router.post("/{model_version}/rollback")
async def rollback_model_version_v1(
    model_version: str,
    current_user: Dict[str, Any] = Depends(require_recruiter),
):
    target = await db.model_registry.find_one({"model_version": model_version})
    if not target:
        raise HTTPException(status_code=404, detail="Model version not found in registry.")
    if not target.get("eligible_for_production"):
        raise HTTPException(
            status_code=400,
            detail="Cannot roll back to a model version that failed production eligibility.",
        )

    now = datetime.now(timezone.utc).isoformat()
    task_type = target.get("task_type")
    currently_active = await db.model_registry.find({"task_type": task_type, "status": "active"})
    for m in currently_active:
        if m.get("model_version") != model_version:
            await db.model_registry.update_one(
                {"model_id": m.get("model_id")},
                {"$set": {"status": "rolled_back", "rolled_back_at": now, "updated_at": now}},
            )

    await db.model_registry.update_one(
        {"model_version": model_version},
        {"$set": {"status": "active", "restored_at": now, "updated_at": now}},
    )
    updated = await db.model_registry.find_one({"model_version": model_version})
    if updated:
        updated.pop("_id", None)
    return {"message": f"Rolled back active {task_type} model to {model_version}.", "model": updated}
