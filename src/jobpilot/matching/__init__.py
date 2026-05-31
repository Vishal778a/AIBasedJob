"""AI matching: vectorization, scoring, and the match service (Requirement 4)."""

from jobpilot.matching.scorer import MatchResult, compute_match
from jobpilot.matching.service import MatchService
from jobpilot.matching.vectorizer import cosine_similarity, vectorize

__all__ = [
    "MatchResult",
    "MatchService",
    "compute_match",
    "cosine_similarity",
    "vectorize",
]
