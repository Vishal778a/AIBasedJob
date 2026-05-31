"""AI application assets: cover letters and resume suggestions (Requirement 5)."""

from jobpilot.assets.cover_letter import generate_cover_letter
from jobpilot.assets.resume_suggest import ResumeSuggestion, suggest_improvements

__all__ = ["ResumeSuggestion", "generate_cover_letter", "suggest_improvements"]
