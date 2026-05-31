"""Pluggable source connectors.

Each connector is a self-contained module that knows how to talk to one job
provider and map its payloads into ``RawJob`` records. Adding a new source is
therefore an isolated change (design principle: pluggable sources).
"""

from jobpilot.connectors.adzuna import AdzunaConnector
from jobpilot.connectors.arbeitnow import ArbeitnowConnector
from jobpilot.connectors.base import SourceConnector
from jobpilot.connectors.greenhouse import GreenhouseConnector
from jobpilot.connectors.lever import LeverConnector
from jobpilot.connectors.remotive import RemotiveConnector
from jobpilot.connectors.usajobs import USAJobsConnector

#: Factory map of all offline-capable connectors, used by the demo/CLI to spin
#: up the full multi-source pipeline without network access.
ALL_OFFLINE_CONNECTORS = {
    "adzuna": lambda: AdzunaConnector(offline=True),
    "greenhouse": lambda: GreenhouseConnector(
        board="globex", company_name="Globex Software", offline=True
    ),
    "lever": lambda: LeverConnector(
        company="initech", company_name="Initech", offline=True
    ),
    "remotive": lambda: RemotiveConnector(offline=True),
    "usajobs": lambda: USAJobsConnector(offline=True),
    "arbeitnow": lambda: ArbeitnowConnector(offline=True),
}


def build_all_offline_connectors() -> list[SourceConnector]:
    return [factory() for factory in ALL_OFFLINE_CONNECTORS.values()]


__all__ = [
    "ALL_OFFLINE_CONNECTORS",
    "AdzunaConnector",
    "ArbeitnowConnector",
    "GreenhouseConnector",
    "LeverConnector",
    "RemotiveConnector",
    "SourceConnector",
    "USAJobsConnector",
    "build_all_offline_connectors",
]
