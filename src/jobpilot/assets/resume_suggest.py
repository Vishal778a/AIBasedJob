"""Resume improvement suggestions relative to a job (Requirement 5.4).

Compares the candidate profile against a specific job and surfaces actionable,
honest suggestions: which matching skills to emphasize, which required skills
are missing, and seniority/keyword alignment. It never invents qualifications;
"missing" skills are framed as gaps to address, not claims to make.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from jobpilot.shared.models import Job
from jobpilot.users.models import Profile


@dataclass
class ResumeSuggestion:
    emphasize: list[str] = field(default_factory=list)  # skills to highlight
    missing: list[str] = field(default_factory=list)  # gaps to address
    tips: list[str] = field(default_factory=list)  # narrative advice

    def to_dict(self) -> dict:
        return {"emphasize": self.emphasize, "missing": self.missing, "tips": self.tips}


def suggest_improvements(profile: Profile, job: Job) -> ResumeSuggestion:
    profile_skills = {s.lower() for s in profile.skills}
    job_skills = {s.lower() for s in job.skills}

    emphasize = sorted(profile_skills & job_skills)
    missing = sorted(job_skills - profile_skills)

    tips: list[str] = []
    if emphasize:
        tips.append(
            "Lead your resume summary with "
            + ", ".join(emphasize[:3])
            + " since they are central to this role."
        )
    if missing:
        tips.append(
            "The posting mentions "
            + ", ".join(missing[:3])
            + ". If you have any exposure, add it; otherwise consider it a growth area."
        )
    if profile.seniority.value != "unknown" and job.seniority.value != "unknown":
        if profile.seniority.value != job.seniority.value:
            tips.append(
                f"This role is pitched at {job.seniority.value} level while your "
                f"profile reads as {profile.seniority.value}; tailor your wording "
                "to bridge the gap."
            )

    seniority_ok = (
        profile.seniority.value == job.seniority.value or job.seniority.value == "unknown"
    )
    if not missing and seniority_ok:
        tips.append("Your profile aligns closely with this role's requirements.")
    if not tips:
        tips.append("Your profile already aligns closely with this role.")

    return ResumeSuggestion(emphasize=emphasize, missing=missing, tips=tips)
