import re
from typing import Any, Dict, List
from app.services.skill_inference import skill_engine


def _extract_achievement_bullets(raw_text: str, max_bullets: int = 6) -> List[str]:
    if not raw_text:
        return []
    bullets: List[str] = []
    for line in raw_text.splitlines():
        stripped = line.strip()
        if re.match(r"^[-•*]\s+", stripped):
            clean = re.sub(r"^[-•*]\s+", "", stripped).strip()
            if len(clean) >= 12:
                bullets.append(clean)
    # Prioritize bullets that contain numbers/metrics while preserving exact text
    bullets.sort(key=lambda b: (1 if re.search(r"\d+%|\d+x|\$\d+|\d+\+", b) else 0), reverse=True)
    return bullets[:max_bullets]


def generate_tailored_documents(
    profile: Dict[str, Any],
    raw_text: str,
    job_title: str,
    company: str,
    job_description: str,
    required_skills: List[str],
    preferred_skills: List[str],
) -> Dict[str, Any]:
    """
    Generates a tailored resume and cover letter strictly grounded in the
    candidate's verified/extracted profile facts. Never invents skills,
    employers, degrees, or metrics.
    """
    name = profile.get("name") or "Candidate"
    email = profile.get("email") or "Not provided"
    phone = profile.get("phone") or "Not provided"
    location = profile.get("location") or "Not provided"
    exp_years = profile.get("experience_years")
    cand_skills: List[str] = list(dict.fromkeys(profile.get("skills") or []))
    cand_lower = {s.lower() for s in cand_skills}
    education = profile.get("education") or []

    target_keywords = list(
        dict.fromkeys(
            skill_engine.normalize_skill(s)
            for s in (required_skills + preferred_skills)
            if s and s.strip()
        )
    )
    if not target_keywords and job_description:
        target_keywords = skill_engine.extract_explicit_skills(job_description)[:8]

    grounded_keywords: List[str] = []
    missing_keywords: List[str] = []
    raw_lower = (raw_text or "").lower()
    for kw in target_keywords:
        if kw.lower() in cand_lower or kw.lower() in raw_lower:
            grounded_keywords.append(kw)
        else:
            missing_keywords.append(kw)

    bullets = _extract_achievement_bullets(raw_text)
    if not bullets:
        bullets = [
            f"Applied {', '.join(cand_skills[:4])} in production/project work."
            if cand_skills
            else "Experience details pending candidate verification."
        ]

    exp_str = f"{exp_years} years of experience" if isinstance(exp_years, (int, float)) and exp_years > 0 else "relevant experience"

    # Grounded Resume Markdown
    edu_lines = []
    for edu in education[:3]:
        deg = edu.get("degree") or ""
        field = edu.get("field_of_study") or ""
        inst = edu.get("institution") or ""
        line = " ".join(p for p in [deg, field, inst] if p).strip()
        if line:
            edu_lines.append(f"- {line}")
    if not edu_lines:
        edu_lines.append("- Education details not provided in verified profile")

    highlighted_skills = list(dict.fromkeys(grounded_keywords + cand_skills))[:15]
    skills_line = ", ".join(highlighted_skills) if highlighted_skills else "No verified skills recorded"

    bullets_md = "\n".join(f"- {b}" for b in bullets)
    edu_md = "\n".join(edu_lines)

    resume_markdown = f"""# {name}
{email} | {phone} | {location}

## Target Role
{job_title}

## Professional Summary
Candidate with {exp_str} and verified proficiency in {skills_line}.

## Verified Technical Skills
- {skills_line}

## Experience & Preserved Achievements
{bullets_md}

## Education
{edu_md}
"""

    # Grounded Cover Letter Markdown
    company_label = company or "your organization"
    matched_phrase = (
        f"my hands-on experience with {', '.join(grounded_keywords[:5])}"
        if grounded_keywords
        else f"my background in {', '.join(cand_skills[:4])}" if cand_skills else "my background"
    )
    cover_letter_markdown = f"""Dear Hiring Team at {company_label},

I am writing to express my interest in the **{job_title}** position at {company_label}. With {exp_str} and {matched_phrase}, I am excited about the opportunity to contribute to your engineering team.

In my previous work, I have demonstrated:
{bullets_md}

I welcome the opportunity to discuss how my verified skills and experience align with the requirements for the {job_title} role.

Sincerely,
{name}
{email}
"""

    return {
        "resume_markdown": resume_markdown.strip(),
        "cover_letter_markdown": cover_letter_markdown.strip(),
        "ats_keyword_suggestions": {
            "grounded_in_experience": grounded_keywords,
            "missing_from_profile_do_not_fabricate": missing_keywords,
        },
        "preserved_bullets": bullets,
        "source_facts_only": True,
        "fabrication_guard": "Only verified/extracted candidate skills, bullets, and education were included.",
    }


def compare_document_versions(doc_a: Dict[str, Any], doc_b: Dict[str, Any]) -> Dict[str, Any]:
    lines_a = set((doc_a.get("resume_markdown") or "").splitlines())
    lines_b = set((doc_b.get("resume_markdown") or "").splitlines())
    return {
        "base_version": doc_a.get("version"),
        "target_version": doc_b.get("version"),
        "added_lines": sorted(line for line in (lines_b - lines_a) if line.strip()),
        "removed_lines": sorted(line for line in (lines_a - lines_b) if line.strip()),
        "unchanged_count": len(lines_a & lines_b),
    }
