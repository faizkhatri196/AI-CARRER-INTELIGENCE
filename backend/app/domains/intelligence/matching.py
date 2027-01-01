from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.domains.intelligence.ats_diagnostics import run_ats_diagnostics
from app.domains.intelligence.resume_intelligence import build_field_evidence
from app.domains.jobs.providers import normalize_country_code
from app.services.skill_inference import skill_engine


def _compute_text_similarity(text_a: str, text_b: str) -> float:
    a = (text_a or "").strip()
    b = (text_b or "").strip()
    if not a or not b:
        return 0.0
    try:
        vec = TfidfVectorizer(stop_words="english", max_features=3000)
        mat = vec.fit_transform([a, b])
        sim = float(cosine_similarity(mat[0:1], mat[1:2])[0][0])
        return max(0.0, min(1.0, sim))
    except Exception:
        return 0.0


def evaluate_candidate_job_match(
    candidate_id: str,
    profile: Dict[str, Any],
    job: Dict[str, Any],
    raw_text: str = "",
    action_verb_count: int = 0,
    metric_count: int = 0,
) -> Dict[str, Any]:
    """
    Deterministic, evidence-backed job compatibility engine (0-100).
    Distinguishes deterministic compatibility, ATS readiness, and statistical
    interview probability (which remains null until validated outcome data exists).
    """
    limitations: List[str] = []
    evidence: List[Dict[str, Any]] = []

    cand_skills_raw: List[str] = profile.get("skills") or []
    cand_skills = list(dict.fromkeys(skill_engine.normalize_skill(s) for s in cand_skills_raw if s))
    cand_skills_lower = {s.lower(): s for s in cand_skills}

    req_skills = list(dict.fromkeys(skill_engine.normalize_skill(s) for s in (job.get("required_skills") or []) if s))
    pref_skills = list(dict.fromkeys(skill_engine.normalize_skill(s) for s in (job.get("preferred_skills") or []) if s))

    contact = {
        "email": profile.get("email"),
        "phone": profile.get("phone"),
        "location": profile.get("location"),
    }
    exp_years = float(profile.get("experience_years") or 0.0)
    education = profile.get("education") or []
    verified_by_user = bool(profile.get("verified_by_user", False))

    field_ev = build_field_evidence(
        skills=cand_skills,
        raw_text=raw_text,
        contact=contact,
        experience_years=exp_years,
        education=education,
        verified_by_user=verified_by_user,
    )

    # 1. Skills component (max 40: 32 required + 8 preferred)
    matched_req: List[str] = []
    missing_req: List[str] = []
    for req in req_skills:
        if req.lower() in cand_skills_lower:
            canon = cand_skills_lower[req.lower()]
            matched_req.append(canon)
            ev_item = field_ev["skill_evidence"].get(canon, {})
            evidence.append({
                "criterion": canon,
                "category": "required_skill",
                "source": ev_item.get("source", "profile"),
                "section": ev_item.get("section", "Skills"),
                "snippet": ev_item.get("snippet"),
                "confidence": ev_item.get("confidence", 0.9),
            })
        else:
            missing_req.append(req)

    matched_pref: List[str] = []
    missing_pref: List[str] = []
    for pref in pref_skills:
        if pref.lower() in cand_skills_lower:
            canon = cand_skills_lower[pref.lower()]
            matched_pref.append(canon)
            ev_item = field_ev["skill_evidence"].get(canon, {})
            evidence.append({
                "criterion": canon,
                "category": "preferred_skill",
                "source": ev_item.get("source", "profile"),
                "section": ev_item.get("section", "Skills"),
                "snippet": ev_item.get("snippet"),
                "confidence": ev_item.get("confidence", 0.9),
            })
        else:
            missing_pref.append(pref)

    if req_skills:
        req_score = (len(matched_req) / len(req_skills)) * 32.0
    else:
        req_score = 0.0
        limitations.append("Job listing has no structured required_skills; required skill score is 0.")

    if pref_skills:
        pref_score = (len(matched_pref) / len(pref_skills)) * 8.0
    else:
        pref_score = 8.0 if matched_req else 0.0

    skills_score = round(min(req_score + pref_score, 40.0), 1)

    # 2. Experience component (max 25)
    min_exp = float(job.get("min_experience_years") or 0.0)
    if exp_years <= 0 and min_exp > 0:
        exp_score = 0.0
        exp_status = "unavailable"
        limitations.append("Candidate experience_years unavailable or 0; experience score is 0.")
    elif min_exp <= 0:
        exp_score = 25.0 if exp_years >= 0 else 0.0
        exp_status = "met"
    elif exp_years >= min_exp:
        exp_score = 25.0
        exp_status = "met"
        evidence.append({
            "criterion": f"Experience >= {min_exp} yrs",
            "category": "experience",
            "source": "verified_profile" if verified_by_user else "resume_extraction",
            "section": "Experience",
            "snippet": f"{exp_years} years extracted/verified",
            "confidence": field_ev["fields"]["experience_years"]["confidence"],
        })
    else:
        exp_score = round(max(0.0, (exp_years / min_exp) * 25.0), 1)
        exp_status = "partial"

    # 3. Responsibilities / semantic text alignment (max 15)
    job_desc = job.get("description") or job.get("job_description") or ""
    sim = _compute_text_similarity(raw_text or " ".join(cand_skills), f"{job.get('title', '')} {job_desc}")
    resp_score = round(sim * 15.0, 1)
    if not raw_text:
        limitations.append("Full resume text unavailable; responsibility alignment relies on profile skills only.")

    # 4. Education component (max 10)
    edu_req = (job.get("education_requirements") or "").lower()
    if not education:
        edu_score = 0.0
        edu_status = "unavailable"
        limitations.append("Candidate education history unavailable.")
    else:
        edu_text = " ".join(
            f"{e.get('degree', '')} {e.get('field_of_study', '')} {e.get('institution', '')}"
            for e in education
        ).lower()
        if not edu_req or any(tok in edu_text for tok in ("bachelor", "master", "b.tech", "m.tech", "b.s", "m.s", "phd", "computer")):
            edu_score = 10.0
            edu_status = "met"
            evidence.append({
                "criterion": "Education requirement",
                "category": "education",
                "source": "resume_extraction",
                "section": "Education",
                "snippet": edu_text[:140].strip(),
                "confidence": 0.85,
            })
        else:
            edu_score = 5.0
            edu_status = "partial"

    # 5. Location component (max 10)
    cand_loc = (profile.get("location") or "").strip()
    cand_countries = [normalize_country_code(c) for c in (profile.get("target_countries") or []) if c]
    job_loc = (job.get("location") or "").strip()
    job_cc = job.get("country_code") or normalize_country_code(job_loc)
    is_remote = bool(job.get("remote", False)) or "remote" in job_loc.lower()

    if is_remote:
        loc_score = 10.0
        loc_status = "remote_compatible"
    elif not cand_loc and not cand_countries:
        loc_score = 0.0
        loc_status = "unavailable"
        limitations.append("Candidate location unavailable; location compatibility is 0.")
    else:
        cand_cc = normalize_country_code(cand_loc)
        if job_cc and (job_cc in cand_countries or (cand_cc and cand_cc == job_cc)):
            loc_score = 10.0
            loc_status = "country_match"
        elif cand_loc and job_loc and (cand_loc.lower() in job_loc.lower() or job_loc.lower() in cand_loc.lower()):
            loc_score = 10.0
            loc_status = "city_match"
        else:
            loc_score = 2.0
            loc_status = "mismatch"

    total_score = int(round(min(max(skills_score + exp_score + resp_score + edu_score + loc_score, 0.0), 100.0)))

    # Learning priorities
    learning_priorities: List[Dict[str, str]] = []
    for s in missing_req:
        learning_priorities.append({
            "skill": s,
            "priority": "high",
            "reason": "Required by target job and not present in verified candidate profile.",
        })
    for s in missing_pref:
        learning_priorities.append({
            "skill": s,
            "priority": "medium",
            "reason": "Preferred skill that strengthens job competitiveness.",
        })

    ats_readiness = run_ats_diagnostics(
        raw_text=raw_text,
        candidate_skills=cand_skills,
        required_skills=req_skills,
        preferred_skills=pref_skills,
        contact=contact,
        action_verb_count=action_verb_count,
        metric_count=metric_count,
    )

    return {
        "candidate_id": candidate_id,
        "job_id": job.get("job_id") or job.get("external_id") or "ad_hoc_job",
        "job_title": job.get("title") or job.get("job_title") or "Target Role",
        "match_score": total_score,
        "score_type": "deterministic_compatibility",
        "components": {
            "skills": {"score": skills_score, "max": 40},
            "experience": {"score": exp_score, "max": 25, "status": exp_status},
            "responsibilities": {"score": resp_score, "max": 15, "similarity": round(sim, 3)},
            "education": {"score": edu_score, "max": 10, "status": edu_status},
            "location": {"score": loc_score, "max": 10, "status": loc_status},
        },
        "skills_gap": {
            "existing_skills": cand_skills,
            "matched_required_skills": matched_req,
            "missing_required_skills": missing_req,
            "matched_preferred_skills": matched_pref,
            "missing_preferred_skills": missing_pref,
            "learning_priorities": learning_priorities,
        },
        "matched_requirements": matched_req,
        "missing_requirements": missing_req,
        "evidence": evidence,
        "ats_readiness": ats_readiness,
        "limitations": list(dict.fromkeys(limitations + ats_readiness.get("limitations", []))),
        "interview_probability": None,
        "probability_status": "insufficient_validated_outcome_data",
        "model_version": "hybrid-compat-v1",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
