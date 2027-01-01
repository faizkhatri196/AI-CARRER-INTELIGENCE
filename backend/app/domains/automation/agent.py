from typing import Any, Dict, List, Optional, Tuple
from app.domains.jobs.providers import normalize_country_code

DEFAULT_SENSITIVE_FIELDS = [
    "legal_declarations",
    "electronic_signatures",
    "work_authorisation",
    "sponsorship_questions",
    "salary_commitments",
]


def detect_sensitive_fields(
    questions: List[Dict[str, Any]],
    require_approval_for: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    """
    Identifies sensitive application questions or attestations that must pause
    for personal candidate approval and completion.
    """
    guarded = set(require_approval_for or DEFAULT_SENSITIVE_FIELDS)
    flagged: List[Dict[str, Any]] = []
    for q in questions or []:
        q_type = (q.get("type") or q.get("category") or "").strip().lower()
        q_text = (q.get("label") or q.get("question") or "").lower()
        is_sensitive = q_type in guarded or any(
            kw in q_text
            for kw in (
                "signature",
                "sign here",
                "attest",
                "legal",
                "authorized to work",
                "work authorisation",
                "work authorization",
                "visa",
                "sponsorship",
                "salary expectation",
                "expected salary",
            )
        )
        if is_sensitive and not q.get("candidate_approved"):
            flagged.append({
                "field_id": q.get("field_id") or q.get("id") or q_type or "sensitive_field",
                "type": q_type or "sensitive_declaration",
                "label": q.get("label") or q.get("question") or "Sensitive declaration",
                "reason": "Requires personal candidate review and explicit approval.",
            })
    return flagged


def check_policy_eligibility(
    policy: Optional[Dict[str, Any]],
    job: Dict[str, Any],
    match_score: Optional[int],
    applications_today_count: int,
) -> Tuple[bool, List[str]]:
    """
    Checks whether an application qualifies for rules-based automatic submission
    under the candidate's active automation policy.
    """
    if not policy or not policy.get("enabled"):
        return False, ["Automation policy is disabled or revoked."]

    if policy.get("mode") != "rules_based":
        return False, ["Policy mode is 'review'; explicit candidate approval required for every application."]

    reasons: List[str] = []

    max_per_day = int(policy.get("max_applications_per_day") or 0)
    if max_per_day <= 0 or applications_today_count >= max_per_day:
        reasons.append(f"Daily application limit reached ({applications_today_count}/{max_per_day}).")

    min_score = int(policy.get("minimum_match_score") or 0)
    if match_score is None or match_score < min_score:
        reasons.append(f"Match score ({match_score}) is below policy minimum ({min_score}).")

    target_roles = [r.strip().lower() for r in (policy.get("target_roles") or []) if r.strip()]
    job_title = (job.get("title") or "").strip().lower()
    if target_roles and not any(tr in job_title for tr in target_roles):
        reasons.append(f"Job title '{job.get('title')}' does not match authorized target_roles.")

    allowed_countries = [normalize_country_code(c) for c in (policy.get("countries") or []) if c.strip()]
    job_cc = job.get("country_code") or normalize_country_code(job.get("location"))
    if allowed_countries and job_cc and job_cc != "GLOBAL" and job_cc not in allowed_countries:
        reasons.append(f"Job country '{job_cc}' is outside authorized countries {allowed_countries}.")

    allowed_types = [t.strip().lower() for t in (policy.get("employment_types") or []) if t.strip()]
    job_type = (job.get("employment_type") or "").strip().lower()
    if allowed_types and job_type and not any(at in job_type for at in allowed_types):
        reasons.append(f"Employment type '{job.get('employment_type')}' is outside authorized types.")

    return len(reasons) == 0, reasons
