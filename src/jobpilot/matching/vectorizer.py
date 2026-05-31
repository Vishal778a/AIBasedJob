"""Deterministic text vectorization and cosine similarity.

The production design uses a learned embedding model for semantic retrieval.
The MVP needs zero dependencies and reproducible results, so it uses a simple
term-frequency bag-of-words vector with stopword removal. The interface
(``vectorize`` -> sparse dict, ``cosine_similarity``) is identical to what an
embedding-backed implementation would expose, so it can be swapped later.
"""

from __future__ import annotations

import math
import re

_STOPWORDS = frozenset("""
    a an the and or but of to in on for with at by from as is are be we you our your
    will that this these those it its their they them he she his her i me my also can
    role job work team using use strong experience years year etc into over under
    """.split())

_TOKEN_RE = re.compile(r"[a-z0-9+#.]+")


def tokenize(text: str) -> list[str]:
    if not text:
        return []
    tokens = _TOKEN_RE.findall(text.lower())
    return [t for t in tokens if t not in _STOPWORDS and len(t) > 1]


def vectorize(text: str) -> dict[str, float]:
    """Return a term-frequency vector as a sparse ``{token: count}`` dict."""
    vec: dict[str, float] = {}
    for token in tokenize(text):
        vec[token] = vec.get(token, 0.0) + 1.0
    return vec


def cosine_similarity(a: dict[str, float], b: dict[str, float]) -> float:
    """Cosine similarity of two sparse vectors, in ``[0, 1]``."""
    if not a or not b:
        return 0.0
    # Iterate the smaller dict for the dot product.
    if len(a) > len(b):
        a, b = b, a
    dot = sum(weight * b.get(token, 0.0) for token, weight in a.items())
    if dot == 0.0:
        return 0.0
    norm_a = math.sqrt(sum(w * w for w in a.values()))
    norm_b = math.sqrt(sum(w * w for w in b.values()))
    return dot / (norm_a * norm_b)
