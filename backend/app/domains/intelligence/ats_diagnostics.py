import re
from typing import Any, Dict, List


def run_ats_diagnostics(
    raw_text: str,
    candidate_skills: List[str],
    required_skills: List[str],
    preferred_skills: List[str],
    contact: Dict[str, Any],
    action_verb_count: int = 0,
    metric_count: int = 0,
) -> Dict[str, Any]:
    """
    Job-specific ATS readiness diagnostics covering keyword coverage,
    document structure, parsing compatibility, and formatting checks.
    """
    text = (raw_text or "").strip()
    text_lower = text.lower()
    words = text.split()
    limitations: List[str] = []

    if not text:
        return {
            "score": 0,
            "keyword_coverage_pct": 0.0,
            "matched_keywords": [],
            "missing_keywords": list(required_skills),
            "structure_checks": {
                "has_experience_section": False,
                "has_skills_section": False,
                "has_education_section": False,
                "has_projects_section": False,
            },
            "parsing_compatibility": {
                "text_extractable": False,
                "has_contact_info": False,
                "word_count": 0,
            },
            "formatting_checks": {
                "bullet_count": 0,
                "action_verb_count": 0,
                "metric_count": 0,
            },
            "limitations": ["Resume text is empty or unreadable; ATS diagnostics cannot be computed."],
        }

    # 1. Job-specific keyword coverage
    target_keywords = list(dict.fromkeys(required_skills + preferred_skills))
    cand_lower = {s.lower() for s in candidate_skills}
    matched_kw: List[str] = []
    missing_kw: List[str] = []
    for kw in target_keywords:
        kw_l = kw.lower()
        if kw_l in cand_lower or kw_l in text_lower:
            matched_kw.append(kw)
        else:
            missing_kw.append(kw)

    keyword_coverage_pct = (
        round((len(matched_kw) / len(target_keywords)) * 100.0, 1)
        if target_keywords
        else 100.0
    )
    if not target_keywords:
        limitations.append("No target job keywords provided; keyword coverage reflects baseline readiness only.")

    # 2. Document structure checks
    has_exp = bool(re.search(r"\b(experience|employment|work history)\b", text_lower))
    has_skills = bool(re.search(r"\b(skills|technologies|technical stack)\b", text_lower))
    has_edu = bool(re.search(r"\b(education|university|bachelor|master|b\.tech|degree)\b", text_lower))
    has_proj = bool(re.search(r"\b(projects|portfolio|publications)\b", text_lower))
    structure_score = sum([has_exp, has_skills, has_edu, has_proj]) * 6.25  # up to 25

    # 3. Parsing compatibility
    has_contact = bool(contact.get("email") or contact.get("phone"))
    word_count = len(words)
    reasonable_length = 80 <= word_count <= 2000
    parsing_score = (10 if len(text) >= 100 else 3) + (8 if has_contact else 0) + (7 if reasonable_length else 3)
    if not has_contact:
        limitations.append("No email or phone detected in resume header.")
    if word_count < 80:
        limitations.append("Resume text is very short (< 80 words); may lack sufficient detail for ATS.")

    # 4. Formatting checks
    bullet_count = len(re.findall(r"(?m)^\s*[-•*]\s+", text))
    formatting_score = (
        min(bullet_count * 2, 10)
        + min(action_verb_count * 1.5, 8)
        + min(metric_count * 2.5, 7)
    )

    keyword_score = (keyword_coverage_pct / 100.0) * 25.0
    total_score = int(round(min(max(keyword_score + structure_score + parsing_score + formatting_score, 0.0), 100.0)))

    return {
        "score": total_score,
        "keyword_coverage_pct": keyword_coverage_pct,
        "matched_keywords": matched_kw,
        "missing_keywords": missing_kw,
        "structure_checks": {
            "has_experience_section": has_exp,
            "has_skills_section": has_skills,
            "has_education_section": has_edu,
            "has_projects_section": has_proj,
        },
        "parsing_compatibility": {
            "text_extractable": True,
            "has_contact_info": has_contact,
            "word_count": word_count,
            "reasonable_length": reasonable_length,
        },
        "formatting_checks": {
            "bullet_count": bullet_count,
            "action_verb_count": action_verb_count,
            "metric_count": metric_count,
        },
        "limitations": limitations,
    }
