"""In-memory job catalog and search engine (MVP stand-in for Postgres+OpenSearch)."""

from jobpilot.catalog.search import SearchQuery, SearchResult, search_jobs
from jobpilot.catalog.store import JobCatalog

__all__ = ["JobCatalog", "SearchQuery", "SearchResult", "search_jobs"]
