"""Map a candidate profile onto an application form's fields (Requirement 6.1).

ATS and external forms use varied field names for the same data. We map a known
synonym set to profile/user values and report any fields we could not fill, so
the UI can prompt the user for the remainder.
"""

from __future__ import annotations

from jobpilot.users.models import Profile

# Canonical field -> the synonyms a form might use for it.
_SYNONYMS: dict[str, tuple[str, ...]] = {
    "full_name": ("name", "full_name", "fullname", "your_name", "candidate_name"),
    "first_name": ("first_name", "firstname", "given_name"),
    "last_name": ("last_name", "lastname", "surname", "family_name"),
    "email": ("email", "email_address", "e_mail"),
    "phone": ("phone", "phone_number", "mobile", "telephone"),
    "location": ("location", "city", "current_location", "address"),
    "headline": ("headline", "title", "current_title", "summary"),
    "years_experience": ("years_experience", "experience", "yoe"),
    "skills": ("skills", "key_skills", "technologies"),
    "resume": ("resume", "cv", "resume_text"),
    "cover_letter": ("cover_letter", "coverletter", "message", "letter"),
    "linkedin": ("linkedin", "linkedin_url"),
}


def _canonical_value(
    canonical: str,
    profile: Profile,
    *,
    full_name: str | None,
    email: str | None,
    phone: str | None,
    resume_text: str | None,
    cover_letter: str | None,
    linkedin: str | None,
) -> str | None:
    if canonical == "full_name":
        return full_name
    if canonical == "first_name":
        return full_name.split()[0] if full_name else None
    if canonical == "last_name":
        return full_name.split()[-1] if full_name and len(full_name.split()) > 1 else None
    if canonical == "email":
        return email
    if canonical == "phone":
        return phone
    if canonical == "location":
        return profile.preferred_locations[0] if profile.preferred_locations else None
    if canonical == "headline":
        return profile.headline or (profile.titles[0] if profile.titles else None)
    if canonical == "years_experience":
        return str(int(profile.years_experience)) if profile.years_experience else None
    if canonical == "skills":
        return ", ".join(profile.skills) if profile.skills else None
    if canonical == "resume":
        return resume_text
    if canonical == "cover_letter":
        return cover_letter
    if canonical == "linkedin":
        return linkedin
    return None


def map_profile_to_fields(
    profile: Profile,
    form_fields: list[str],
    *,
    full_name: str | None = None,
    email: str | None = None,
    phone: str | None = None,
    resume_text: str | None = None,
    cover_letter: str | None = None,
    linkedin: str | None = None,
) -> tuple[dict[str, str], list[str]]:
    """Return ``(mapped_values, unmapped_fields)`` for the given form fields."""
    # Reverse index: synonym -> canonical.
    reverse: dict[str, str] = {}
    for canonical, syns in _SYNONYMS.items():
        for syn in syns:
            reverse[syn] = canonical

    mapped: dict[str, str] = {}
    unmapped: list[str] = []
    for field_name in form_fields:
        canonical = reverse.get(field_name.strip().lower())
        value = (
            _canonical_value(
                canonical,
                profile,
                full_name=full_name,
                email=email,
                phone=phone,
                resume_text=resume_text,
                cover_letter=cover_letter,
                linkedin=linkedin,
            )
            if canonical
            else None
        )
        if value:
            mapped[field_name] = value
        else:
            unmapped.append(field_name)
    return mapped, unmapped
