import re
from typing import Any, Dict, List


SECTION_PATTERNS = [
    ("Experience", re.compile(r"\b(experience|employment|work history)\b", re.IGNORECASE)),
    ("Projects", re.compile(r"\b(projects|key projects)\b", re.IGNORECASE)),
    ("Skills", re.compile(r"\b(skills|technical skills|technologies)\b", re.IGNORECASE)),
    ("Education", re.compile(r"\b(education|academic|degree)\b", re.IGNORECASE)),
]


def _locate_snippet(raw_text: str, term: str) -> Dict[str, Any]:
    if not raw_text or not term:
        return {"section": "unknown", "snippet": None}

    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    current_section = "Header / Summary"
    term_lower = term.lower()

    for line in lines:
        for sec_name, pat in SECTION_PATTERNS:
            if len(line) < 50 and pat.search(line):
                current_section = sec_name
                break
        if term_lower in line.lower():
            return {
                "section": current_section,
                "snippet": line[:180],
            }

    return {"section": "profile_or_inferred", "snippet": None}


def build_field_evidence(
    skills: List[str],
    raw_text: str,
    contact: Dict[str, Any],
    experience_years: float,
    education: List[Dict[str, Any]],
    verified_by_user: bool = False,
) -> Dict[str, Any]:
    """
    Produces deterministic field-level evidence and confidence metadata
    without fabricating unsupported claims.
    """
    skill_evidence: Dict[str, Dict[str, Any]] = {}
    for skill in skills:
        loc = _locate_snippet(raw_text, skill)
        if loc["snippet"]:
            skill_evidence[skill] = {
                "skill": skill,
                "source": "resume_text" if not verified_by_user else "verified_profile",
                "section": loc["section"],
                "snippet": loc["snippet"],
                "confidence": 0.95 if not verified_by_user else 0.99,
            }
        elif verified_by_user:
            skill_evidence[skill] = {
                "skill": skill,
                "source": "candidate_verified",
                "section": "Candidate Verification",
                "snippet": None,
                "confidence": 0.99,
            }
        else:
            skill_evidence[skill] = {
                "skill": skill,
                "source": "taxonomy_match",
                "section": "Unknown",
                "snippet": None,
                "confidence": 0.70,
            }

    missing_fields: List[str] = []
    if not contact.get("email") and not contact.get("phone"):
        missing_fields.append("contact_info")
    if not contact.get("location"):
        missing_fields.append("location")
    if not skills:
        missing_fields.append("skills")
    if not experience_years or experience_years <= 0:
        missing_fields.append("experience_years")
    if not education:
        missing_fields.append("education")

    return {
        "verified_by_user": verified_by_user,
        "skill_evidence": skill_evidence,
        "missing_fields": missing_fields,
        "fields": {
            "contact": {
                "status": "present" if (contact.get("email") or contact.get("phone")) else "unavailable",
                "confidence": 0.95 if (contact.get("email") or contact.get("phone")) else 0.0,
            },
            "location": {
                "status": "present" if contact.get("location") else "unavailable",
                "confidence": 0.90 if contact.get("location") else 0.0,
            },
            "skills": {
                "status": "present" if skills else "unavailable",
                "count": len(skills),
                "confidence": 0.95 if verified_by_user else (0.88 if skills else 0.0),
            },
            "experience_years": {
                "status": "present" if experience_years and experience_years > 0 else "unavailable",
                "value": experience_years if experience_years and experience_years > 0 else None,
                "confidence": 0.98 if verified_by_user else (0.78 if experience_years > 0 else 0.0),
            },
            "education": {
                "status": "present" if education else "unavailable",
                "count": len(education),
                "confidence": 0.85 if education else 0.0,
            },
        },
    }
