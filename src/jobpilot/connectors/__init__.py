"""Pluggable source connectors.

Each connector is a self-contained module that knows how to talk to one job
provider and map its payloads into ``RawJob`` records. Adding a new source is
therefore an isolated change (design principle: pluggable sources).
"""

from jobpilot.connectors.adzuna import AdzunaConnector
from jobpilot.connectors.base import SourceConnector

__all__ = ["AdzunaConnector", "SourceConnector"]
