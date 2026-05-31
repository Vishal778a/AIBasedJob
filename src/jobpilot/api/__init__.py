"""Stdlib HTTP API for JobPilot (MVP stand-in for the FastAPI BFF)."""

from jobpilot.api.server import build_app, create_server

__all__ = ["build_app", "create_server"]
