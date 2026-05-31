"""Resume parsing (Requirement 3.1).

For the MVP we parse plain-text resumes using stdlib regex heuristics and the
shared skill vocabulary. PDF/DOCX extraction is a thin future adapter that
produces the same plain text before calling :func:`parse_resume`; the parsing
contract below does not change.
"""

from __future__ import annotations

import re

from jobpilot.ingestion.normalizer import classify_seniority, extract_skills
from jobpilot.shared.models import Seniority

# Common title head-words used to spot role lines in free text.
_TITLE_WORDS = (
    "engineer",
    "developer",
    "scientist",
    "manager",
    "designer",
    "analyst",
    "architect",
    "administrator",
    "consultant",
    "specialist",
    "lead",
    "director",
    "intern",
    "researcher",
    "tester",
)

_YEARS_RE = re.compile(r"(\d+(?:\.\d+)?)\s*\+?\s*years", re.IGNORECASE)


def _extract_titles(text: str) -> list[str]:
    titles: list[str] = []
    for line in text.splitlines():
        clean = line.strip(" \t-•*").strip()
        if not clean or len(clean) > 60:
            continue
        lowered = clean.lower()
        if any(w in lowered for w in _TITLE_WORDS):
            # Skip obvious skill/sentence lines.
            if len(clean.split()) <= 6:
                titles.append(clean)
    # De-duplicate, preserve order.
    seen: set[str] = set()
    unique = []
    for t in titles:
        key = t.lower()
        if key not in seen:
            seen.add(key)
            unique.append(t)
    return unique[:10]


def _extract_years(text: str) -> float:
    matches = [float(m) for m in _YEARS_RE.findall(text)]
    return max(matches) if matches else 0.0


def parse_resume(text: str) -> dict:
    """Parse plain-text resume content into a structured profile fragment."""
    skills = extract_skills(text)
    titles = _extract_titles(text)
    years = _extract_years(text)
    seniority = classify_seniority(" ".join(titles), text)
    if seniority is Seniority.UNKNOWN and years:
        if years >= 8:
            seniority = Seniority.LEAD
        elif years >= 5:
            seniority = Seniority.SENIOR
        elif years >= 2:
            seniority = Seniority.MID
        else:
            seniority = Seniority.JUNIOR

    return {
        "skills": skills,
        "titles": titles,
        "years_experience": years,
        "seniority": seniority.value,
    }
