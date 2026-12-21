"""Application-readiness score (0–100) shown to students and advisors."""

from ..schemas.profile import StudentProfile

SEVERITY_PENALTY = {"HIGH": 12, "MEDIUM": 5, "LOW": 1.5}


def readiness_score(profile: StudentProfile, flags: list[dict], match_scores: list[float], has_resume_pdf: bool) -> int:
    # Profile completeness (40)
    comp = 0
    comp += 8 if profile.identity.name and profile.identity.emails else 0
    comp += 8 if profile.education else 0
    comp += 10 if profile.experience else 0
    comp += 6 if profile.projects else 0
    comp += 5 if len(profile.skills.all()) >= 5 else 2 if profile.skills.all() else 0
    comp += 3 if profile.github or profile.portfolio else 0
    # Audit (30)
    penalty = sum(SEVERITY_PENALTY.get(f["severity"], 0) for f in flags if not f.get("dismissed"))
    audit = max(0, 30 - penalty)
    # Match quality (20)
    top = sorted(match_scores, reverse=True)[:5]
    matches = (sum(top) / len(top)) / 5 if top else 0
    # Materials (10)
    materials = (5 if has_resume_pdf else 0) + (5 if profile.by_source.get("linkedin") else 0)
    return int(round(min(100, comp + audit + matches + materials)))
