"""Cover letter generation grounded strictly in the candidate's profile.

Requirement 5.1/5.3: produce a tailored draft from the profile + job, and never
claim experience the profile does not contain. We achieve "no fabrication" by
only ever mentioning skills that appear in BOTH the profile and the job — the
generator literally cannot reference a skill the candidate did not list.

The output is a plain-text draft the user edits before use (Requirement 5.2).
The production system swaps this template for an LLM, keeping the same
profile-grounding guarantees via prompt constraints + post-validation.
"""

from __future__ import annotations

from jobpilot.shared.models import Job
from jobpilot.users.models import Profile


def _experience_clause(profile: Profile) -> str:
    if profile.years_experience >= 1:
        years = int(profile.years_experience)
        return f"With {years}+ years of experience"
    if profile.titles:
        return f"As a {profile.titles[0]}"
    return "As a motivated candidate"


def generate_cover_letter(profile: Profile, job: Job) -> str:
    """Return a tailored cover letter draft (plain text)."""
    profile_skills = {s.lower() for s in profile.skills}
    job_skills = [s for s in job.skills if s.lower() in profile_skills]

    if job_skills:
        skills_sentence = (
            "My background includes hands-on work with "
            + _human_join(job_skills[:5])
            + ", which maps directly to what this role calls for."
        )
    else:
        # Nothing verifiably overlaps; stay honest and general.
        skills_sentence = (
            "I am confident my background aligns well with the responsibilities "
            "outlined for this role."
        )

    role_line = (
        profile.titles[0] if profile.titles else (profile.headline or "professional")
    )

    return (
        f"Dear {job.company} Hiring Team,\n\n"
        f"I am writing to express my interest in the {job.title} position at "
        f"{job.company}. {_experience_clause(profile)} as a {role_line}, I am "
        f"excited about the opportunity to contribute.\n\n"
        f"{skills_sentence}\n\n"
        f"I would welcome the chance to discuss how my experience can support "
        f"your team's goals. Thank you for considering my application.\n\n"
        f"Sincerely,\n[Your Name]"
    )


def _human_join(items: list[str]) -> str:
    items = [i for i in items if i]
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    return ", ".join(items[:-1]) + f" and {items[-1]}"
