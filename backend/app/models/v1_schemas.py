from typing import List, Optional, Dict, Any, Literal
from pydantic import BaseModel, Field


class CandidateProfileUpdate(BaseModel):
    name: Optional[str] = None
    location: Optional[str] = None
    phone: Optional[str] = None
    linkedin_url: Optional[str] = None
    github_url: Optional[str] = None
    portfolio_url: Optional[str] = None
    experience_years: Optional[float] = Field(default=None, ge=0.0, le=70.0)
    skills: Optional[List[str]] = None
    certifications: Optional[List[str]] = None
    recommended_role: Optional[str] = None
    target_countries: Optional[List[str]] = None
    employment_types: Optional[List[str]] = None


class ResumeVerifyRequest(BaseModel):
    name: Optional[str] = None
    location: Optional[str] = None
    experience_years: Optional[float] = Field(default=None, ge=0.0, le=70.0)
    skills: Optional[List[str]] = None
    certifications: Optional[List[str]] = None
    recommended_role: Optional[str] = None
    verification_notes: Optional[str] = None


class ConsentRecordRequest(BaseModel):
    consent_type: Literal[
        "terms_of_service",
        "data_processing",
        "model_training_opt_in",
        "auto_apply_authorization",
    ]
    granted: bool
    policy_version: str = Field(default="2027-01-v1", min_length=1, max_length=64)
    scope: Optional[str] = None


class TaskStatusResponse(BaseModel):
    task_id: str
    user_id: str
    task_type: str
    status: Literal["queued", "processing", "completed", "failed"]
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    created_at: str
    updated_at: str
